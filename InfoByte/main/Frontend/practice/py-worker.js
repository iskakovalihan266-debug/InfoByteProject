// Appended to the locally installed Pyodide scripts in a fresh opaque-origin worker.
// Protocol: {type:"init", wasm, stdlib, lockfile} once, then {type:"run", source, stdin} per test case.
const HARNESS = `
import linecache, sys, traceback

def _practice_run(src):
    # A fresh reader per case: no buffered input leaks between cases, and exit() may close it safely.
    sys.stdin = open(0, "r", encoding="utf-8", closefd=False)
    linecache.cache["<student>"] = (len(src), None, src.splitlines(True), "<student>")
    scope = {"__name__": "__main__", "__builtins__": __builtins__}
    try:
        try:
            code = compile(src, "<student>", "exec")
        except (SyntaxError, ValueError) as exc:
            return "Syntax Error", "".join(traceback.format_exception_only(type(exc), exc))
        try:
            exec(code, scope)
        except SystemExit as exc:
            if exc.code is None or exc.code == 0:
                return "OK", ""
            return "Runtime Error", "SystemExit: " + str(exc.code)
        except MemoryError:
            return "Memory Limit Exceeded", "MemoryError"
        except BaseException as exc:
            return "Runtime Error", "".join(traceback.format_exception(type(exc), exc, exc.__traceback__.tb_next))
        return "OK", ""
    finally:
        try:
            sys.stdout.flush()
            sys.stderr.flush()
        except BaseException:
            pass
        scope.clear()
`;

let py, input = new Uint8Array(), pos = 0, size = 0, exceeded = false;
const output = [], errors = [];
const send = message => self.postMessage(message);

function writer(target) {
    return bytes => {
        size += bytes.length;
        if (size > 65536) {
            exceeded = true;
            throw Error("Шығыс 64 KiB шегінен асты.");
        }
        target.push(bytes.slice());
        return bytes.length;
    };
}
function decode(parts) {
    const decoder = new TextDecoder();
    return parts.map(p => decoder.decode(p, {stream:true})).join("") + decoder.decode();
}

async function init({wasm, stdlib, lockfile}) {
    // The CSP forbids network access. Supply the runtime's two binary resources from memory.
    const base = "https://runtime.invalid/";
    self.fetch = async url => {
        const address = String(url);
        if (address === base+"pyodide.asm.wasm")
            return new Response(wasm, {headers:{"Content-Type":"application/wasm"}});
        if (address === base+"python_stdlib.zip") return new Response(stdlib);
        throw Error("External resources are disabled");
    };
    try {
        py = await loadPyodide({indexURL:base, packageBaseUrl:base, lockFileContents:lockfile});
        py.setStdin({read(buffer) {
            const n = Math.min(buffer.length, input.length-pos);
            buffer.set(input.subarray(pos, pos+n));
            pos += n;
            return n;
        }});
        py.setStdout({write:writer(output)});
        py.setStderr({write:writer(errors)});
        py.runPython(HARNESS);
    } catch (e) {
        send({type:"unavailable", message:String(e).slice(0,500)});
        return;
    }
    send({type:"loaded"});
}

function run({source, stdin}) {
    input = new TextEncoder().encode(stdin);
    pos = 0; size = 0; exceeded = false; output.length = 0; errors.length = 0;
    send({type:"ready"});
    let status = "Runtime Error", diagnostic = "", fatal = false;
    try {
        const result = py.globals.get("_practice_run")(source);
        [status, diagnostic] = result.toJs();
        result.destroy();
    } catch (e) {
        // A fatal interpreter error (usually exhausted WebAssembly memory) leaves Pyodide unusable.
        fatal = true;
        const text = String(e?.message || e);
        status = /memory|allocat/i.test(text) ? "Memory Limit Exceeded" : "Runtime Error";
        diagnostic = status === "Memory Limit Exceeded" ? "MemoryError: жады шегінен асты." : "Python интерпретаторы тоқтап қалды.";
    }
    let memory = 0;
    try { memory = Math.ceil(py._module.HEAPU8.byteLength/1024); } catch {}
    send({type:"done", fatal, status:exceeded ? "Runtime Error" : status, stdout:decode(output),
        error:exceeded ? "Шығыс 64 KiB шегінен асты." : (decode(errors)+diagnostic).slice(-65536),
        memory_usage:memory});
}

self.onmessage = ({data}) => {
    if (data.type === "init") init(data);
    else if (data.type === "run" && py) run(data);
};

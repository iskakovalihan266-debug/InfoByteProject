// Trusted host for Submit. The student's source is passed as data only to a sandboxed Chromium worker.
// stdin: {"source": "...", "inputs": ["...", ...]}  stdout: one JSON result per input, one per line.
const fs=require("node:fs");
const path=require("node:path");
const frontend=path.resolve(__dirname,"../../../Frontend");
const {chromium}=require(require.resolve("playwright-core",{paths:[frontend]}));
const runtime=path.dirname(require.resolve("pyodide/package.json",{paths:[frontend]}));
const assets=new Map();
for(const name of ["pyodide.js","pyodide.asm.js","pyodide.asm.wasm","python_stdlib.zip","pyodide-lock.json"]){
    assets.set("/practice-runtime/"+name,path.join(runtime,name));
}
for(const name of ["runner.js","py-worker.js"])assets.set("/practice/"+name,path.join(frontend,"practice",name));

async function launch() {
    const options={chromiumSandbox:true,headless:true,
        args:["--disable-background-networking","--disable-extensions","--js-flags=--wasm-max-mem-pages=2048 --max-old-space-size=128"]};
    if(process.env.PRACTICE_BROWSER)return chromium.launch({...options,executablePath:process.env.PRACTICE_BROWSER});
    let failure;
    // Google Chrome first, then Microsoft Edge, which every Windows installation has.
    for(const channel of ["chrome","msedge"]){
        try {
            return await chromium.launch({...options,channel});
        } catch(error) {
            failure=error;
        }
    }
    throw failure;
}

async function main() {
    const chunks=[];
    for await(const chunk of process.stdin)chunks.push(chunk);
    const {source,inputs}=JSON.parse(Buffer.concat(chunks).toString());
    const browser=await launch();
    try {
        const context=await browser.newContext({serviceWorkers:"block",acceptDownloads:false});
        const origin="https://practice.invalid";
        await context.route("**/*",route=>{
            const url=new URL(route.request().url());
            if(url.origin!==origin)return route.abort();
            if(url.pathname==="/")return route.fulfill({contentType:"text/html",body:"<!doctype html><body></body>"});
            const file=assets.get(url.pathname);
            if(!file)return route.abort();
            return route.fulfill({body:fs.readFileSync(file),contentType:file.endsWith(".js")?"text/javascript":"application/octet-stream"});
        });
        await context.routeWebSocket("**/*",socket=>socket.close());
        const page=await context.newPage();
        await page.goto(origin);
        const results=await page.evaluate(async([s,i])=>(await import("/practice/runner.js")).executeCases(s,i),[source,inputs]);
        for(const result of results)process.stdout.write(JSON.stringify(result)+"\n");
    } finally {
        await browser.close();
    }
}
main().catch(error=>{
    // Never return browser diagnostics (which can contain private input) to the student.
    process.stderr.write(String(error.message).slice(0,1000));
    process.exitCode=1;
});

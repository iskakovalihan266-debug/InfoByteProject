// Runtime assets are public. Python runs only inside a disposable sandboxed frame's worker.
// The same file runs in the student's browser (Run) and in the server's headless Chromium (Submit).
let assets;
const base="/practice-runtime/";
const TIME_LIMIT=2000, LOAD_LIMIT=30000, OUTPUT_LIMIT=65536;
const STATUSES=["OK","Runtime Error","Syntax Error","Memory Limit Exceeded"];

async function loadAssets() {
    const names=["pyodide.js","pyodide.asm.js","/practice/py-worker.js","pyodide.asm.wasm","python_stdlib.zip","pyodide-lock.json"];
    const [loader,engine,worker,wasm,stdlib,lockfile]=await Promise.all(names.map(async(name,i)=>{
        const response=await fetch(name.startsWith("/")?name:base+name);
        if(!response.ok)throw Error("Pyodide файлдары жүктелмеді. Frontend папкасында npm ci орындаңыз.");
        return i===3||i===4?response.arrayBuffer():response.text();
    }));
    return {script:[loader,engine,worker].join("\n;\n"),wasm,stdlib,lockfile};
}

// Runs as a classic script in the opaque frame. Only a private MessagePort crosses its boundary.
function broker() {
    window.addEventListener("message",event=>{
        if(event.source!==parent || !event.ports[0])return;
        const port=event.ports[0], {script}=event.data;
        const url=URL.createObjectURL(new Blob([script],{type:"text/javascript"}));
        const worker=new Worker(url);
        worker.onmessage=e=>port.postMessage(e.data);
        worker.onerror=e=>port.postMessage({type:"unavailable",message:e.message});
        port.onmessage=e=>worker.postMessage(e.data);
    },{once:true});
}
const policy="default-src 'none'; script-src 'unsafe-inline' 'unsafe-eval' blob:; worker-src blob:; connect-src 'none'";

// One loaded interpreter. Reused between test cases until a case times out or crashes it.
class Sandbox {
    constructor(runtime) {
        this.frame=document.createElement("iframe");
        this.frame.hidden=true;
        this.frame.sandbox="allow-scripts";
        this.channel=new MessageChannel();
        this.handler=null;
        this.channel.port1.onmessage=({data})=>this.handler?.(data);
        this.loaded=new Promise((resolve,reject)=>{
            const timer=setTimeout(()=>reject(Error("Pyodide жүктеу уақыты аяқталды.")),LOAD_LIMIT);
            this.handler=r=>{
                if(r.type==="loaded"){clearTimeout(timer);resolve();}
                else if(r.type==="unavailable"){clearTimeout(timer);reject(Error("Pyodide іске қосылмады. "+String(r.message||"").slice(0,500)));}
            };
        });
        const {script,wasm,stdlib,lockfile}=runtime;
        this.frame.onload=()=>{
            this.frame.contentWindow.postMessage({script},"*",[this.channel.port2]);
            this.channel.port1.postMessage({type:"init",wasm,stdlib,lockfile});
        };
        this.frame.srcdoc='<meta http-equiv="Content-Security-Policy" content="'+policy+'"><script>('+broker.toString()+')()<\/script>';
        document.body.append(this.frame);
    }
    run(source,stdin) {
        return new Promise(resolve=>{
            let start, timer;
            const finish=(value,broken)=>{
                clearTimeout(timer);
                this.handler=null;
                if(broken)this.destroy();
                resolve(value);
            };
            this.handler=r=>{
                if(r.type==="ready" && start===undefined){
                    start=performance.now();
                    timer=setTimeout(()=>finish({status:"Time Limit Exceeded",stdout:"",error:"2 секунд шегінен асты.",execution_time:TIME_LIMIT/1000,memory_usage:0},true),TIME_LIMIT);
                }else if(r.type==="unavailable"){
                    finish({status:"Runtime Error",stdout:"",error:"Python интерпретаторы тоқтап қалды.",execution_time:0,memory_usage:0},true);
                }else if(r.type==="done" && start!==undefined){
                    if(typeof r.stdout!=="string"||typeof r.error!=="string"||r.stdout.length>OUTPUT_LIMIT||r.error.length>OUTPUT_LIMIT){
                        finish({status:"Runtime Error",stdout:"",error:"Жарамсыз шығыс.",execution_time:0,memory_usage:0},true);
                        return;
                    }
                    finish({status:STATUSES.includes(r.status)?r.status:"Runtime Error",stdout:r.stdout,error:r.error,
                        execution_time:Math.round(performance.now()-start)/1000,
                        memory_usage:Number.isSafeInteger(r.memory_usage)&&r.memory_usage>=0&&r.memory_usage<=4194304?r.memory_usage:0},r.fatal===true);
                }
            };
            this.channel.port1.postMessage({type:"run",source,stdin});
        });
    }
    destroy() {
        if(this.dead)return;
        this.dead=true;
        this.handler=null;
        this.channel.port1.close();
        this.frame.remove();
    }
}

// Runs every stdin in order and returns one result per input.
export async function executeCases(source,inputs,signal) {
    assets ??=loadAssets().catch(e=>{assets=undefined;throw e;});
    const runtime=await assets;
    signal?.throwIfAborted();
    let box=null, aborted=false;
    const abort=()=>{aborted=true;box?.destroy();};
    signal?.addEventListener("abort",abort,{once:true});
    try {
        const results=[];
        for(const stdin of inputs){
            if(!box||box.dead){
                box=new Sandbox(runtime);
                await box.loaded;
            }
            const result=await box.run(source,stdin);
            if(aborted)throw Error("Орындау тоқтатылды.");
            results.push(result);
        }
        return results;
    } finally {
        signal?.removeEventListener("abort",abort);
        box?.destroy();
    }
}
export async function executeCase(source,stdin,signal) {
    return (await executeCases(source,[stdin],signal))[0];
}

function normalized(text) {
    return text.replace(/\r\n?/g,"\n").split("\n").map(line=>line.replace(/[ \t]+$/g,"")).join("\n").replace(/\n+$/,"");
}
export async function runSamples(source,examples,signal) {
    const encoder=new TextEncoder();
    if(!source.trim()||encoder.encode(source).length>20480)throw Error("Код 1–20480 байт болуы керек.");
    for(const {input_data} of examples)
        if(encoder.encode(input_data).length>16384)throw Error("Енгізу 16 KiB шегінен асты.");
    const rows=await executeCases(source,examples.map(x=>x.input_data),signal);
    const cases=rows.map((r,i)=>{
        const {input_data,expected_output}=examples[i];
        const verdict=r.status==="OK"?(expected_output===null||normalized(r.stdout)===normalized(expected_output)?"Accepted":"Wrong Answer"):r.status;
        return {...r,input_data,expected_output,verdict};
    });
    return {verdict:cases.find(c=>c.verdict!=="Accepted")?.verdict||"Accepted",cases,
        passed_tests:cases.filter(c=>c.verdict==="Accepted").length,total_tests:cases.length,xp_earned:0,
        execution_time:Math.max(0,...cases.map(c=>c.execution_time)),memory_usage:Math.max(0,...cases.map(c=>c.memory_usage))};
}

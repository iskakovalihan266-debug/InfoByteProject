import {request, esc, code, link, empty, tag, verdict, recent, on, toast} from "./ui.js";
import {runSamples} from "./runner.js";

let editorLibrary;
function loadMonaco() {
    if (!editorLibrary) editorLibrary = new Promise((resolve,reject)=>{
        const base="/practice-editor/vs";
        const script=document.createElement("script");
        script.src=base+"/loader.js";
        script.onerror=()=>reject(Error("Monaco жүктелмеді. Редактор пакетін npm ci арқылы орнатыңыз."));
        script.onload=()=>{
            window.require.config({paths:{vs:base}});
            window.require(["vs/editor/editor.main"],()=>resolve(window.monaco),reject);
        };
        document.head.append(script);
    }).catch(error=>{editorLibrary=null;throw error;});
    return editorLibrary;
}
function examples(p) {
    return p.examples.map((x,i)=>'<details '+(i===0?"open":"")+'><summary>Example '+(i+1)+'</summary><b>Input</b>'+code(x.input_data)+'<b>Expected</b>'+code(x.expected_output)+'<p>'+esc(x.explanation)+'</p></details>').join("");
}
function report(result,custom) {
    const label=custom && result.verdict==="Accepted"?"Finished":result.verdict;
    const count=custom?"":' · '+result.passed_tests+' / '+result.total_tests+' test cases';
    return '<div class="row"><strong>'+verdict(label)+count+'</strong><small>'+result.execution_time+' с · '+(result.memory_usage/1024).toFixed(1)+' MiB · +'+result.xp_earned+' XP</small></div>'+
        result.cases.map((r,i)=>'<details '+(i===0||r.verdict!=="Accepted"?"open":"")+'><summary>'+(custom?"Custom Input":"Case "+(i+1))+' · '+esc(custom && r.verdict==="Accepted"?"Finished":r.verdict)+'</summary><b>Input</b>'+code(r.input_data)+
            '<b>Output</b>'+code(r.stdout)+(r.expected_output===null?"":"<b>Expected</b>"+code(r.expected_output))+
            (r.error?'<b>Error</b>'+code(r.error):"")+'<small>'+r.execution_time+' с · '+r.memory_usage+' KiB</small></details>').join("")+
        (result.submission_id?link("submission/"+result.submission_id,"Сақталған жіберілімді ашу"):"");
}
export async function workspace(root,slug,uid) {
    const p=await request("/problems/"+encodeURIComponent(slug));
    const key="practice-code:"+uid+":"+p.id;
    const initial=localStorage.getItem(key)??p.starter_code;
    const statement='<h3>Description</h3><p>'+esc(p.description)+'</p><h3>Input Format</h3><p>'+esc(p.input_format)+'</p><h3>Output Format</h3><p>'+esc(p.output_format)+'</p><h3>Constraints</h3><p>'+esc(p.constraints)+'</p><h3>Examples</h3>'+examples(p);
    root.innerHTML='<div class="stack"><div>'+link("problems","← Есептер")+'<div class="title"><div><h1>'+esc(p.title)+'</h1><p>#'+p.id+' · '+esc(p.title_en)+'</p></div><div class="meta">'+tag(p.difficulty)+'<b>'+p.xp_reward+' XP</b></div></div></div>'+
        '<div class="split"><section class="box statement"><div class="panels">'+[["statement","Description"],["hints","Hints"],["solution","Solution"],["history","Submissions"]].map(([id,title])=>'<button data-tab="'+id+'" aria-pressed="'+(id==="statement")+'">'+title+'</button>').join("")+
        '</div><div id="statement">'+statement+'</div></section><section class="box workspace"><div class="toolrow"><h2>Python 3</h2><label>Қаріп <select id="font">'+[12,14,16,18,20,24].map(n=>'<option>'+n+'</option>').join("")+'</select></label><button id="full" title="Толық экран">⛶ <span>Толық экран</span></button></div>'+
        '<div id="editor" class="editor"><textarea aria-label="Python коды" spellcheck="false"></textarea></div><div class="toolrow"><button id="run">▷ Run</button><button class="primary" id="submit">Submit</button><button id="copy">Көшіру</button><button id="reset">Бастапқы код</button></div>'+
        '<details id="inputs"><summary>Testcase</summary><label><input type="checkbox" id="use-custom"> Use Custom Input</label><label class="field">Input<textarea id="stdin" rows="3" maxlength="16384"></textarea></label></details>'+
        '<section class="results" aria-live="polite"><h3>Test Result</h3><div id="console">'+empty("Run your code to see the results.")+'</div></section></section></div></div>';
    const $=s=>root.querySelector(s),host=$("#editor"),fallback=host.firstElementChild;
    $(".workspace").insertAdjacentHTML("beforeend", '<details><summary>Көмекші</summary><label class="field">Сұрау<select id="tutor-mode"><option value="explain">Кодымды түсіндір</option><option value="error">Қатені түсіндір</option><option value="hint">Кеңес бер</option><option value="review">Кодты талда</option><option value="complexity">Күрделілікті түсіндір</option></select></label><div class="actions"><button id="tutor">Көмек алу</button></div><p id="guidance" aria-live="polite"></p></details>');
    let lastError="";
    let editor, model, disposed=false, tabRequest=0;
    fallback.value=initial;
    fallback.oninput=()=>localStorage.setItem(key,fallback.value);
    const font=$("#font");font.value=localStorage.getItem("practice-font")||"14";
    const value=()=>editor?editor.getValue():fallback.value;
    on(root,"#tutor","click",async(_,button)=>{
        const area=$("#guidance");
        button.disabled=true;area.textContent="Түсіндірме дайындалуда…";
        try{
            const result=await request("/tutor","POST",{problem_id:p.id,source_code:value(),mode:$("#tutor-mode").value,error_message:lastError.slice(0,3000)});
            area.textContent=result.explanation;
        }catch(e){area.textContent=e.message;throw e;}finally{button.disabled=false;}
    });
    const controller=new AbortController();
    const dispose=()=>{disposed=true;controller.abort();editor?.dispose();model?.dispose();};
    loadMonaco().then(monaco=>{
        if(disposed||!root.isConnected)return;
        const draft=fallback.value;
        host.replaceChildren();
        model=monaco.editor.createModel(draft,"python");
        editor=monaco.editor.create(host,{model,theme:document.body.classList.contains("dark")?"vs-dark":"vs",
            automaticLayout:true,fontSize:Number(font.value),minimap:{enabled:false},tabSize:4,insertSpaces:true,
            autoIndent:"full",lineNumbers:"on",matchBrackets:"always",scrollBeyondLastLine:false,ariaLabel:"Python коды"});
        editor.onDidChangeModelContent(()=>localStorage.setItem(key,editor.getValue()));
    }).catch(err=>{if(root.isConnected)toast(err.message);});
    on(root,"#font","change",()=>{localStorage.setItem("practice-font",font.value);editor?.updateOptions({fontSize:Number(font.value)});fallback.style.fontSize=font.value+"px";});
    on(root,"#full","click",async()=>{if(document.fullscreenElement)await document.exitFullscreen();else await $(".workspace").requestFullscreen();});
    on(root,"#copy","click",async()=>{await navigator.clipboard.writeText(value());toast("Код көшірілді.");});
    on(root,"#reset","click",()=>{
        if(!window.confirm("Сақталған кодты бастапқы кодпен ауыстырасыз ба?"))return;
        if(editor)editor.setValue(p.starter_code);else fallback.value=p.starter_code;
        localStorage.setItem(key,p.starter_code);
    });
    on(root,"[data-tab]","click",async(_,btn)=>{
        const which=btn.dataset.tab, ticket=++tabRequest;
        root.querySelectorAll("[data-tab]").forEach(el=>el.setAttribute("aria-pressed",String(el===btn)));
        const area=$("#statement");
        area.innerHTML='<p class="loading">Жүктелуде…</p>';
        let content=statement;
        if(which==="hints")content=(await request("/problems/"+p.id+"/hints")).map((h,i)=>'<details><summary>Кеңес '+(i+1)+'</summary><p>'+esc(h)+'</p></details>').join("");
        if(which==="solution"){
            const s=await request("/problems/"+p.id+"/solution");
            content='<h3>Эталон шешім</h3>'+code(s.reference_solution)+'<p>'+esc(s.solution_explanation)+'</p><p>Уақыт · '+esc(s.time_complexity)+'</p><p>Жады · '+esc(s.space_complexity)+'</p>';
        }
        if(which==="history")content=recent(await request("/submissions?problem_id="+p.id));
        if(ticket===tabRequest)area.innerHTML=content;
    });
    on(root,"#run, #submit","click",async(_,btn)=>{
        const isRun=btn.id==="run",custom=isRun && $("#use-custom").checked;
        const data={problem_id:p.id,source_code:value(),request_id:crypto.randomUUID()};
        if(custom)data.custom_input=$("#stdin").value;
        $("#submit").disabled=$("#run").disabled=true;
        const output=$("#console");output.innerHTML='<p class="loading">Running...</p>';
        try{
            const samples=custom?[{input_data:data.custom_input,expected_output:null}]:p.examples;
            const r=isRun?await runSamples(data.source_code,samples,controller.signal):await request("/submit","POST",data);
            lastError=r.cases.find(c=>c.error)?.error||r.verdict;output.innerHTML=report(r,custom);
        }
        catch(e){output.innerHTML='<p class="error">'+esc(e.message)+'</p>';throw e;}
        finally{$("#submit").disabled=$("#run").disabled=false;}
    });
    return dispose;
}

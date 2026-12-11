import {request, esc, code, link, stat, heading, section, on, toast, examHistory, empty} from "./ui.js";

const questionText=q=>'<small>'+esc(q.topic)+' · '+esc(q.difficulty)+'</small><h2>'+esc(q.question)+'</h2>'+(q.code_snippet?code(q.code_snippet):"");
const options=(q,selected)=>'<fieldset class="options"><legend>Жауапты таңдаңыз</legend>'+q.options.map((o,i)=>'<label><input type="radio" name="choice" value="'+i+'" '+(i===selected?"checked":"")+'><span>'+esc(o)+'</span></label>').join("")+'</fieldset>';

export async function quizPage(root) {
    const [questions,history]=await Promise.all([request("/quiz/questions"),request("/exam/history")]);
    const active=history.find(x=>!x.completed_at);
    root.innerHTML=heading("ҰБТ Practice")+'<div class="stack"><section class="hero"><h2>Python сынағы</h2><p>20 кездейсоқ сұрақ · 30 минут. Бұл — InfoByte ішкі жаттығу форматы.</p><div class="actions"><button id="start">'+(active?"Сынақты жалғастыру":"Сынақты бастау")+'</button></div></section><div class="cols"><section class="box"><h2>Сұрақтармен жаттығу</h2><div id="training"></div></section>'+section("Сынақ тарихы",examHistory(history))+'</div></div>';
    on(root,"#start","click",async(_,btn)=>{btn.disabled=true;try{const exam=await request("/exam/start","POST");location.hash="exam/"+exam.id;}finally{btn.disabled=false;}});
    const pane=root.querySelector("#training");
    if(active){pane.innerHTML=empty("Жауап түсіндірмелері сынақ аяқталған соң ашылады.");return;}
    if(!questions.length){pane.innerHTML=empty("Сұрақтар банкі бос.");return;}
    let pos=0;
    function show(){
        const q=questions[pos];
        pane.innerHTML='<div class="pages"><label>Сұрақ <select id="qnum">'+questions.map((_,i)=>'<option value="'+i+'" '+(i===pos?"selected":"")+'>'+(i+1)+'</option>').join("")+'</select> / '+questions.length+'</label></div>'+questionText(q)+options(q,null)+'<div class="actions"><button id="check" class="primary">Тексеру</button><button id="next">Келесі →</button></div><div id="answer" aria-live="polite"></div>';
        on(pane,"#qnum","change",(_,el)=>{pos=Number(el.value);show();});
        on(pane,"#next","click",()=>{pos=(pos+1)%questions.length;show();});
        on(pane,"#check","click",async()=>{
            const choice=pane.querySelector("input:checked");if(!choice){toast("Бір жауапты таңдаңыз.");return;}
            const selected=Number(choice.value),key=await request("/quiz/check","POST",{question_id:q.id,selected_option:selected});
            if(questions[pos]!==q)return;
            pane.querySelector("#answer").innerHTML='<h3>'+(key.correct_option===selected?"Дұрыс":"Дұрыс жауап · "+esc(q.options[key.correct_option]))+'</h3><p>'+esc(key.explanation)+'</p>';
        });
    }
    show();
}
export async function examPage(root,id) {
    let exam=await request("/exam/"+id);
    if(exam.completed_at){location.replace("#result/"+id);return;}
    let index=Math.max(0,exam.questions.findIndex(q=>q.selected_option===null)),busy=false,timer;
    const deadline=performance.now()+(Date.parse(exam.expires_at)-Date.parse(exam.server_now));
    const finish=async(auto)=>{
        if(busy)return;
        if(!auto&&!window.confirm("Сынақты аяқтап, жауаптарды бағалауға жібересіз бе?"))return;
        busy=true;
        try{await request("/exam/"+id+"/finish","POST");clearInterval(timer);if(root.isConnected)location.replace("#result/"+id);}
        catch(e){toast(e.message);busy=false;}
    };
    const tick=()=>{
        const clock=root.querySelector(".clock");
        const s=Math.max(0,Math.ceil((deadline-performance.now())/1000));
        if(clock)clock.textContent=Math.floor(s/60)+":"+String(s%60).padStart(2,"0");
        if(s===0 && root.isConnected)finish(true);
    };
    function show(){
        const q=exam.questions[index];
        root.innerHTML='<div class="title"><h1>Жаттығу сынағы</h1><span class="clock" aria-label="Қалған уақыт"></span></div><div class="cols"><section class="box"><small>Сұрақ '+(index+1)+' / '+exam.total+'</small>'+questionText(q)+options(q,q.selected_option)+'<label><input id="mark" type="checkbox" '+(q.marked_for_review?"checked":"")+'> Қайта қарауға белгілеу</label><div class="actions"><button id="prev" '+(index===0?"disabled":"")+'>← Алдыңғы</button><button id="next" '+(index===exam.total-1?"disabled":"")+'>Келесі →</button></div></section>'+
            section("Сұрақтар",'<div class="jump">'+exam.questions.map((v,i)=>'<button data-pos="'+i+'" class="'+(i===index?"current ":"")+(v.selected_option!==null?"answered ":"")+(v.marked_for_review?"marked":"")+'" aria-label="'+(i+1)+'. '+(v.selected_option!==null?"Жауап берілді":"Бос")+(v.marked_for_review?", белгіленді":"")+'">'+(i+1)+'</button>').join("")+'</div><p class="muted">Жауап берілді · '+exam.questions.filter(v=>v.selected_option!==null).length+' / '+exam.total+'</p><small>Жасыл — жауап берілген. Асты сызылған — қайта қарау.</small><div class="actions"><button class="primary" id="finish">Сынақты аяқтау</button></div>')+'</div>';
        tick();
        on(root,"[data-pos]","click",(_,b)=>{if(!busy){index=Number(b.dataset.pos);show();}});
        on(root,"#prev, #next","click",(_,b)=>{if(!busy){index+=b.id==="prev"?-1:1;show();}});
        on(root,"#finish","click",()=>finish(false));
        on(root,"input","change",async()=>{
            if(busy)return;
            busy=true;
            const sel=root.querySelector("[name=choice]:checked");
            const data={question_id:q.id,selected_option:sel?Number(sel.value):null,marked_for_review:root.querySelector("#mark").checked};
            root.querySelectorAll("input,button").forEach(el=>el.disabled=true);
            try{exam=await request("/exam/"+id+"/answer","POST",data);}
            catch(e){if(e.status===409){if(root.isConnected)location.replace("#result/"+id);}else toast(e.message);}
            finally{busy=false;if(root.isConnected)show();}
        });
    }
    show();timer=setInterval(tick,1000);
    return ()=>clearInterval(timer);
}
export async function resultPage(root,id) {
    const r=await request("/exam/"+id+"/result");
    root.innerHTML=heading("Сынақ нәтижесі")+'<div class="stack"><div class="stats">'+stat("Нәтиже",r.percent+"%")+stat("Дұрыс жауап",r.score)+stat("Қате және бос",r.incorrect)+stat("Жауапсыз",r.unanswered)+'</div>'+
        section("Тақырыптар бойынша",r.topics.map(t=>'<div class="row">'+esc(t.title)+'<b>'+t.correct+' / '+t.total+'</b></div>').join(""))+
        section("Жауаптарды талдау",r.questions.map((q,i)=>'<details><summary>'+(i+1)+'. '+esc(q.question)+' · '+(q.correct_option===q.selected_option?"Дұрыс":q.selected_option===null?"Бос":"Қате")+'</summary>'+code(q.code_snippet)+'<p>Сіздің жауабыңыз · '+esc(q.options[q.selected_option]??"—")+'</p><p><b>Дұрыс жауап · '+esc(q.options[q.correct_option])+'</b></p><p>'+esc(q.explanation)+'</p></details>').join(""))+
        '<div class="actions"><button id="retry" class="primary">Қайта тапсыру</button>'+link("quiz","ҰБТ Practice","action")+'</div></div>';
    on(root,"#retry","click",async(_,b)=>{b.disabled=true;try{const x=await request("/exam/start","POST");location.hash="exam/"+x.id;}finally{b.disabled=false;}});
}

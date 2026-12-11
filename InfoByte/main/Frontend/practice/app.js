import * as ui from "./ui.js";
import {workspace} from "./editor.js";
import {adminPage} from "./admin.js";
import {quizPage, examPage, resultPage} from "./exam.js";

const {request, esc, link, stat, heading, section, empty, recent, progressBar} = ui;
let profile;
let cleanup = () => {};
const theme = document.querySelector("#theme");
document.body.classList.toggle("dark",localStorage.getItem("practice-theme")==="dark");
theme.onclick = () => {
    const dark = document.body.classList.toggle("dark");
    localStorage.setItem("practice-theme",dark?"dark":"light");
    window.monaco?.editor.setTheme(dark?"vs-dark":"vs");
};

async function overview(root) {
    const [p,lessons,daily,recommended] = await Promise.all([request("/progress"),request("/lessons"),request("/daily-challenge"),request("/problems?solved=false&limit=4")]);
    const next = lessons.find(l=>!l.completed);
    const percent = p.total ? Math.round(p.solved*100/p.total) : 0;
    root.innerHTML = '<div class="stack"><div class="hero-grid"><section class="hero"><h1>Сәлем, '+esc(profile.full_name.split(" ")[0])+'!</h1><p>Python сабақтары, алгоритмдік есептер және ҰБТ жаттығулары.</p><div class="actions">'+
        link(next?"lesson/"+next.id:"learn",next?"Оқуды жалғастыру":"Сабақтарды қайталау","action")+link("problems","Есеп шығару","action secondary")+
        '</div></section><section class="box daily"><small>КҮН ЕСЕБІ</small>'+(daily?'<h2>'+ui.problemLink(daily)+'</h2><div class="meta">'+ui.tag(daily.difficulty)+'<span>'+esc(daily.topic)+' · '+daily.xp_reward+' XP</span></div>':empty("Жарияланған есеп жоқ."))+
        '</section></div><div class="stats">'+stat("Барлық есеп",p.total)+stat("Шешілгені",p.solved)+stat("Күн қатарынан",p.streak)+stat("Жиналған XP",p.xp)+'</div>'+
        section("Жалпы прогресс · "+percent+"%",progressBar(p.solved,p.total,"Шешілген есептер"))+
        '<div class="cols">'+section("Python оқу бағыты",lessons.map((l,i)=>'<div class="row">'+link("lesson/"+l.id,(i+1)+". "+l.title)+'<small>'+(l.completed?"✓ Аяқталды":"Сабақ")+'</small></div>').join(""))+
        '<div class="stack" style="align-content:start">'+section("Ұсынылған есептер",ui.problemsList(recommended.items))+section("Соңғы жіберілімдер",recent(p.recent))+'</div></div></div>';
}

async function problems(root, query) {
    const params = new URLSearchParams(query);
    const topics = await request("/topics");
    root.innerHTML = heading("Есептер")+'<form class="box filters"><label>Атауы бойынша іздеу<input name="search" type="search" maxlength="120" placeholder="Қазақша немесе English"></label><label>Тақырып<select name="topic"><option value="">Барлық тақырып</option>'+
        topics.map(t=>'<option value="'+t.id+'">'+esc(t.title)+'</option>').join("")+'</select></label><label>Деңгей<select name="difficulty"><option value="">Барлығы</option><option>Easy</option><option>Medium</option><option>Hard</option></select></label><label>Күйі<select name="solved"><option value="">Барлығы</option><option value="true">Шешілген</option><option value="false">Шешілмеген</option></select></label><button class="primary">Іздеу</button></form><div id="catalog"></div>';
    const form = root.querySelector("form");
    for (const [k,v] of params) if(form.elements.namedItem(k)) form.elements.namedItem(k).value=v;
    const apply = () => {
        const filters = new URLSearchParams();
        for(const [k,v] of new FormData(form)) if(v) filters.set(k,v);
        location.hash="problems?"+filters;
    };
    form.onsubmit=e=>{e.preventDefault();apply();};
    form.onchange=e=>{if(e.target.tagName==="SELECT") apply();};
    const limit=10, offset=Math.max(0,Number(params.get("offset"))||0);
    params.set("limit",limit);
    params.set("offset",offset);
    const page=await request("/problems?"+params);
    const pageLink=(n,label)=>{const next=new URLSearchParams(params);next.set("offset",n);return link("problems?"+next,label,"action");};
    root.querySelector("#catalog").innerHTML='<section class="box">'+(page.items.length?'<div class="scroll"><table><thead><tr><th>ID</th><th>Есеп</th><th>Тақырып</th><th>Деңгей</th><th>XP</th><th>Күйі</th><th>Қабылдау</th></tr></thead><tbody>'+
        page.items.map(p=>'<tr><td>'+p.id+'</td><td>'+ui.problemLink(p)+'<br><small>'+esc(p.title_en)+'</small></td><td>'+esc(p.topic)+'</td><td>'+ui.tag(p.difficulty)+'</td><td>'+p.xp_reward+'</td><td>'+(p.solved?'✓ Шешілді':'Шешілмеген')+'</td><td>'+(p.acceptance_rate===null?'—':p.acceptance_rate+'%')+'</td></tr>').join("")+'</tbody></table></div>':empty("Осы сүзгілерге сәйкес есеп табылмады."))+
        '<div class="pages">'+(offset?pageLink(Math.max(0,offset-limit),"← Алдыңғы"):"")+'<span>'+page.total+' есеп</span>'+(offset+limit<page.total?pageLink(offset+limit,"Келесі →"):"")+'</div></section>';
}

async function learn(root) {
    const lessons=await request("/lessons");
    root.innerHTML=heading("Python сабақтары")+'<div class="lesson-grid">'+lessons.map((l,i)=>'<a class="box" href="#lesson/'+l.id+'"><small>Сабақ '+(i+1)+'</small><strong>'+esc(l.title)+'</strong><span>'+(l.completed?"✓ Аяқталды":"Сабақты ашу →")+'</span></a>').join("")+'</div>';
}
async function lesson(root,id) {
    const l=await request("/lessons/"+id);
    const theory = l.theory.split(/\r?\n\s*\r?\n/).map(paragraph => '<p>'+esc(paragraph)+'</p>').join('');
    root.innerHTML='<article class="box read">'+link("learn","← Python сабақтары")+heading(l.title)+theory+'<h2>Синтаксис</h2>'+ui.code(l.syntax)+
        l.examples.map((e,i)=>'<h2>Мысал '+(i+1)+'</h2>'+ui.code(e.code)+'<strong>Нәтиже</strong>'+ui.code(e.output)+'<p>'+esc(e.explanation)+'</p>').join("")+
        '<h2>Жиі кездесетін қате</h2><p>'+esc(l.mistake)+'</p><h2>ҰБТ үшін есте сақта</h2><p>'+esc(l.exam_rule)+'</p><h2>Бекіту есептері</h2>'+ui.problemsList(l.related)+
        '<div class="actions"><button id="complete" class="primary" '+(l.completed?"disabled":"")+'>'+(l.completed?"✓ Аяқталды":"Сабақты аяқтау · 5 XP")+'</button>'+link("learn","Оқу бағыты","action")+'</div></article>';
    ui.on(root,"#complete","click",async(_,btn)=>{btn.disabled=true;try{const r=await request("/lessons/"+id+"/complete","POST");btn.textContent="✓ Аяқталды";ui.toast("Сабақ аяқталды · +"+r.xp_earned+" XP");}catch(e){btn.disabled=false;throw e;}});
}

async function progress(root) {
    const p=await request("/progress");
    const today=new Intl.DateTimeFormat("en-CA",{timeZone:"Asia/Almaty",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date());
    const end=new Date(today+"T12:00:00Z");
    const calendar=Array.from({length:84},(_,i)=>{const d=new Date(+end-(83-i)*86400000).toISOString().slice(0,10);const n=p.activity[d]||0;return '<span class="'+(n?"active":"")+'" title="'+d+' · '+n+'" aria-label="'+d+' · '+n+'"></span>';}).join("");
    root.innerHTML=heading("Менің нәтижем")+'<p class="muted">Рейтингтегі атыңыз · '+esc(p.username)+'</p>'+'<div class="stack"><div class="stats">'+stat("Шешілген есеп",p.solved+" / "+p.total)+stat("Жіберілім",p.submissions)+stat("Accepted",p.accepted)+stat("Қабылдау",p.acceptance_rate+"%")+stat("Жалпы XP",p.xp)+stat("Ағымдағы серия",p.streak)+stat("Ең ұзақ серия",p.longest_streak)+stat("Аяқталған сабақ",p.completed_lessons+" / "+p.total_lessons)+stat("Сынақтың орташа балы",p.average_exam_score===null?"—":p.average_exam_score+"%")+'</div><div class="cols">'+section("Тақырыптар бойынша",p.topic_mastery.map(m=>'<div class="row"><span>'+esc(m.title)+'</span><small>'+m.correct+' / '+m.total+'</small>'+progressBar(m.correct,m.total,m.title)+'</div>').join(""))+'<div class="stack" style="align-content:start">'+section("Деңгей бойынша",["Easy","Medium","Hard"].map(k=>'<div class="row">'+ui.tag(k)+'<strong>'+(p.by_difficulty[k]||0)+'</strong></div>').join(""))+
        section("Соңғы 12 апта",'<div class="calendar">'+calendar+'</div><small>Белсенді күн — алғаш шешілген есеп немесе аяқталған сынақ.</small>')+section("Сынақ тарихы",ui.examHistory(p.exams))+'</div></div>'+section("Соңғы жіберілімдер",recent(p.recent))+'</div>';
}
async function ranking(root,period="all") {
    const rows=await request("/leaderboard?period="+encodeURIComponent(period));
    root.innerHTML=heading("Рейтинг")+'<section class="box"><div class="panels">'+[["all","Барлық уақыт"],["week","Осы апта"],["month","Осы ай"]].map(([v,l])=>link("ranking/"+v,l,"action "+(v===period?"primary":""))).join("")+'</div>'+(rows.length?'<div class="scroll"><table><thead><tr><th>Орын</th><th>Оқушы</th><th>XP</th><th>Шешілгені</th><th>Күн қатарынан</th></tr></thead><tbody>'+rows.map(r=>'<tr><td>'+r.rank+'</td><td>'+esc(r.username)+'</td><td>'+r.xp+'</td><td>'+r.solved+'</td><td>'+r.streak+'</td></tr>').join("")+'</tbody></table></div>':empty("Осы кезеңде әлі XP жиналған жоқ."))+'</section>';
}
async function submission(root,id) {
    const s=await request("/submissions/"+id);
    root.innerHTML=heading(s.title)+'<section class="box">'+ui.verdict(s.verdict)+' · '+s.passed_tests+' / '+s.total_tests+' · '+ui.date(s.created_at)+ui.code(s.source_code)+link("problem/"+s.slug,"Есепке өту")+'</section>';
}

async function route() {
    cleanup();cleanup=()=>{};
    const page=document.querySelector("#page"),root=document.createElement("div");
    page.replaceChildren(root);page.setAttribute("aria-busy","true");
    root.innerHTML='<p class="loading">Жүктелуде…</p>';
    const [path,query=""]=(location.hash.slice(1)||"overview").split("?");
    const [screen,id]=path.split("/");
    const parent=({lesson:"learn",problem:"problems",submission:"problems",exam:"quiz",result:"quiz"})[screen]||screen;
    document.querySelectorAll("#tabs a").forEach(a=>{if(a.hash==="#"+parent)a.setAttribute("aria-current","page");else a.removeAttribute("aria-current");});
    try {
        if(!profile){
            profile=await window.api("/me");
            const access=await request("/access");
            if(access.is_admin && !document.querySelector("#tabs a[href='#admin']")){
                document.querySelector("#tabs").insertAdjacentHTML("beforeend",'<a href="#admin">Басқару</a>');
            }
        }
        const screens={overview,problems,learn,lesson,progress,ranking,submission,admin:adminPage,quiz:quizPage,exam:examPage,result:resultPage,
            problem:(r,key)=>workspace(r,key,profile.id)};
        if(!screens[screen]) throw Error("Бөлім табылмады.");
        const dispose=await screens[screen](root,screen==="problems"?query:id);
        if(root.isConnected) {cleanup=dispose||(()=>{});document.title=(root.querySelector("h1")?.textContent||"Python Practice")+" · InfoByte";}
        else if(dispose) dispose();
    } catch(e) {
        if(!root.isConnected)return;
        ui.errorMessage(e);
        root.innerHTML=section("Бетті ашу мүмкін болмады",'<p class="error">'+esc(e.message)+'</p><button id="retry">Қайталау</button>');
        root.querySelector("#retry").onclick=route;
    } finally {if(root.isConnected) page.setAttribute("aria-busy","false");}
}
window.addEventListener("hashchange",route);
route();

export const request = (path, method = "GET", data) => window.api("/practice" + path, method, data);
export const esc = value => String(value ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
export const code = value => '<pre><code>' + esc(value) + '</code></pre>';
export const empty = text => '<p class="empty">' + esc(text) + '</p>';
export const link = (hash, label, style="") => '<a class="' + esc(style) + '" href="#' + esc(hash) + '">' + esc(label) + '</a>';
export const tag = level => '<span class="tag ' + esc(level) + '">' + esc(level) + '</span>';
export const verdict = value => '<span class="tag ' + (value==="Accepted"?"accepted":value==="Wrong Answer"?"wrong":value.includes("Error")?"runtime":"") + '">' + esc(value) + '</span>';
export const date = value => new Intl.DateTimeFormat("kk-KZ",{dateStyle:"short",timeStyle:"short",timeZone:"Asia/Almaty"}).format(new Date(value));
export const stat = (text, value) => '<div class="stat"><small>'+esc(text)+'</small><strong>'+esc(value)+'</strong></div>';
export const heading = title => '<div class="title"><h1>'+esc(title)+'</h1></div>';
export const progressBar = (value, max, label) => '<progress aria-label="'+esc(label)+'" max="'+(max||1)+'" value="'+value+'"></progress>';
export const problemLink = p => link("problem/"+p.slug, p.title);
export const problemsList = rows => rows.length ? rows.map(p=>'<div class="row">'+problemLink(p)+'<div class="meta">'+tag(p.difficulty)+'<small>'+p.xp_reward+' XP</small></div></div>').join("") : empty("Бұл тізім әзірге бос.");
export const recent = rows => rows.length ? rows.map(s=>'<div class="row">'+link("submission/"+s.id,s.title)+'<div class="meta">'+verdict(s.verdict)+'<small>'+date(s.created_at)+'</small></div></div>').join("") : empty("Кодты Submit арқылы жібергенде нәтиже осында көрінеді.");
export const section = (title, content) => '<section class="box"><div class="section-head"><h2>'+esc(title)+'</h2></div>'+content+'</section>';
let timeout;
export function toast(text) {
    const target = document.querySelector("#toast");
    target.textContent = text;
    clearTimeout(timeout);
    timeout = setTimeout(()=>target.textContent="", 4500);
}
export function errorMessage(error) {
    if (error.status===401) {
        location.replace("/infobyte-auth/login.html?next="+encodeURIComponent(location.pathname+location.hash));
    } else {
        toast(error.message);
    }
}
export function on(root, selector, event, callback) {
    root.querySelectorAll(selector).forEach(el=>el.addEventListener(event, async e=>{
        try { await callback(e,el); } catch(error) { errorMessage(error); }
    }));
}
export const examHistory = rows => rows.length ? rows.map(x=>'<div class="row">'+link((x.completed_at?"result/":"exam/")+x.id,date(x.started_at))+'<strong>'+(x.completed_at?x.score+' / '+x.total:'Жалғасуда')+'</strong></div>').join("") : empty("Аяқталған сынақтар осында сақталады.");

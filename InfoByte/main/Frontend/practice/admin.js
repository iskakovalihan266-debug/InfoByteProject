import {esc, heading, on, toast, section, empty, request} from "./ui.js";

const api=(path,method="GET",payload)=>window.api("/admin/practice"+path,method,payload);
const labels={slug:"Slug",title:"Қазақша атауы",title_en:"English title",topic_id:"Тақырып",topic:"Тақырып",difficulty:"Деңгей",description:"Есеп шарты",
    input_format:"Енгізу форматы",output_format:"Шығару форматы",constraints:"Шектеулер",starter_code:"Бастапқы код",reference_solution:"Эталон шешім",
    solution_explanation:"Шешім түсіндірмесі",time_complexity:"Уақыт күрделілігі",space_complexity:"Жады күрделілігі",hints:"Кеңестер · әр жолға бір кеңес",
    is_published:"Жарияланған",input_data:"Кіріс",expected_output:"Күтілетін нәтиже",explanation:"Түсіндірме",is_hidden:"Жасырын сынақ",
    theory:"Теория",syntax:"Синтаксис",examples:"Мысалдар · JSON тізімі (code, output, explanation)",mistake:"Жиі қате",exam_rule:"ҰБТ ережесі",
    related_slugs:"Байланысты есептер · әр жолға бір slug",question:"Сұрақ",code_snippet:"Python коды",options:"Нұсқалар · төрт жол",correct_option:"Дұрыс жауап"};
const problem={topic_id:1,slug:"",title:"",title_en:"",difficulty:"Easy",description:"",input_format:"",output_format:"",constraints:"",starter_code:"",
    reference_solution:"",solution_explanation:"",time_complexity:"",space_complexity:"",hints:[],is_published:false};
const question={topic:"",difficulty:"Easy",question:"",code_snippet:"",options:[],correct_option:0,explanation:""};
const blankCase={input_data:"",expected_output:"",explanation:"",is_hidden:true};
const fields=(obj,topics)=>Object.entries(obj).map(([key,v])=>{
    let input;
    if(typeof v==="boolean")input='<input type="checkbox" name="'+key+'" '+(v?"checked":"")+'>';
    else if(["difficulty","topic_id","correct_option"].includes(key)){
        const choices=key==="difficulty"?["Easy","Medium","Hard"].map(i=>[i,i]):key==="topic_id"?topics.map(t=>[t.id,t.title]):[0,1,2,3].map(i=>[i,"ABCD"[i]]);
        input='<select name="'+key+'">'+choices.map(([n,l])=>'<option value="'+esc(n)+'" '+(n===v?"selected":"")+'>'+esc(l)+'</option>').join("")+'</select>';
    }else{
        const text=key==="examples"?JSON.stringify(v,null,2):Array.isArray(v)?v.join("\n"):v;
        input='<textarea name="'+key+'" rows="'+(key==="examples"?10:key.includes("code")||key==="reference_solution"||key==="options"?4:2)+'">'+esc(text)+'</textarea>';
    }
    return '<label class="field">'+esc(labels[key]||key)+input+'</label>';
}).join("");
function values(form,template){
    return Object.fromEntries(Object.entries(template).map(([key,old])=>{
        const el=form.elements.namedItem(key);
        let value=el.value;
        if(typeof old==="boolean")value=el.checked;
        else if(typeof old==="number")value=Number(value);
        else if(key==="examples")value=JSON.parse(value);
        else if(Array.isArray(old))value=value.split("\n").map(s=>s.trim()).filter(Boolean);
        return [key,value];
    }));
}

export async function adminPage(root){
    const [catalog,topics]=await Promise.all([api("/catalog"),request("/topics")]);
    root.innerHTML=heading("Python Practice басқару")+'<div class="stack">'+section("Жіберілімдер",Object.entries(catalog.verdicts).map(([k,v])=>'<span class="tag">'+esc(k)+' · '+v+'</span> ').join("")||empty("Жіберілім жоқ."))+
        '<section class="box"><div class="filters"><label>Материал<select id="kind"><option value="problems">Есептер</option><option value="lessons">Сабақтар</option><option value="questions">ҰБТ сұрақтары</option></select></label><label>Жазба<select id="record"></select></label></div><div id="edit"></div></section></div>';
    const $=s=>root.querySelector(s),records=$("#record"),area=$("#edit");
    let revision=0;
    function choose(kind,selected){
        records.innerHTML=(kind==="lessons"?"":'<option value="">＋ Жаңа жазба</option>')+catalog[kind].map(e=>'<option value="'+e.id+'">'+e.id+' · '+esc(e.title)+'</option>').join("");
        if(selected)records.value=String(selected);
        return edit();
    }
    async function edit(){
        const ticket=++revision,kind=$("#kind").value,id=records.value;
        const url="/"+kind+(id?"/"+id:"");
        const data=id?await api(url):{...(kind==="problems"?problem:question)};
        if(ticket!==revision)return;
        const cases=data.cases||[];
        delete data.id;delete data.cases;
        area.innerHTML='<form id="material" class="stack">'+fields(data,topics)+'<div class="actions"><button class="primary">Сақтау</button></div></form><div id="cases"></div>';
        const form=$("#material");
        on(area,"#material","submit",async e=>{
            e.preventDefault();
            const result=await api(url,id?"PUT":"POST",values(form,data));
            const updated=await api("/catalog");
            Object.assign(catalog,updated);
            toast("Материал сақталды.");await choose(kind,result.id);
        });
        if(kind!=="problems"||!id)return;
        const list=$("#cases");
        list.innerHTML='<h2>Тексеру жинағы</h2>'+cases.concat([{...blankCase}]).map((c,i)=>{
            const {id:cid,...body}=c;
            return '<details><summary>'+(cid?"№"+cid+" · "+(c.is_hidden?"Жасырын":"Ашық"):"＋ Сынақ қосу")+'</summary><form class="stack case" data-i="'+i+'">'+fields(body,topics)+'<div class="actions"><button>Сақтау</button>'+(cid?'<button type="button" data-remove="'+cid+'">Өшіру</button>':'')+'</div></form></details>';
        }).join("");
        on(list,".case","submit",async(e,f)=>{
            e.preventDefault();
            const c=cases[Number(f.dataset.i)],payload=values(f,blankCase);
            await api(c?"/test-cases/"+c.id:url+"/test-cases",c?"PUT":"POST",payload);
            toast("Сынақ сақталды.");await edit();
        });
        on(list,"[data-remove]","click",async(_,b)=>{
            if(!confirm("Осы сынақты өшіресіз бе?"))return;
            await api("/test-cases/"+b.dataset.remove,"DELETE");await edit();
        });
    }
    on(root,"#kind","change",()=>choose($("#kind").value));
    on(root,"#record","change",edit);
    await choose("problems",catalog.problems[0]?.id);
}

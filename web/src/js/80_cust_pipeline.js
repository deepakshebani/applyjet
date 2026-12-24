/* ---------- Customize > Stages and fields (settings doc "pipeline"). Pages: stage/<key>, stage/new, field/<key>, field/new ----------
   The core stages always exist (the cloud runner needs them); they can be renamed, recoloured, moved and taken off the board.
   An own stage counts as one of the core ones. */
(()=>{
const COL=[["blue","Blue"],["indigo","Indigo"],["purple","Purple"],["pink","Pink"],["red","Red"],["orange","Orange"],["green","Green"],["teal","Teal"],["gray","Grey"]];
const TYPE=[["text","Text"],["number","Number"],["date","Date"],["link","Link"],["yesno","Yes or no"],["choice","A list to choose from"]];
const cols=()=>COLS.map(c=>{const o=(cfg("pipeline").columns||[]).find(x=>x.k===c.k)||{};return{k:c.k,l:c.l,c:c.cn,...(c.base?{base:c.base}:{}),...(c.off?{off:true}:{}),...(o.note?{note:o.note}:{})}});
const saveCols=(l,say)=>cfgSet("pipeline",{columns:cfgSame(l,AJDEF.config.pipeline.columns)?null:l},say);
const fields=()=>cfgClone(cfg("pipeline").fields||[]);
const saveFields=(l,say)=>cfgSet("pipeline",{fields:l},say);
const baseOpts=()=>COLS.filter(c=>!c.base&&c.k!=="closed").map(c=>[c.k,c.l]);
const newKey=(name,taken)=>{const b=(String(name).toLowerCase().normalize("NFKD").replace(/[^a-z0-9]+/g,"_").replace(/^_+|_+$/g,"")||"own").slice(0,30);let k=b,n=2;while(taken.includes(k))k=b+"_"+n++;return k};
let draft={};

function main(box){const C=COLS,F=fields();
  redraw(box,Kit.group("",[Kit.step({l:"Follow up after",sub:"When an employer hasn't answered",f:"pipeline.follow_days",min:1,max:60,unit:followDays()===1?" day":" days",val:followDays()})])
    +Kit.group("Stages",[...C.map((c,i)=>ordRow({id:c.k,l:c.l,dot:c.cn,sub:[c.base?"Counts as "+(LABEL[c.base]||c.base):"",c.off?"Not on the board":""].filter(Boolean).join(" · "),first:!i,last:i===C.length-1,mv:"stg-move",go:["pipeline","stage/"+c.k]})),
      canEdit?subRow("pipeline","stage/new",{l:"Add a stage",ico:"i-plus",tile:"--green"}):""])
    +Kit.group("Own fields",[...F.map(f=>subRow("pipeline","field/"+f.k,{l:f.l,val:(TYPE.find(t=>t[0]===f.type)||TYPE[0])[1].replace("A list to choose from","List")})),
      canEdit&&F.length<20?subRow("pipeline","field/new",{l:"Add a field",ico:"i-plus",tile:"--green"}):""],"Extra boxes in every application, for example salary, office days or who referred you."))}
onAct("stg-move",b=>{ordFocus(b);const l=cols();saveCols(moveIn(l,l.findIndex(c=>c.k===b.dataset.arg),+b.dataset.dir))});

function stagePage(box,k){if(k==="new"){const d=draft.stage=draft.stage||{l:"",base:"interview",c:"indigo"};
    redraw(box,Kit.group("",[Kit.text({l:"Name",val:d.l,act:"stg-new",arg:"l",max:24}),Kit.pick({l:"Counts as",sub:"So the numbers and the cloud runner stay right",val:d.base,act:"stg-new",arg:"base",opts:baseOpts(),drop:true}),swatchRow(COL,d.c,"stg-newc")])
      +`<div class="toolbar"><button class="btn" type="button" data-act="stg-add">Add stage</button></div>`);return}
  const c=COLS.find(x=>x.k===k);if(!c){box.innerHTML=`<div class="card empty">This stage is gone.</div>`;return}const n=rows.filter(r=>colOf(r)===c).length;
  redraw(box,Kit.group("",[Kit.text({l:"Name",val:c.l,act:"stg-set",arg:k+"|l",max:24}),swatchRow(COL,c.cn,"stg-color",k),
      Kit.toggle({l:"Show on the board",on:!c.off,act:"stg-set",arg:k+"|on"}),
      c.base?Kit.pick({l:"Counts as",val:c.base,act:"stg-set",arg:k+"|base",opts:baseOpts(),drop:true}):""],
      `${n} application${n===1?" is":"s are"} in this stage.`)
    +(c.base?Kit.group("",[Kit.button({l:"Delete this stage",act:"stg-del",arg:k,bad:true,dis:!canEdit})],"Its applications move to "+(LABEL[c.base]||c.base)+"."):""))}
onAct("stg-new",(el,e,v)=>{draft.stage={...draft.stage,[el.dataset.arg]:String(v).trim()};custErr(el)});
onAct("stg-newc",b=>{const t=$("custBody").querySelector("[data-arg=l]");draft.stage={...draft.stage,...(t?{l:t.value.trim()}:{}),c:b.dataset.arg};renderCust()});
onAct("stg-add",async()=>{const t=$("custBody").querySelector("[data-arg=l]"),d={...draft.stage,l:t.value.replace(/\s+/g," ").trim()};
  if(!d.l)return custErr(t,"Give the stage a name.");if(COLS.some(c=>c.l.toLowerCase()===d.l.toLowerCase()))return custErr(t,"There is already a stage with this name.");
  const l=cols(),k=newKey(d.l,[...CORE,...l.map(c=>c.k)]);l.splice(l.findIndex(c=>c.k===d.base)+1,0,{k,l:d.l,c:d.c,base:d.base});if(await saveCols(l,`Added "${d.l}"`)){draft.stage=null;custGo("pipeline","")}});
onAct("stg-set",(el,e,v)=>{const[k,p]=el.dataset.arg.split("|"),l=cols(),c=l.find(x=>x.k===k);if(!c)return;
  if(p==="l"){v=String(v).replace(/\s+/g," ").trim();if(!v)v=((AJDEF.config.pipeline.columns||[]).find(x=>x.k===k)||{}).l||c.l;if(l.some(x=>x.k!==k&&x.l.toLowerCase()===v.toLowerCase()))return custErr(el,"There is already a stage with this name.");custErr(el);el.value=v;if(c.l===v)return;c.l=v}
  else if(p==="on"){if(v)delete c.off;else{if(l.filter(x=>!x.off).length<2){toast("One stage has to stay on the board");renderCust();return}c.off=true}}else c.base=v;
  saveCols(l)});
onAct("stg-color",b=>{const l=cols(),c=l.find(x=>x.k===b.dataset.of);if(c){c.c=b.dataset.arg;saveCols(l)}});
onAct("stg-del",b=>{if(!tap2(b,"Tap again to delete"))return;const old=cols(),c=old.find(x=>x.k===b.dataset.arg);custGo("pipeline","");saveCols(old.filter(x=>x.k!==c.k)).then(ok=>ok&&toast(`Deleted "${c.l}"`,()=>saveCols(old)))});

function fieldPage(box,k){const isNew=k==="new",F=fields();let f=isNew?draft.field=draft.field||{l:"",type:"text",opts:[],show:false}:F.find(x=>x.k===k);if(!f){box.innerHTML=`<div class="card empty">This field is gone.</div>`;return}
  const n=isNew?0:rows.filter(r=>r.custom&&r.custom[k]!=null&&r.custom[k]!=="").length;
  redraw(box,Kit.group("",[Kit.text({l:"Name",val:f.l,act:"fld-set",arg:k+"|l",max:40}),Kit.pick({l:"Type",val:f.type||"text",act:"fld-set",arg:k+"|type",opts:TYPE,drop:true}),
      f.type==="choice"?Kit.area({l:"Choices, one per line",val:(f.opts||[]).join("\n"),act:"fld-set",arg:k+"|opts",rows:5,max:1200}):"",
      Kit.toggle({l:"Show on cards and in the list",on:!!f.show,act:"fld-set",arg:k+"|show"})],isNew?"":n?`Filled in for ${n} application${n===1?"":"s"}.`:"Not filled in yet.")
    +(isNew?`<div class="toolbar"><button class="btn" type="button" data-act="fld-add">Add field</button></div>`:Kit.group("",[Kit.button({l:"Delete this field",act:"fld-del",arg:k,bad:true,dis:!canEdit})],n?"What you filled in is kept and comes back if you undo.":"")))}
const okName=(el,v,k,F)=>{if(!v){custErr(el,"Give the field a name.");return false}if(F.some(x=>x.k!==k&&x.l.toLowerCase()===v.toLowerCase())){custErr(el,"There is already a field with this name.");return false}custErr(el);return true};
const lines=v=>[...new Set(String(v).split(/\n/).map(s=>s.replace(/\s+/g," ").trim().slice(0,60)).filter(Boolean))].slice(0,30);
onAct("fld-set",(el,e,v)=>{const[k,p]=el.dataset.arg.split("|"),F=fields(),isNew=k==="new",f=isNew?draft.field:F.find(x=>x.k===k);if(!f)return;if(p==="l"){v=String(v).replace(/\s+/g," ").trim();if(!okName(el,v,k,F))return}else if(p==="opts")v=lines(v);
  if(cfgSame(f[p],v))return;f[p]=v;if(isNew){if(p==="type"){const t=$("custBody").querySelector('[data-arg="new|l"]');if(t)f.l=t.value.trim();renderCust()}}else saveFields(F)});
onAct("fld-add",async()=>{const q=p=>$("custBody").querySelector(`[data-arg="new|${p}"]`),F=fields(),l=q("l").value.replace(/\s+/g," ").trim();if(!okName(q("l"),l,"new",F))return;const f={...draft.field,l},o=q("opts");if(f.type==="choice"){f.opts=lines(o?o.value:"");if(f.opts.length<2)return custErr(o,"Write at least two choices, one per line.")}else delete f.opts;
  F.push({k:newKey(l,F.map(x=>x.k)),...f});if(await saveFields(F,`Added "${l}"`)){draft.field=null;custGo("pipeline","")}});
onAct("fld-del",b=>{if(!tap2(b,"Tap again to delete"))return;const old=fields(),f=old.find(x=>x.k===b.dataset.arg);custGo("pipeline","");saveFields(old.filter(x=>x.k!==f.k)).then(ok=>ok&&toast(`Deleted "${f.l}"`,()=>saveFields(old)))});

custPart({id:"pipeline",l:"Stages and fields",group:2,order:3,ico:"i-board",tile:"--orange",note:"The steps an application goes through, and extra boxes you want to fill in.",val:()=>{const n=COLS.filter(c=>c.base).length+(cfg("pipeline").fields||[]).length;return n?n+" own":""},live:["pipeline"],on:["aj:rows"],reset:["pipeline"],
  title:s=>s==="stage/new"?"New stage":s==="field/new"?"New field":s.startsWith("stage/")?LABEL[s.slice(6)]||"Stage":s.startsWith("field/")?(FIELDS().find(f=>f.k===s.slice(6))||{}).l||"Field":"",
  render(box,sub){sub.startsWith("stage/")?stagePage(box,sub.slice(6)):sub.startsWith("field/")?fieldPage(box,sub.slice(6)):main(box)}});
})();

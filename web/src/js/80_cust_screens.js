/* ---------- Customize > Screens: the menu, the phone tab bar, the Dashboard cards (settings doc "layout"). Pages: names, cards.
   The same things can be dragged where they stand: 84_arrange.js ---------- */
(()=>{
const lay=()=>cfg("layout");
/* Customize itself always stays at the end of the menu */
const list=()=>screens(true).filter(s=>s.id!=="set");
const setList=(k,l)=>cfgSet("layout",{[k]:l.length?l:null});
onAct("scr-move",b=>{ordFocus(b);const ids=list().map(s=>s.id);setList("order",moveIn(ids,ids.indexOf(b.dataset.arg),+b.dataset.dir))});
onAct("scr-show",(el,e,v)=>{const id=el.dataset.arg,h=(lay().hidden||[]).filter(x=>x!==id);if(!v)h.push(id);setList("hidden",h)});
onAct("scr-name",(el,e,v)=>{const id=el.dataset.arg;v=String(v).replace(/\s+/g," ").trim().slice(0,24);const d=SCREENS.find(s=>s.id===id);cfgSet("layout",{names:{[id]:!v||v===d.l?null:v}})});
/* the same screen can't be in the bar twice: picking one that is there already swaps the two */
onAct("scr-tab",(el,e,v)=>{const i=+el.dataset.arg,t=navTabs().map(s=>s.id);const at=t.indexOf(v);if(at>=0&&t[i]!==undefined){t[at]=t[i];t[i]=v}else if(!v){t.splice(i,1)}else if(at<0){t[i]=v}cfgSet("layout",{tabs:t.filter(Boolean)})});
const cards=(o)=>cfgSet("layout",{cards:{...cfgClone(lay().cards||{}),...o}});
onAct("crd-move",b=>{ordFocus(b);const ids=dashCards(true).map(c=>c.id);cards({order:moveIn(ids,ids.indexOf(b.dataset.arg),+b.dataset.dir)})});
onAct("crd-show",(el,e,v)=>{const id=el.dataset.arg,h=((lay().cards||{}).hidden||[]).filter(x=>x!==id);if(!v)h.push(id);cards({hidden:h})});
onAct("kpi-move",b=>{ordFocus(b);const ids=dashKpis(true).map(k=>k.id);cfgSet("layout",{kpis:{order:moveIn(ids,ids.indexOf(b.dataset.arg),+b.dataset.dir)}})});
onAct("view-move",b=>{ordFocus(b);const ids=appViews().map(v=>v.id);cfgSet("layout",{views:moveIn(ids,ids.indexOf(b.dataset.arg),+b.dataset.dir)})});
onAct("kpi-show",(el,e,v)=>{const id=el.dataset.arg,h=((lay().kpis||{}).hidden||[]).filter(x=>x!==id);if(!v)h.push(id);cfgSet("layout",{kpis:{hidden:h}})});
/* starts it on the Dashboard: 84_arrange.js */
const holdRow=()=>Kit.group("",[Kit.button({l:"Rearrange",ico:"i-grip",act:"arr-start",dis:!canEdit})],"Or press and hold anything in the menu, the phone bar or on the Dashboard.");

function main(box){const S=list(),vis=screens(),tabs=navTabs().map(s=>s.id),links=navLinks().length;
  const opts=[["last","Where I left off"],...vis.map(s=>[s.id,s.name])],start=vis.some(s=>s.id===lay().start)?lay().start:"last";
  redraw(box,holdRow()+Kit.group("",[Kit.pick({l:"Open ApplyJet on",f:"layout.start",val:start,opts,drop:true}),
      subRow("screens","cards",{l:"Dashboard cards",sub:"Which ones, and in what order",val:dashCards().length+" of "+CARDS.length,ico:"i-grid",tile:"--blue"}),
      subRow("screens","names",{l:"Names",sub:"Call a screen what you like",val:Object.keys(lay().names||{}).length?Object.keys(lay().names).length+" changed":"",ico:"i-edit",tile:"--orange"}),
      subRow("connections","links",{l:"Links in the menu",sub:"Other websites, one tap away",val:links?String(links):"",ico:"i-link",tile:"--teal"})])
    +Kit.group("Menu",S.map((s,i)=>ordRow({id:s.id,l:s.name,ico:s.ico,tile:s.tile,first:!i,last:i===S.length-1,mv:"scr-move",sw:"scr-show",on:!s.hidden,lock:s.lock})),"A screen that is off keeps its data and is still found by search.")
    +Kit.group("Bar at the bottom on a phone",[0,1,2,3].map(i=>i<=tabs.length?Kit.pick({l:"Place "+(i+1),val:tabs[i]||"",act:"scr-tab",arg:i,drop:true,opts:[...(i===0&&tabs.length<2?[]:[["","Nothing"]]),...vis.map(s=>[s.id,s.name])]}):""),"Everything else is under More.")
    +Kit.group("Views in "+screenName("board"),appViews().map((v,i,l)=>ordRow({id:v.id,l:v.l,first:!i,last:i===l.length-1,mv:"view-move"})))
    +Kit.group("",[Kit.toggle({l:"Assistant button",sub:"The round chat button on every screen",on:lay().assistant!==false,f:"layout.assistant"})]))}
function names(box){redraw(box,Kit.group("",screens(true).map(s=>Kit.text({l:SCREENS.find(x=>x.id===s.id).l,val:s.named?s.name:"",act:"scr-name",arg:s.id,max:24})),"Leave a box empty to use the normal name."))}
function cardsPage(box){const C=dashCards(true),K=dashKpis(true);
  redraw(box,Kit.group("Cards",C.map((c,i)=>ordRow({id:c.id,l:c.l,sub:c.note,first:!i,last:i===C.length-1,mv:"crd-move",sw:"crd-show",on:!c.hidden})))
    +Kit.group("Number boxes",K.map((k,i)=>ordRow({id:k.id,l:k.l,first:!i,last:i===K.length-1,mv:"kpi-move",sw:"kpi-show",on:!k.hidden}))))}
custPart({id:"screens",l:"Screens",group:2,order:2,ico:"i-grid",tile:"--indigo",note:"The menu, the phone bar and the Dashboard.",val:()=>{const n=screens(true).filter(s=>s.hidden).length;return n?n+" off":""},live:["layout"],reset:["layout"],
  title:s=>({names:"Names",cards:"Dashboard cards"})[s]||"",render(box,sub){sub==="names"?names(box):sub==="cards"?cardsPage(box):main(box)}});
})();

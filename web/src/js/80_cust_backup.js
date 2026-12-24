/* ---------- Customize > Backup: keep, load or reset the whole setup; the ways to get data out and in ---------- */
(()=>{
const NAME={profile:"Your profile",look:"Look",layout:"Screens",pipeline:"Stages and fields",resume:"Resume format",ai:"AI",sources:"Job sites",connections:"Connections"};
const GO={profile:["profile",""],look:["look",""],layout:["screens",""],pipeline:["pipeline",""],resume:["resume",""],ai:["connections","ai"],sources:["connections","sites"],connections:["connections","apps"]};
/* "Look, Prompts (2)": the changed settings in words */
function parts(ids){const out=[];Object.keys(NAME).forEach(k=>{if(ids.includes(k))out.push({k,l:NAME[k],go:GO[k]})});
  [["prompt.","Prompts",["prompts",""]],["agent.","Agents",["agents",""]],["skill.","Skills",["agents",""]]].forEach(([p,l,go])=>{const n=ids.filter(i=>i.startsWith(p)).length;if(n)out.push({k:p,l,n,go})});return out}
const words=l=>l.map(p=>p.l+(p.n?` (${p.n})`:"")).join(", ");
let file=null;
custPart({id:"backup",l:"Backup",group:4,order:2,ico:"i-box",tile:"--gray",note:"Keep a copy, move to another account, or start again.",val:()=>{const n=parts(Object.keys(cfgRaw)).length;return n?n+" changed":""},live:null,on:["aj:config"],
  render(box){const ch=parts(Object.keys(cfgRaw));
    redraw(box,Kit.group("Setup",[Kit.button({l:"Save my setup to a file",act:"bk-save",ico:"i-dl",dis:!ch.length}),
        `<label class="irow ibtn noic filebtn">${ico("i-ul")}<span>Load a setup file</span><input type="file" id="bkFile" accept=".json,application/json"${canEdit?"":" disabled"}></label>`],"Everything in Customize, without your notes about the right to work. Applications and resumes are not part of it.")
      +Kit.group("Data",[Kit.button({l:"Save applications and more to a file",act:"bk-export",ico:"i-dl"}),Kit.button({l:"Bring in applications from a file",act:"open-import",ico:"i-ul",dis:!canEdit}),Kit.button({l:"Tidy up",act:"tidy",ico:"i-check",dis:!canEdit})])
      +(ch.length?Kit.group("What you changed",[...ch.map(p=>subRow(p.go[0],p.go[1],{l:p.l,val:p.n?String(p.n):""})),Kit.button({l:"Reset everything",act:"bk-reset",bad:true,dis:!canEdit})]):`<p class="grp-f">Nothing is changed: you are using the normal settings.</p>`))}});
onAct("bk-save",()=>saveFile("ApplyJet-setup-"+T+".json",JSON.stringify(cfgExport(),null,1)));
onAct("bk-export",()=>openExport());
document.addEventListener("change",async e=>{if(e.target.id!=="bkFile")return;const f=e.target.files&&e.target.files[0];e.target.value="";if(!f)return;let o=null,why="";
  try{if(f.size>4e6)throw new Error("That file is too large to be an ApplyJet setup");o=JSON.parse(await f.text())}catch(x){why=/too large/.test(x.message)?x.message:"That file can't be read. Choose the .json file you saved here."}
  if(o&&!(o.app==="ApplyJet"&&o.kind==="setup"&&cfgIsObj(o.config))){why="That isn't an ApplyJet setup file.";o=null}
  const ids=o?Object.keys(o.config).filter(k=>CFG_ID.test(k)&&cfgIsObj(o.config[k])):[];if(o&&!ids.length){why="There are no settings in that file.";o=null}
  file=o;if(!o){openSheet({title:"Load a setup",body:`<p>${esc(why)}</p>`,foot:`<button class="btn" type="button" data-act="sheet-x">OK</button>`});return}
  openSheet({title:"Load this setup?",body:`<p><b>${esc(f.name)}</b>${o.saved?`, saved ${esc(fmt(o.saved))}`:""}</p><p>It changes: ${esc(words(parts(ids)))}. Settings that are not in the file stay as they are.</p>`,foot:`<button class="btn ghost" type="button" data-act="sheet-x">Cancel</button><button class="btn" type="button" data-act="bk-load">Load</button>`})});
const putBack=async old=>{for(const id of new Set([...Object.keys(cfgRaw),...Object.keys(old)]))if(!cfgSame(cfgRaw[id],old[id]))await cfgSave(id,old[id])};
onAct("bk-load",async b=>{if(!file)return;b.disabled=true;const old=cfgClone(cfgRaw);try{await cfgImport(file);closeSheet();toast("Setup loaded",()=>putBack(old))}catch(e){closeSheet();toast(e.message||"Couldn't load it")}file=null});
onAct("bk-reset",async b=>{if(!tap2(b,"Tap again to reset everything"))return;const old=cfgClone(cfgRaw);b.disabled=true;await putBack({});toast("Everything is back to normal",()=>putBack(old))});
})();

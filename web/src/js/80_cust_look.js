/* ---------- Customize > Look: colour, light and dark, glass, text size, space (settings doc "look"). Light or dark is remembered per device ---------- */
(()=>{
const ACC=[["forest","Blue","blue"],["ocean","Indigo","indigo"],["plum","Purple","purple"],["ember","Orange","orange"],["teal","Teal","teal"]];
const now=()=>root.dataset.accent;
const name=()=>now()==="custom"?"Own colour":(ACC.find(a=>a[0]===now())||ACC[0])[1];
/* what was picked on this device before Customize existed no longer counts once something is chosen here */
const forget=k=>{try{localStorage.removeItem(k)}catch(e){}};
onAct("look-accent",b=>{forget("jh-accent");cfgSet("look",{accent:b.dataset.arg}).then(()=>{applyLook();renderCust()})});
onAct("look-hex",(el,e,v)=>{forget("jh-accent");cfgSet("look",{accent:"custom",hex:v})});
onAct("look-surface",(el,e,v)=>{forget("jh-look");cfgSet("look",{surface:v}).then(()=>{applyLook();renderCust()})});
onAct("look-theme",(el,e,v)=>{store.set("jh-theme",v==="auto"?"":v);applyLook()});
custPart({id:"look",l:"Look",group:2,order:1,ico:"i-brush",tile:"--pink",note:"You see every change right away.",val:name,live:["look"],on:["aj:look"],reset:["look"],
  render(box){const L=cfg("look"),hex=/^#[0-9a-f]{6}$/i.test(L.hex)?L.hex:"#0a84ff",dis=canEdit?"":" disabled";
    redraw(box,Kit.group("Colour",[`<div class="irow noic swrow"><div class="swatches" role="group" aria-label="Colour">${ACC.map(([k,l,c])=>`<button type="button" class="sw" data-act="look-accent" data-arg="${k}" data-c="${c}" aria-pressed="${now()===k}"${dis}><span></span>${l}</button>`).join("")}
        <label class="sw own" data-on="${now()==="custom"}"><span${now()==="custom"?` style="background:${esc(hex)}"`:""}></span>Own<input type="color" value="${esc(hex)}" data-chg="look-hex" aria-label="Own colour"${dis}></label></div></div>`],"Any colour works: ApplyJet makes it darker or lighter where text needs it.")
      +Kit.group("Light and dark",[Kit.pick({l:"Appearance",val:store.get("jh-theme","")||"auto",act:"look-theme",opts:[["auto","Automatic"],["light","Light"],["dark","Dark"]]})],"For this device only.")
      +Kit.group("Style",[Kit.pick({l:"Bars and buttons",val:root.dataset.look,act:"look-surface",opts:[["glass","Glass"],["classic","Solid"]]}),
        Kit.pick({l:"Text size",f:"look.text",opts:[["s","Small"],["m","Normal"],["l","Large"]]}),
        Kit.pick({l:"Space",f:"look.density",opts:[["cosy","Roomy"],["compact","Compact"]]})]))}});
})();

/* ---------- look: colours, glass, text size. Set in Customize > Look; light or dark is remembered per device ---------- */
const root=document.documentElement;
/* a custom colour: work out filled, text and soft versions that stay readable in light and dark */
const hexRgb=h=>{const m=/^#?([0-9a-f]{6})$/i.exec(String(h||""));return m?[0,2,4].map(i=>parseInt(m[1].slice(i,i+2),16)):null};
const rgbHex=c=>"#"+c.map(v=>Math.max(0,Math.min(255,Math.round(v))).toString(16).padStart(2,"0")).join("");
const lum=c=>{const f=c.map(v=>{v/=255;return v<=.03928?v/12.92:Math.pow((v+.055)/1.055,2.4)});return .2126*f[0]+.7152*f[1]+.0722*f[2]};
const contrast=(a,b)=>{const x=lum(a),y=lum(b);return(Math.max(x,y)+.05)/(Math.min(x,y)+.05)};
const mixTo=(c,to,ok)=>{let o=c;for(let i=0;i<=20;i++){o=c.map((v,k)=>v+(to[k]-v)*i/20);if(ok(o))return o}return o};
function customAccent(hex,dark){const c=hexRgb(hex);if(!c)return null;const W=[255,255,255],K=[0,0,0],card=dark?[28,28,30]:W;
  const fill=mixTo(c,K,x=>contrast(x,W)>=4.6),text=mixTo(c,dark?W:K,x=>contrast(x,card)>=(dark?5.5:5)),deep=c.map((v,i)=>fill[i]*(dark?.5:.72));
  return{"--a-pop":rgbHex(c),"--a":rgbHex(fill),"--a-t":rgbHex(text),"--a-soft":`rgba(${c.join(",")},${dark?.22:.13})`,"--a-deep":rgbHex(deep),"--a-ink":"#ffffff"}}
const isDark=()=>root.dataset.theme?root.dataset.theme==="dark":matchMedia("(prefers-color-scheme: dark)").matches;
function applyLook(){const L=cfg("look"),th=store.get("jh-theme","");if(th==="light"||th==="dark")root.dataset.theme=th;else delete root.dataset.theme;
  /* a colour or a solid look picked on this device before Customize existed still counts until one is saved */
  const own=cfgRaw.look||{};let old=null;try{old=localStorage.getItem("jh-look")}catch(e){}
  root.dataset.accent=own.accent||store.get("jh-accent",null)||L.accent||"forest";root.dataset.look=own.surface||(old==="classic"?"classic":L.surface)||"glass";root.dataset.text=L.text||"m";root.dataset.density=L.density||"cosy";
  const vars=root.dataset.accent==="custom"?customAccent(L.hex,isDark()):null;["--a-pop","--a","--a-t","--a-soft","--a-deep","--a-ink"].forEach(k=>vars?root.style.setProperty(k,vars[k]):root.style.removeProperty(k));
  document.dispatchEvent(new CustomEvent("aj:look"));drawTopo()}
$("themeBtn").addEventListener("click",()=>{store.set("jh-theme",isDark()?"light":"dark");applyLook()});
matchMedia("(prefers-color-scheme: dark)").addEventListener?.("change",()=>applyLook());
onCfg(["look"],applyLook);

/* topographic line texture (canvas) */
function drawTopo(){document.querySelectorAll("canvas[data-topo]").forEach(cv=>{const r=cv.getBoundingClientRect();if(!r.width)return;const dpr=devicePixelRatio||1;cv.width=r.width*dpr;cv.height=r.height*dpr;const x=cv.getContext("2d");x.scale(dpr,dpr);x.strokeStyle="rgba(255,255,255,.55)";x.lineWidth=1;
  for(let i=0;i<9;i++){x.beginPath();for(let px=0;px<=r.width;px+=6){const y=r.height*(i/8)+Math.sin(px/38+i*1.3)*10+Math.cos(px/71+i)*8;px?x.lineTo(px,y):x.moveTo(px,y)}x.stroke()}})}
addEventListener("resize",()=>{clearTimeout(drawTopo._t);drawTopo._t=setTimeout(drawTopo,150)});

/* ---------- toasts ---------- */
function toast(text,undo){const el=document.createElement("div");el.className="toast";const s=document.createElement("span");s.textContent=text;el.appendChild(s);
  if(undo){const b=document.createElement("button");b.type="button";b.textContent="Undo";b.onclick=()=>{undo();el.remove()};el.appendChild(b)}
  $("toasts").appendChild(el);while($("toasts").children.length>3)$("toasts").firstElementChild.remove();setTimeout(()=>el.remove(),undo?6000:2600)}

/* move an application to a stage: a core status or an extra stage key. Shows Undo, puts it back when the save fails */
function setStatus(id,key,note){if(!canEdit){roMsg();return false}const r=rows.find(x=>x.id===id);if(!r||stageKey(r)===key)return false;
  if(!col){toast("Sign in to claude.ai to save changes");return false}const patch=stagePatch(r,key,note);
  const prev=Object.fromEntries(Object.keys(patch).map(k=>[k,r[k]===undefined?null:r[k]]));Object.assign(r,patch);renderAll();
  const back=()=>{const x=rows.find(y=>y.id===id);if(x)Object.assign(x,prev);renderAll();if(openId===id)openDrawer(id)};
  Promise.resolve().then(()=>col.doc(id).update(patch)).then(()=>toast(`${r.company} moved to ${LABEL[key]||key}`,()=>{back();col.doc(id).update(prev).catch(e=>{noteDenied(e);toast("Couldn't undo: "+(e.message||e.code||"try again"))})}),
    e=>{back();noteDenied(e);toast("Couldn't save: "+(e.message||e.code||"try again"))});return true}

/* ---------- count-up ---------- */
const reduce=matchMedia("(prefers-reduced-motion: reduce)").matches;
function countTo(el,to){if(!el)return;const from=+el.dataset.v||0;el.dataset.v=to;if(reduce||from===to){el.textContent=to;return}const t0=performance.now();
  const step=t=>{const p=Math.min(1,(t-t0)/700);el.textContent=Math.round(from+(to-from)*(1-Math.pow(1-p,3)));if(p<1&&+el.dataset.v===to)requestAnimationFrame(step)};requestAnimationFrame(step)}

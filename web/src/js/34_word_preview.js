/* ---------- preview of a resume or letter ----------
   Drawn from the same blocks and measures as the Word file (36_md_docx.js), with Word's own rules for where a page ends.
   No library, no scroll box of its own, and it draws itself again when the width, the format or the contact details change.
     wordPreview(md,el,{kind,mode,page,r}) fills el. r = the resume or application it is for (the paper follows its country). mode "auto": real pages to scale when there is room (560 px), else a version that is
                                          easy to read on a phone, with a mark where the next page starts. mode "page": always real pages;
                                          page: only this one (0 = the first)
     mdPreview(md,kind,r)                 the easy-to-read version as HTML
     wordPages(md,kind,r)                 {n,full,limit}: about how many pages, how full the last one is (0 to 1), and the limit from Customize */
const WP=(()=>{
const PX=96/72,CM=96/2.54,state=new WeakMap();
const r2=v=>Math.round(v*100)/100;
/* ---- fonts: use the real one when this device has it, else a free one with the same letter widths ---- */
const has={},asked={};
function known(font){if(font in has)return has[font];const c=document.createElement("canvas").getContext("2d"),t="mmmwwwillIW0129&";const w=f=>{c.font="72px "+f;return c.measureText(t).width};return has[font]=["monospace","serif"].some(b=>w(`"${font}",${b}`)!==w(b))}
function family(font){const web=(FMT.FONTS[font]||[])[2]||"";if(!known(font)&&web&&!known(web)&&!asked[web]){asked[web]=1;const l=document.createElement("link");l.rel="stylesheet";l.href="https://fonts.googleapis.com/css2?family="+web.replace(/ /g,"+")+":wght@400;700&display=swap";
    l.onload=()=>Promise.all([400,700].map(w=>document.fonts.load(`${w} 16px "${web}"`))).then(()=>{delete has[web];again(true)}).catch(()=>{});document.head.appendChild(l)}
  return`"${font}",${web?`"${web}",`:""}${/^(?:Georgia|Cambria|Garamond|Times)/.test(font)?"serif":"sans-serif"}`}
/* ---- HTML ---- */
const CLS={name:"name",contact:"contact",h:"h",job:"job",co:"co",li:"li",p:"p",lp:"lp"};
function vars(s){const v={"--dx-f":family(s.font),"--dx-lh":r2((s.up+s.down)*s.line*1000)/1000,"--dx-li":r2(Math.max(0,1.005-s.up)*s.line*1000)/1000,"--dx-c":"#"+s.color,"--dx-al":s.left?"left":"center"};
  for(const k in CLS){v["--z-"+k]=r2(s.z[k]*PX)+"px";v["--b-"+k]=r2(s.gap[k][0]*PX)+"px";v["--a-"+k]=r2(s.gap[k][1]*PX)+"px"}
  return Object.entries(v).map(([k,x])=>k+":"+x).join(";").replace(/"/g,"&quot;")}
function para(b,s){const c=`class="d-${CLS[b.t]}${b.t==="h"&&s.rule?" ln":""}"`;
  if(b.t==="lp")return`<p ${c}>${b.x.map(mdInline).join("<br>")}</p>`;
  if(b.t==="co")return`<p ${c}><span>${mdInline(b.x)}</span><span>${mdInline(b.r)}</span></p>`;
  if(b.t==="name"||b.t==="contact")return`<p ${c}>${esc(b.x)}</p>`;
  return`<p ${c}>${mdInline(b.t==="h"&&s.caps?b.x.toUpperCase():b.x)}</p>`}
/* ---- pages ----
   Word's rules: a line never splits, a heading stays with the next line, a job stays together, the space above the first line of a page
   is dropped, and the last line may stand on the edge without its extra line spacing. Checked against Word with web/test/docx_parity.py --word */
let ruler=null;
function layout(list,s){if(!ruler){ruler=document.createElement("div");ruler.setAttribute("aria-hidden","true");ruler.className="dx dx-ruler";document.body.appendChild(ruler)}
  const w=(s.pw-2*s.side)*CM,H=(s.ph-2*s.top)*CM;ruler.style.cssText=vars(s).replace(/&quot;/g,'"')+";width:"+r2(w)+"px";ruler.innerHTML=list.map(b=>para(b,s)).join("");
  const box=ruler.getBoundingClientRect(),k=box.width/w||1,ps=[...ruler.children].map((p,i)=>{const r=p.getBoundingClientRect();return{top:(r.top-box.top)/k,end:(r.bottom-box.top)/k-(s.up+s.down)*(s.line-1)*s.z[list[i].t]*PX}});ruler.textContent="";
  const out=[[]];let start=0;const fits=j=>ps[j].end-ps[start].top<=H+.3,add=j=>out[out.length-1].push(j),next=j=>{start=j;out.push([])};
  for(let i=0;i<ps.length;){let e=i;while(e<ps.length-1&&list[e].keep)e++;
    if(!fits(e)&&i>start)next(i);
    for(let j=i;j<=e;j++){if(!fits(j)&&j>start)next(j);add(j)}
    i=e+1}
  return{pages:out,full:ps.length?Math.min(1,(ps[ps.length-1].end-ps[start].top)/H):0}}
function read(md,kind,R){R=R||FMT.look();const s=FMT.spec(kind,R),list=FMT.blocks(md,kind,R),l=layout(list,s);return{s,list,pages:l.pages,full:l.full}}
const limit=kind=>kind==="letter"?1:+((cfg("resume").limits||{}).pages)||2;
function count(n,kind){const max=limit(kind),over=n>max;return`<p class="dx-n${over?" over":""}">About ${n} page${n===1?"":"s"}${over?`. ${kind==="letter"?"A letter fits on one page":`Your limit is ${max}`}`:""}</p>`}
/* one page of paper, scaled to a width in px */
function sheet(d,n,width){const w=d.s.pw*CM,h=d.s.ph*CM,z=width/w;return`<div class="dx-page" style="width:${r2(w*z)}px;height:${r2(h*z)}px"><div class="dx" style="${vars(d.s)};width:${r2(w)}px;height:${r2(h)}px;padding:${r2(d.s.top*CM)}px ${r2(d.s.side*CM)}px;transform:scale(${Math.round(z*1e4)/1e4})">${(d.pages[n]||[]).map(i=>para(d.list[i],d.s)).join("")}</div></div>`}
/* the version for reading: the page as wide as the screen, a mark where the next page starts */
function flow(d,kind){return`<div class="dx dx-flow" style="${vars(d.s)}">${d.pages.map((p,n)=>(n?`<div class="dx-br"><span>Page ${n+1}</span></div>`:"")+p.map(i=>para(d.list[i],d.s)).join("")).join("")}</div>`+count(d.pages.length,kind)}
/* ---- live previews ---- */
const mark=r=>JSON.stringify([FMT.look(r),pf().name,pf().contact]);
function draw(el){const st=state.get(el);if(!st)return null;const w=el.clientWidth;if(!w)return null;st.w=w;st.m=mark(st.r);const d=read(st.md,st.kind,FMT.look(st.r)),n=d.pages.length;
  el.innerHTML=st.mode==="page"||w>=560?(st.page!=null?sheet(d,Math.min(st.page,n-1),w):`<div class="dx-pages">${d.pages.map((_,i)=>sheet(d,i,Math.min(w,d.s.pw*CM))).join("")}</div>${count(n,st.kind)}`):flow(d,st.kind);
  return{n,full:d.full}}
const seen=typeof ResizeObserver==="function"?new ResizeObserver(es=>es.forEach(e=>{const el=e.target,st=state.get(el);if(!st||!el.isConnected){seen.unobserve(el);return}if(Math.abs(el.clientWidth-(st.w||0))>1)draw(el)})):null;
function again(all){requestAnimationFrame(()=>{document.querySelectorAll(".wpv").forEach(el=>{const st=state.get(el);if(st&&(all||st.m!==mark(st.r)))draw(el)})})}
onCfg(["resume","profile"],()=>again());
return{read,sheet,flow,draw,limit,count,
  into(md,el,o){if(!el)return null;o=o||{};state.set(el,{md:String(md||""),kind:o.kind==="letter"?"letter":"resume",mode:o.mode||"auto",page:o.page,r:o.r});el.classList.add("wpv");const r=draw(el);if(seen)seen.observe(el);return r}}
})();
const wordPreview=(md,el,o)=>WP.into(md,el,o);
const mdPreview=(md,kind,r)=>WP.flow(WP.read(md,kind,FMT.look(r)),kind);
const wordPages=(md,kind,r)=>{const d=WP.read(md,kind,FMT.look(r));return{n:d.pages.length,full:d.full,limit:WP.limit(kind)}};

/* ---------- page frame: the title in the phone's top bar, and the More sheet ----------
   html.jh-scrolled = the page has moved; html.jh-compact = the large title is out of sight, so its text shows in the top bar and the
   search box shrinks to a round button (css: 02_shell.css, 61_dash.css). The More sheet is filled by renderNav() in 12_nav.js.
   closeMore() closes it from anywhere. ---------- */
(()=>{
/* the page title moves into the top bar once the large one has scrolled away (phone) */
const bar=document.querySelector(".top"),small=$("navTitle");let raf=0;
function title(){raf=0;root.classList.toggle("jh-scrolled",(window.scrollY||0)>2);const h=document.querySelector(".view:not([hidden]) .head h1")||document.querySelector(".view:not([hidden]) h2");let away=false;
  if(h){small.textContent=h.textContent;const b=h.getBoundingClientRect();away=b.height>0&&b.bottom<bar.getBoundingClientRect().bottom+2}root.classList.toggle("jh-compact",away)}
const soon=()=>{if(!raf)raf=requestAnimationFrame(title)};
addEventListener("scroll",soon,{passive:true});addEventListener("resize",soon);["aj:view","aj:config"].forEach(n=>document.addEventListener(n,soon));title();

/* the More sheet: every screen that isn't in the tab bar, Export and the person's own links */
const sheet=$("moreSheet"),scrim=$("moreScrim"),isOpen=()=>sheet.classList.contains("open");let back=null;
/* the button is drawn again when the menu changes, so look it up every time */
const say=on=>{const b=$("bMore");if(b)b.setAttribute("aria-expanded",String(on))};
function openMore(){back=document.activeElement;sheet.inert=false;sheet.scrollTop=0;sheet.classList.add("open");scrim.classList.add("on");say(true);
  setTimeout(()=>{const f=sheet.querySelector('.sheet-list [aria-current="page"]')||sheet.querySelector(".sheet-list :is(button,a)");if(f&&isOpen())f.focus({preventScroll:true})},80)}
function closeMore(focus){if(!isOpen())return;sheet.classList.remove("open");scrim.classList.remove("on");sheet.inert=true;say(false);if(focus){const b=back&&back.isConnected?back:$("bMore");if(b)b.focus({preventScroll:true})}}
window.closeMore=closeMore;
document.addEventListener("click",e=>{if(e.target.closest("#bMore"))isOpen()?closeMore(true):openMore()});
scrim.addEventListener("click",()=>closeMore(true));$("moreClose").addEventListener("click",()=>closeMore(true));
sheet.addEventListener("click",e=>{if(e.target.closest("[data-v],[data-act],[data-open-export],a[href]"))closeMore(false)});
document.addEventListener("keydown",e=>{if(!isOpen())return;if(e.key==="Escape"){closeMore(true);return}if(e.key!=="Tab")return;
  /* Tab stays inside the sheet */
  const f=[...sheet.querySelectorAll("button:not([disabled]),a[href]")].filter(x=>x.offsetParent!==null),a=f[0],z=f[f.length-1];if(!a)return;if(e.shiftKey&&document.activeElement===a){e.preventDefault();z.focus()}else if(!e.shiftKey&&document.activeElement===z){e.preventDefault();a.focus()}});
/* swipe down on the top part closes it */
let y0=null;sheet.addEventListener("pointerdown",e=>{if(e.target.closest(".grabber,.sheet-h"))y0=e.clientY});
addEventListener("pointerup",e=>{if(y0!=null&&e.clientY-y0>60)closeMore(true);y0=null});addEventListener("pointercancel",()=>{y0=null});
matchMedia("(min-width:861px)").addEventListener?.("change",e=>{if(e.matches)closeMore(false)});
})();

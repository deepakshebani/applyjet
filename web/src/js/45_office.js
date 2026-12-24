/* ---------- the office: one small picture of everybody at their desk ----------
   agOffice([{name,c,list:[{id,name,ico,st,say}]}]) gives the HTML: one block per room, one desk per agent. A tap opens the agent.
   st "work" = lit screen and typing hands, "bad" = a red sign, "off" = an empty chair, everything else = sitting there, screen asleep.
   The names are readable at every size, so there is nothing to zoom or drag and the page scrolls right over it.
   Only a desk that is really working moves, and only while the picture is on the screen (agOfficePlay). Colours: 29_office.css. ---------- */
const agOffice=(()=>{
/* isometric: x runs down to the right, y down to the left, z up */
const P=(x,y,z)=>((x-y)*.866).toFixed(1)+","+((x+y)*.5-(z||0)).toFixed(1);
const face=(c,...p)=>`<path class="${c}" d="M${p.map(a=>P(...a)).join("L")}Z"/>`;
const cube=(c,x,y,z,w,d,h)=>face(c+" of-l",[x,y+d,z+h],[x+w,y+d,z+h],[x+w,y+d,z],[x,y+d,z])+face(c+" of-r",[x+w,y,z+h],[x+w,y+d,z+h],[x+w,y+d,z],[x+w,y,z])+face(c+" of-t",[x,y,z+h],[x+w,y,z+h],[x+w,y+d,z+h],[x,y+d,z+h]);
const line=(a,b)=>`<path d="M${P(...a)}L${P(...b)}"/>`;
const FLOOR=cube("of-fl",0,0,-3,54,54,3);
const DESK=cube("of-w",5,8,0,45,18,15)+cube("of-m",20,13,15,8,4,3)+cube("of-m",11,14,18,26,2,17)+face("of-s",[12.5,16,33.5],[35.5,16,33.5],[35.5,16,19.5],[12.5,16,19.5])
  +`<g class="of-li">${line([15,16,30],[28,16,30])}${line([15,16,26.5],[33,16,26.5])}${line([15,16,23],[24,16,23])}</g>`+face("of-k",[15,20,15.2],[32,20,15.2],[32,24.6,15.2],[15,24.6,15.2]);
const SEAT=`<ellipse class="of-sh" cx="-13" cy="32" rx="12" ry="5.5"/><path class="of-po" d="M${P(24,39,6)}L${P(24,39,0)}"/>`+cube("of-c",16,32,6,16,14,3);
const BACK=cube("of-c",16,46,9,16,2.5,15);
const BODY=`<path class="of-a" d="M-16 12Q-10 6-4.5 5.5"/><rect class="of-sh1" x="-20" y="6" width="15.5" height="20" rx="7.3"/><path class="of-a of-a2" d="M-6.5 13Q-1 14 4 10.5"/>
  <circle class="of-sk" cx="-12" cy="-1" r="6.3"/><path class="of-ha" d="M-6 1.6A6.7 6.7 0 1 1-8.6-6.9C-8-4.6-8.7-2-6 1.6Z"/>`;
/* the same person always looks the same */
const look=id=>{let h=0;for(const c of id)h=(h*31+c.charCodeAt(0))>>>0;return`h${h%4} s${(h>>3)%3}`};
const desk=a=>`<svg viewBox="-48 -25 96 84" aria-hidden="true" focusable="false">${FLOOR}${DESK}<g transform="translate(27 13)"><rect class="of-b" x="-8" y="-16" width="16" height="16" rx="4.5"/><use class="of-i" href="#${a.ico}" x="-5.5" y="-13.5" width="11" height="11"/></g>${SEAT}${a.st==="off"?"":`<g class="${look(a.id)}">${BODY}</g>`}${BACK}${a.st==="bad"?`<circle class="of-x" cx="-28" cy="-12" r="8"/><path class="of-xi" d="M-28-16v5M-28-8.2v.1"/>`:""}</svg>`;

/* animations run only while the picture can be seen */
let io=null,el=null;
window.agOfficePlay=()=>{const now=document.querySelector(".ofrooms");if(now===el)return;if(io)io.disconnect();el=now;if(!now)return;
  if(!window.IntersectionObserver){now.classList.add("play");return}io=new IntersectionObserver(l=>l.forEach(x=>x.target.classList.toggle("play",x.isIntersecting)));io.observe(now)};

return rooms=>`<div class="ofrooms">${rooms.map(r=>`<div class="ofroom" data-c="${r.c}" style="--n:${Math.min(4,r.list.length)}"><h3>${esc(r.name)}</h3><div class="ofdesks">${r.list.map(a=>`<button type="button" class="ofdesk st-${a.st}" data-act="ag-open" data-arg="${esc(a.id)}" aria-label="${esc(a.name)}, ${esc(a.say)}">${desk(a)}<span>${esc(a.name)}</span></button>`).join("")}</div></div>`).join("")}</div>`;
})();

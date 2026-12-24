/* ---------- clients: one app, many people ----------
   The owner's own data is at the top of the database ("applications/x"). Every client has the same collections below their own record
   ("clients/nora/applications/x"), so nothing of one person can end up in the list of another.
     clients             the records, by name: {id,name,email,phone,city,status(active|paused|ended),plan,start,end,permission,
                         consent_on,consent_submit_on,external{},run{by,until},stats{},notes}
     clientId            whose data is on the screen; "" = the owner
     clientNow()         the record of the open client, or null
     openClient(id)      show another person everywhere; openClient("") goes back to the owner
     onClient(fn)        fn runs when another person is opened: forget what was typed, found or counted for the last one
     onClientLeave(fn)   fn runs before another person is opened and may return a promise: finish a delayed save, stop what is running
     clientAsk(fn)       fn returns a reason to ask before leaving ("You have unsaved text in Customize."), or ""
     clientDb(root,id)   the database as one person sees it: .doc and .collection are theirs, .all.doc and .all.collection are the real paths
   Shared by everybody: the cloud runner and its requests, agents, the workflow text, and the settings that are not in CFG_OWN (00_config.js). */
let clientId="",clients=[];
const CL_ID=/^[a-z0-9][a-z0-9-]{0,39}$/;
const CL_SHARED=/^(?:(?:clients|cloud_runs|agent_runs|agent_events|requests|workflow)(?:\/|$)|settings\/(?:cloud|cloud_control|gmail_watch)$)/;
const clientNow=()=>clientId?clients.find(c=>c.id===clientId)||{id:clientId,name:clientId,status:""}:null;
const onClient=fn=>document.addEventListener("aj:client",()=>{try{fn(clientId)}catch(e){console.error(e)}});
const CL_ASKS=[],CL_LEAVES=[];const clientAsk=fn=>{CL_ASKS.push(fn)},onClientLeave=fn=>{CL_LEAVES.push(fn)};
/* requests, runs and faults are in shared collections with the field "client" (empty or "me" = the owner) */
const isMine=d=>(d&&d.client&&d.client!=="me"?d.client:"")===clientId;
/* a name for something kept in this browser, so that every person has their own: clientKey("jh-qr") */
const clientKey=k=>clientId?k+"@"+clientId:k;

/* every listener started through this database ends with stop(), whoever started it */
function clientDb(root,id){const offs=[],pre=id?"clients/"+id+"/":"";
  /* the standard answers belong to a person, the rest of the workflow to everybody */
  const at=p=>!pre||(CL_SHARED.test(p)&&p!=="workflow/answers")?p:pre+p;
  const wrap=(r,sub)=>{const o={id:r.id,path:r.path,get:()=>r.get(),onSnapshot(ok,bad){const off=r.onSnapshot(ok,bad);offs.push(off);return off}};
    if(r.where)Object.assign(o,{where:(...a)=>wrap(r.where(...a)),orderBy:(...a)=>wrap(r.orderBy(...a)),limit:n=>wrap(r.limit(n))});
    if(r.add)Object.assign(o,{add:d=>r.add(d),doc:x=>x===undefined?wrap(r.doc()):sub?sub(x):wrap(r.doc(x))});
    if(r.set)Object.assign(o,{set:d=>r.set(d),update:d=>r.update(d),delete:()=>r.delete(),collection:c=>wrap(r.collection(c))});return o};
  return{root,client:id||"",all:{doc:p=>wrap(root.doc(p)),collection:p=>wrap(root.collection(p))},
    doc:p=>wrap(root.doc(at(p))),collection:p=>wrap(root.collection(at(p)),x=>wrap(root.doc(at(p+"/"+x)))),
    stop(){offs.splice(0).forEach(f=>{try{f&&f()}catch(e){}})}}}

/* open another person. What was changed is saved first; unsaved text is asked about. */
let clientMoving=false;
async function openClient(id,sure){id=id||"";if(id===clientId||clientMoving)return id===clientId;
  if(id&&!clients.some(c=>c.id===id)){toast("This client is not here any more");return false}
  const why=sure?"":CL_ASKS.map(f=>{try{return f()}catch(e){return""}}).find(Boolean);
  if(why){openSheet({title:"Leave without saving?",body:`<p class="sub">${esc(why)}</p>`,foot:`<button class="btn ghost" type="button" data-act="sheet-x">Stay</button><button class="btn" type="button" data-act="cl-open" data-arg="${esc(id)}" data-sure="1">Leave</button>`});return false}
  clientMoving=true;try{closeSheet();if(openId)closeAll();await Promise.allSettled(CL_LEAVES.map(async f=>f()));await cfgIdle();$("toasts").innerHTML="";
    if(dbRef)dbRef.stop();clientId=id;ui.client=id;ui.f=Object.assign({},FBLANK);saveUI();
    rows=[];contacts=[];resumes=[];requests=[];outreach=[];inspo=[];pool=[];agRuns=[];agEvents=[];flow=flow.filter(d=>d.id!=="answers");crmDoc=null;settings={weekly_target:15};
    document.documentElement.classList.toggle("for-client",!!id);
    document.dispatchEvent(new CustomEvent("aj:client"));
    if(dbRef)dbFollow(dbRef.root);renderAll();if(ui.view)show(ui.view)}
  finally{clientMoving=false}
  toast(id?"You are now working for "+(clientNow().name||id):"Back to your own data");return true}

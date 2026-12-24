/* ---------- World: places anywhere, way of working, and what a saved plan means ----------
   The page's copy of the part of tools/world.py that it draws: steps 1 and 2 (way and place) only. tools/world.py is the judge, and
   web/test/place_parity.py compares both. Keep the order of the steps the same as there.
   The list is config/places.json (AJDEF.places), read once, when it is first needed. A place is {cc,st,city,area,label,maybe,text};
   maybe is not empty = several are meant (not clear); cc and area empty = a town that is not in the list. home = a code, a label or a place.
     placeOf(text,home)          the places in a text; [] = none is said. home only for a text that a person typed
     inside(a,b) touches(a,b)    places or labels
     typed(text,home)            the same for a box: "usa" and "uk" count in small letters too
     known(p)                    is it a town of the list?
     landIn(text)                the one country or state that is said, else null
     labelOf(p) say(p) the(cc)   "Austin, TX"; inside a sentence: "the United States"; names(labels,n) = "Ireland or Germany"
     home()                      label of the home of the person who is open: the city of the contact line, else of the client's record
     homeLand()                  {cc,name,the,cur} of it, or null
     settle(doc,home) oldFields(places,way,home) oldWith(plan,home)   the plan and its old fields locations and remote_ok
     plan()                      the saved plan of the person who is open, with home
     short(label)                "Dublin" at home, "Berlin (Germany)" abroad: for a list in one line
     planText(plan,all)          "Dublin and Berlin (Germany), remote too": for a line on another screen; all = every place by name
     suggest(text,home,kind)     up to 6 {label,cc,area}; kind "land" = countries only.  suggestLang(text) language(text)
     wayOf(row) areaOf(row) landOf(row)    "remote", "EMEA", {code,name} of an application; "" = not said
     fitsPlace(row,plan)         {ok,why,clear}: way and place only
     searchAt(plan,n)            the places to search in: {text,at,cc,name,li,remote}
     rightsOf(profile,answers,home)        the lines of the right to work; while there is none, the two old standard answers
     oldAnswer(q,cc)             "may" or "sponsor" when a standard answer is one of these two; savedAnswers() = the ones of who is open
     paper(row) relocates(row)   "A4" or "Letter"; may the resume say "Open to relocation"?
   sugBox(input,box,find,pick)   suggestions as buttons under a box: find(text) gives [{label}], pick(label) is called with the one that is tapped */
const World=(()=>{
const LIST=AJDEF.places||{lands:{},areas:{},langs:{},same:{}},LANDS=LIST.lands,AREAS=LIST.areas,LANGS=LIST.langs,SAME=LIST.same;
const WAYS=["onsite","hybrid","remote"],CHOICE=["any","onsite","remote"];
const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k)?o[k]:undefined;
const uniq=l=>[...new Set(l)];

/* ----- words ----- */
const SWAP={"ł":"l","Ł":"L","ø":"o","Ø":"O","đ":"d","Đ":"D","ı":"i","ß":"ss","æ":"ae","Æ":"Ae","œ":"oe","Œ":"Oe","þ":"th","Þ":"Th","ð":"d","Ð":"D"};
const plain=t=>String(t??"").replace(/['`´’‘ʻʼ]/g,"").replace(/[łŁøØđĐıßæÆœŒþÞðÐ]/g,c=>SWAP[c]).normalize("NFKD").replace(/\p{Mn}/gu,"").replace(/\b(?:[A-Za-z]\.){2,}/g,m=>m.replace(/\./g,"")+" ");
const HARD=new Set([";","|","/","\n","•","·","+"]),SEP=new Set([...HARD,",","(",")",":"]);
const isSep=w=>SEP.has(w);
/* [word in small letters, as written, all capitals, starts with a capital]; signs between words are [sign,sign,false,false] */
const wordsMemo=new Map();
function words(text){text=String(text??"");const hit=wordsMemo.get(text);if(hit)return hit;const s=plain(text),out=[];
  for(const m of s.matchAll(/[\p{L}\p{N}]+|[;|/\n•·+&,()[\]:.!?–—-]/gu)){let w=m[0];
    if(w==="-"&&!(/\s/.test(s[m.index-1]||"")&&/\s/.test(s[m.index+1]||"")))continue;
    if(w==="&")w="and";
    if(!/^[\p{L}\p{N}]/u.test(w)){if(w==="."&&out.length&&[...out[out.length-1][0]].length<4)continue;w=w==="["?"(":w==="]"?")":"();|/\n•·+:".includes(w)?w:",";out.push([w,w,false,false]);continue}
    const low=w.toLowerCase();if(low==="the")continue;
    out.push([low==="saint"?"st":low,w,/^\p{L}+$/u.test(w)&&w===w.toUpperCase()&&w!==low,w[0]!==w[0].toLowerCase()])}
  if(wordsMemo.size>4000)wordsMemo.clear();wordsMemo.set(text,out);return out}
const fold=t=>words(t).filter(w=>!isSep(w[0])).map(w=>w[0]).join(" ");

/* ----- the list of names: name -> [[kind,cc,st,town or area]] ----- */
const NAMES=new Map(),COMMA=new Set(),LOUD=new Set(),CODES=new Map(),FAR=new Set();let learnt=false;
function learn(){if(learnt)return;learnt=true;
  const put=(m,k,v)=>{const l=m.get(k);if(!l)m.set(k,[v]);else if(!l.some(x=>x.join("|")===v.join("|")))l.push(v)};
  const add=(name,mean)=>{const t=words(name),key=t.filter(w=>!isSep(w[0])).map(w=>w[0]).join(" ");if(t.some(w=>isSep(w[0])))COMMA.add(key);if(key.length<4&&name===name.toUpperCase())LOUD.add(key);put(NAMES,key,mean)};
  for(const cc in LANDS){const l=LANDS[cc];put(CODES,cc,["L",cc,"",""]);[l.n,...(l.a||[])].forEach(n=>add(n,["L",cc,"",""]));
    for(const st in l.st||{}){put(CODES,st,["S",cc,st,""]);[l.st[st],l.st[st]+" State","State of "+l.st[st]].forEach(n=>add(n,["S",cc,st,""]))}
    for(const t of l.city||[]){const[ns,st]=townOf(t);ns.forEach(n=>add(n,["T",cc,st,ns[0]]))}}
  for(const a in AREAS)[AREAS[a].n,...(AREAS[a].a||[])].forEach(n=>add(n,["A","","",a]));
  /* states whose name is a small town of another country too: behind the name of a town the state is meant */
  NAMES.forEach((v,k)=>{const S=v.filter(m=>m[0]==="S").map(m=>m[1]);if(S.length&&String(own(SAME,k)||"").includes("-")&&!v.some(m=>m[0]==="T"&&S.includes(m[1])))FAR.add(k)})}
const townOf=t=>{const i=t.indexOf("@");return[(i<0?t:t.slice(0,i)).split("|"),i<0?"":t.slice(i+1)]};
const named=k=>{learn();return NAMES.get(k)||[]},coded=k=>{learn();return CODES.get(k)||[]};
const areaMemo={};
const codesIn=a=>areaMemo[a]||(areaMemo[a]=new Set(AREAS[a].in.flatMap(x=>x[0]==="@"?Object.keys(LANDS).filter(cc=>x==="@all"||x==="@"+LANDS[cc].cont):[x])));

/* ----- reading a text ----- */
const WAY_WORDS=new Map(Object.entries({remote:"remote",remotely:"remote",wfh:"remote","work from home":"remote","working from home":"remote","home office":"remote","home based":"remote",homebased:"remote","from home":"remote",telecommute:"remote",
  teleworking:"remote",hybrid:"hybrid","hybrid remote":"hybrid","remote hybrid":"hybrid",onsite:"onsite","on site":"onsite","in office":"onsite","in person":"onsite","office based":"onsite"}));
const FILL=new Set(`office offices fully full only greater metropolitan metro area areas region regions based location locations position positions role
 job jobs hq headquarters headquarter head time timezone timezones zone zones hours part permanent temporary contract country countries city town
 work working from in at of to for within across near around we our us you it is are be must with on by a an any all team teams join home
 anywhere other others another various multiple several different nationwide countrywide flexible flexibility tbd tba tbc na not specified unspecified
 available many open preferred preferably either both or and but no candidates applicants people eligible reside live living located hub site sites
 between plus possible optional choice your this that new global international est pst cst mst edt pdt cdt mdt gmt utc bst cet cest eet`.split(/\s+/));
const STREET=new Set("road rd street avenue ave lane boulevard blvd drive quay square terrace".split(" "));   /* Dublin Road is no place in Dublin */
const OUT=new Set(["excluding","except","excludes","exclude","excl","without","outside"]);
const eq=(a,b)=>a[0]===b[0]&&a[1]===b[1]&&a[2]===b[2];
/* a place from its parts, with its label */
function mk(cc,st,city,area,o){o=o||{};const p={cc:cc||"",st:st||"",city:city||"",area:area||"",label:"",maybe:o.maybe||[],text:o.text||""};if(o.without&&o.without.length)p.without=o.without.slice().sort();p.label=o.label||labelOf(p);return p}
/* one of several meanings: a town goes before the state it is in, then the usual one when nothing else is said, then the home country */
function resolve(c,key,said,home){if(c.length>1)c=c.filter(x=>x[2]||!c.some(d=>d[2]&&d[0]===x[0]&&d[1]===x[1]));
  const usual=own(SAME,key);if(c.length>1&&!said&&usual){const[cc,st]=[usual.split("-")[0],usual.split("-").slice(1).join("-")],hit=c.filter(x=>x[0]===cc&&(!st||x[1]===st)),t=hit.filter(x=>x[2]);c=t.length?t:hit.length?hit:c}
  if(c.length>1&&home){const h=c.filter(x=>x[0]===home);if(h.length)c=h}return c}
/* two sayings about one place; those that do not fit together fall away */
function join(a,b){const out=[];for(const x of a)for(const y of b)if([0,1,2].every(i=>!(x[i]&&y[i])||x[i]===y[i])){const m=[0,1,2].map(i=>x[i]||y[i]);if(!out.some(o=>eq(o,m)))out.push(m)}return out}
const cut=l=>l.map(m=>m.slice(1));
const piecesMemo=new Map();
/* the text in its parts: [{sep,ways,places,out}]. home: a code */
function pieces(text,home){home=home||"";const mk0=home+"\n"+text,was=piecesMemo.get(mk0);if(was)return was;learn();
  const toks=words(text),n=toks.length,letters=toks.filter(t=>!isSep(t[0])),alpha=t=>/^\p{L}+$/u.test(t[1]);
  const loud=letters.length>0&&!letters.some(t=>alpha(t)&&!t[2]),small=!letters.some(t=>t[3]),long=letters.length>8;
  /* [how many words, key] of the longest name that starts here */
  function nameAt(i){const run=[];let comma=false,best=null,j=i;
    while(j<n&&run.length<5){const w=toks[j][0];if(HARD.has(w)||w===":")break;if(isSep(w))comma=true;else{run.push(w);const k=run.join(" ");if(NAMES.has(k)&&(!comma||COMMA.has(k)))best=[j+1-i,k]}j++}
    if(best){const f=toks[i];
      if(LOUD.has(best[1])&&!f[2]&&letters.length<4&&letters.every(t=>t===f||WAY_WORDS.has(t[0])))return best;   /* "remote - us": nothing else stands there */
      if(LOUD.has(best[1])&&(!f[2]||(loud&&letters.length>3&&i&&!(isSep(toks[i-1][0])||WAY_WORDS.has(toks[i-1][0])||toks[i-1][0]==="in"))))return null;
      if(long&&!f[3])return null}
    return best}
  function wayAt(i){for(const size of[3,2,1]){const part=toks.slice(i,i+size),k=part.map(t=>t[0]).join(" ");if(WAY_WORDS.has(k)&&!part.some(t=>isSep(t[0])))return[size,WAY_WORDS.get(k)]}return null}
  const out=[],fresh=sep=>({sep,ways:[],places:[],out:[]});let piece=fresh(""),g=null,lost=[],taking=false,depth=0,before="",county="",beside=false;   /* beside: after "near" and "not", the next name is no place */
  /* what is taken out: "FR", and "US-TX" when only a state of the country before it is meant */
  const without=means=>{const l=piece.places.filter(r=>r.kind==="P").map(r=>r.c);if(g&&!g.area)l.push(g.c);const c=l.reverse().find(x=>x.length),land=c?c[0][0]:"",states=means.filter(m=>m[1]&&m[0]===(land||m[0])).map(m=>m[0]+"-"+m[1]);
    return(land&&states.length)||means.every(m=>m[1])?states:means.filter(m=>!m[1]).map(m=>m[0])};
  const close=()=>{if(g){const c=resolve(g.c,g.key,g.said,home),w=uniq(g.words).join(" ");
      if(g.area)piece.places.push({kind:"A",area:g.area,without:[],text:w});else if(!g.said&&g.own)piece.places.push({kind:"U",name:g.own,text:w});else piece.places.push({kind:"P",c,name:g.name,text:w})}g=null};
  const start=(c,o)=>{close();g={c:c.slice(),key:o.key||"",name:o.name||"",own:o.own||"",area:o.area||"",words:[...lost.flatMap(x=>x[0].toLowerCase().split(/\s+/).filter(Boolean)),...(o.words||[])],said:false,town:c.some(x=>x[2]),cut:false,lost:null};lost=[]};
  const end=sep=>{close();
    if(county&&!piece.places.some(r=>r.kind!=="P"||r.c.some(c=>c[2]))){const t=cut(named(fold(county)).filter(m=>m[0]==="T")),j=join(t,piece.places.flatMap(r=>r.c)),hits=j.length?j:t;
      piece.places=[hits.length?{kind:"P",c:resolve(hits,fold(county),false,home),name:county,text:fold(county)}:{kind:"U",name:county,text:fold(county)}]}
    else if(county){const hits=resolve(cut(named(fold(county)).filter(m=>m[0]==="T")),fold(county),false,home);
      if(hits.length===1)piece.places.forEach(r=>{if(r.kind==="U"){r.kind="P";r.c=[[hits[0][0],hits[0][1],r.name]]}})}
    out.push(piece);piece=fresh(sep);taking=false;depth=0;before="";lost=[];county="";beside=false};
  let i=0;while(i<n){const[w,raw,cap]=toks[i],behind=["town","own","code","remote","hybrid"].includes(before),prev=i?toks[i-1][0]:"";
    if(HARD.has(w)){if(!(taking&&depth))end(w);i++;continue}
    if(isSep(w)){depth+=(w==="(")-(w===")");if(w===")"||(taking&&w===","))taking=taking&&w===",";beside=beside&&w==="(";i++;continue}
    const found=nameAt(i);
    if(found&&prev==="new"&&toks[i-1][3]&&!named(found[1]).some(m=>m[0]==="T")){const as=written(text,["New",raw]);start([["","",as]],{key:"new "+found[1],name:as,own:as,words:["new",w]});before="own";i+=found[0];continue}   /* New England is not England */
    if(found&&i+found[0]<n&&STREET.has(toks[i+found[0]][0])){i+=found[0]+1;continue}   /* "Dublin Road, Belfast" */
    if(found&&beside){i+=found[0];beside=false;continue}
    const state=cap?coded(raw).filter(m=>m[0]==="S"):[];
    if(before==="land"&&g&&!g.area&&isSep(prev)&&state.length&&state.length===coded(raw).length&&!join(g.c,cut(state)).length){   /* "Holland, MI" is a town in Michigan */
      Object.assign(g,{c:state.map(m=>[m[1],m[2],g.name]),own:"",said:true,town:false});g.words.push(w);before="code";i++;continue}
    /* a code of a state or country: only in capitals and directly behind a town, "Remote" or "Hybrid" */
    const code=cap&&CODES.has(raw)&&(behind||taking)&&(!found||!["US","UK","EU"].includes(raw))&&(!loud||isSep(prev))
      &&!((before==="remote"&&["PT","MT","CT","ET"].includes(raw))||(["or","ok","hi","me","in"].includes(w)&&!isSep(prev)))&&!(found&&found[1].split(" ").length>1);
    if(code){const more=cut(coded(raw));
      if(taking)piece.out.push(...without(more));
      else if(g&&join(g.c,more).length){g.c=join(g.c,more);g.said=true;g.words.push(w)}
      else if(g&&g.town&&!g.said){const later=toks.slice(i+1,i+3).filter(t=>t[2]).flatMap(t=>cut(coded(t[1])));
        if(join(more,later).length||!join(g.c,later).length)Object.assign(g,{c:more.map(m=>[m[0],m[1],g.name]),own:"",said:true,town:false});g.words.push(w)}
      else start(more,{key:w,name:raw,words:[w]});
      before="code";i++;continue}
    if((w==="or"||w==="and")&&!found){if(!taking)end(w);i++;continue}
    if((w==="near"||(w==="not"&&!["area","land","remote"].includes(before)))&&i+1<n){if(w==="not"&&toks[i+1][0]==="remote"){piece.ways.push("onsite");i++}else beside=true;i++;continue}
    if(OUT.has(w)||(w==="not"&&["area","land","remote"].includes(before))||(w==="other"&&i+1<n&&toks[i+1][0]==="than")){taking=true;i++;continue}
    if(found){const size=found[0];let key=found[1];const name=toks.slice(i,i+size).filter(t=>!isSep(t[0])).map(t=>t[1]).join(" ");let means=named(key);i+=size;
      if(i+1<n&&toks[i][0]==="("&&toks[i+1][0]==="country"&&means.some(m=>m[0]==="L")){means=means.filter(m=>m[0]==="L");key="";i+=2}
      const areas=means.filter(m=>m[0]==="A").map(m=>m[3]),near=cut(means.filter(m=>m[0]==="S"||m[0]==="L")),towns=cut(means.filter(m=>m[0]==="T")),ws=(key||fold(name)).split(" ").filter(Boolean);
      if(taking){piece.out.push(...without(near),...areas.flatMap(a=>[...codesIn(a)]));continue}
      if(areas.length){if(g&&g.own&&!g.said){lost=[];g=null}start([],{area:areas[0],words:ws});before="area";continue}
      before=towns.length?"town":"land";
      if(g&&!g.area){const mine=g.own&&!g.said,j=near.length?join(g.c,near):[];
        if(mine&&towns.length){lost=[[g.own,0]];g=null}
        else if(j.length){g.c=j;g.said=true;g.words.push(...ws);continue}
        else if(towns.length&&join(g.c,towns).length){Object.assign(g,{c:join(g.c,towns),town:true,name,key});g.words.push(...ws);continue}
        else if(near.length&&g.town&&!g.said&&!g.cut&&!(towns.length&&(!FAR.has(key)||towns.some(t=>g.c.some(c=>c[0]===t[0]&&c[1]===t[1]))))){   /* "Paris, Ontario" is in Canada, "Paris, New York" are two */
          const later=i<n&&toks[i][0]===","?nameAt(i+1):null;
          if(!(later&&join(g.c,cut(named(later[1]).filter(m=>m[0]==="S"||m[0]==="L"))).length)){const full=g.lost&&g.lost.length?[...g.lost.map(x=>x[0]),g.name].join(" "):g.name;Object.assign(g,{c:near.map(m=>[m[0],m[1],full]),own:"",said:true,town:false})}
          g.words.push(...ws);continue}}
      if(towns.length){const keep=lost;start(cut(means),{key,name,words:ws});g.lost=keep.filter(x=>x[1]===i-size)}
      else start(near,{key,name,words:ws});
      continue}
    const way=wayAt(i);if(way){piece.ways.push(way[1]);before=way[1];i+=way[0];if(g)g.cut=true;continue}
    if((w==="county"||w==="co")&&i+1<n&&toks[i+1][3]&&(w!=="co"||raw==="Co")){const j=i+1;county=toks[j][1];if(g)g.words.push("county",toks[j][0]);lost.push([county,j+1]);i=j+1;continue}
    /* words that are in no list */
    let j=i;const run=[];
    while(j<n&&!isSep(toks[j][0])&&!FILL.has(toks[j][0])&&!nameAt(j)&&!wayAt(j)){const t=toks[j];
      if(!/\p{N}/u.test(t[0])&&(t[3]||small)&&!(t[2]&&t[0].length<4&&!loud)&&!(run.length&&t[2]&&CODES.has(t[1]))){run.push(t[1]);j++;continue}break}
    if(!run.length){i++;if(!cap&&!FILL.has(w)&&!/^\p{N}/u.test(w))before="";continue}
    const ws=run.map(x=>x.toLowerCase());
    if(g&&((!g.said&&!g.area&&!g.own)||(g.own&&!g.said))){g.words.push(...ws);if(g.town&&i&&!isSep(toks[i-1][0]))before="own"}
    else{const nxt=j<n?nameAt(j):null;if(nxt&&named(nxt[1]).some(m=>m[0]==="T"))lost.push([run.join(" "),j]);
      else{close();const as=written(text,run);start([["","",as]],{key:ws.join(" "),name:as,own:as,words:ws});before="own"}}
    i=j}
  end("");out.forEach(finish);if(piecesMemo.size>2000)piecesMemo.clear();piecesMemo.set(mk0,out);return out}
/* the words as they stand in the text, with their accents and hyphens */
function written(text,run){const s=String(text).normalize("NFC"),want=run.map(w=>w.toLowerCase()),parts=[...s.matchAll(/[\p{L}\p{N}]+(?:['’ʻ][\p{L}\p{N}]+)*/gu)];
  const low=parts.map(m=>{const p=plain(m[0]);return/^[\x00-\x7f]*$/.test(p)?p.toLowerCase().replace(/[^a-z0-9]/g,""):p.toLowerCase()});
  for(let i=0;i+want.length<=low.length;i++)if(want.every((w,k)=>low[i+k]===w)){const z=parts[i+want.length-1];return s.slice(parts[i].index,z.index+z[0].length)}
  return run.join(" ")}
/* the raw places of one piece as places. An area goes when a place inside it follows ("Anywhere in Spain"), or a town was before it */
function finish(p){const R=p.places,known=R.some(r=>r.kind!=="U"),keep=R.filter((r,k)=>{if(r.kind==="U")return!known;if(r.kind!=="A")return true;
    const codes=codesIn(r.area),clear=x=>x.kind==="P"&&x.c.length===1&&codes.has(x.c[0][0]);
    return!((r.area==="ANY"&&R.slice(k+1).some(x=>x.kind!=="U"))||R.slice(k+1,k+2).some(clear)||R.slice(0,k).some(x=>clear(x)&&x.c[0][2]))});
  const areas=keep.filter(r=>r.kind==="A");if(areas.length&&p.out.length){const a=areas[areas.length-1],codes=codesIn(a.area);a.without=uniq(p.out).filter(x=>codes.has(x))}
  p.places=keep.map(r=>{if(r.kind==="A")return mk("","","",r.area,{without:r.without,text:r.text});if(r.kind==="U")return mk("","",r.name,"",{text:r.text,label:r.name});
    if(r.c.length===1)return mk(...r.c[0],"",{text:r.text});const t=uniq(r.c.map(c=>c[2]));return mk("","",t.length===1?t[0]:"","",{text:r.text,maybe:r.c.map(c=>mk(...c)),label:r.name})})}
const same=p=>[p.cc,p.st,p.city,p.area,(p.without||[]).join(),p.cc||p.area?"":p.label].join("|");
const homeCc=h=>{if(h&&typeof h==="object")return h.cc||"";h=String(h||"").trim();if(!h||own(LANDS,h))return h;const p=read(h).find(x=>x.cc);return p?p.cc:""};
function read(text,cc){const seen=new Map();pieces(String(text??""),cc).forEach(p=>p.places.forEach(q=>{const k=same(q);if(!seen.has(k))seen.set(k,q)}));return cfgClone([...seen.values()])}
const placeOf=(text,home)=>read(text,homeCc(home));
const asPlace=x=>x&&typeof x==="object"?x:read(x)[0]||mk("","","","",{label:String(x||"")});

/* ----- labels ----- */
const landName=cc=>{const n=LANDS[cc].n;return uniq(named(fold(n)).map(m=>m.slice(0,3).join("|"))).length>1?n+" (country)":n};
const areaName=a=>(["European Union","EEA","Nordics","Baltics","Americas","GCC"].includes(AREAS[a].n)?"the ":"")+AREAS[a].n;
const the=cc=>own(LANDS,cc)?(LANDS[cc].the?"the ":"")+landName(cc):own(AREAS,cc)?areaName(cc):String(cc);
const listedAs=(cc,st,city)=>named(fold(city)).some(m=>m[0]==="T"&&m[1]===cc&&m[2]===st&&m[3]===city);
function labelOf(p){const{cc,st,city,area}=p,wo=p.without||[];
  if(area)return AREAS[area].n+(wo.length?` (except ${wo.slice().sort().map(landName).join(", ")})`:"");if(!cc)return city;
  const L=LANDS[cc],short=cc==="US"?"US":L.n;if(!city&&!st)return landName(cc);const state=(L.st||{})[st]||"";
  if(!city)return state+(named(fold(state)).filter(m=>m[1]===cc).length>1?" State":"")+", "+short;
  if(!listedAs(cc,st,city))return st&&["US","CA","AU"].includes(cc)?`${city}, ${st}, ${short}`:st?`${city}, ${state}, ${L.n}`:`${city}, ${landName(cc)}`;
  if(cc==="US"||cc==="CA")return`${city}, ${st}`+(join(cut(named(fold(city))),cut(coded(st))).length===1||fold(city)===fold(state)?"":", "+short);
  return uniq(named(fold(city)).filter(m=>m[0]==="T"&&m[1]===cc).map(m=>m[2])).length>1?`${city}, ${state}, ${L.n}`:`${city}, ${L.n}`}
const sayIt=p=>p.area?areaName(p.area)+p.label.slice(AREAS[p.area].n.length):p.cc&&!p.st&&!p.city?the(p.cc):p.label;
const either=(l,last)=>{l=uniq(l);return l.length>1?l.slice(0,-1).join(", ")+` ${last||"or"} `+l[l.length-1]:l.join("")};
const up=s=>s.slice(0,1).toUpperCase()+s.slice(1);
/* countries inside a sentence: up to n by name, else how many */
const names=(labels,n)=>labels.length>(n||3)?labels.length+" countries":either(labels.map(x=>sayIt(asPlace(x))));

/* what a person types in a box: short names count in small letters too ("usa", "uk", "eu"), which in a job ad could be a word */
const typed=(text,home)=>{const t=String(text??"").trim(),l=placeOf(t,home);return/^[a-z]{2,3}$/.test(t)&&!l.some(p=>p.cc||p.area)&&named(t).length?placeOf(t.toUpperCase(),home):l};
/* the one country (or state) that a text names, else null */
const landIn=text=>{const l=typed(text,"").flatMap(p=>p.maybe.length?p.maybe:[p]).filter(p=>p.cc&&!p.city),c=l.filter(p=>!p.st);return c.length===1?c[0]:l.length===1?l[0]:null};

/* ----- comparing ----- */
const landsOf=p=>{if(!p.area)return new Set(p.cc?[p.cc]:[]);const s=new Set(codesIn(p.area));(p.without||[]).forEach(x=>s.delete(x));return s};
const within=(a,b)=>[...a].every(x=>b.has(x));
function inside(a,b){a=asPlace(a);b=asPlace(b);if(a.maybe.length||b.maybe.length||!(a.cc||a.area)||!(b.cc||b.area))return false;
  if(b.area)return within(landsOf(a),landsOf(b));if(a.area||a.cc!==b.cc)return false;
  if(b.city){if(a.st===b.st&&a.city===b.city)return true;if(a.text.includes("county "+fold(b.city)))return true;const have=new Set(a.text.split(/\s+/));
    return(!(a.st&&b.st)||a.st===b.st)&&!listedAs(b.cc,b.st,b.city)&&!!a.city&&fold(b.city).split(" ").every(w=>have.has(w))}
  return!b.st||a.st===b.st}
const touches=(a,b)=>{a=asPlace(a);b=asPlace(b);return inside(a,b)||inside(b,a)||!!(a.area&&b.area&&[...landsOf(a)].some(x=>landsOf(b).has(x)))};

/* ----- the plan and its old fields ----- */
const once=l=>{const s=new Map();l.forEach(x=>{const k=same(asPlace(x));if(!s.has(k))s.set(k,x)});return[...s.values()]};
function readOld(list,remoteOk,home){const cc=homeCc(home),far=[],here=[];let hybrid=false;
  for(const x of list){const w=fold(x);if(w.startsWith("remote"))far.push(x.replace(/^\s*remote[^\p{L}\p{N}_]*/iu,"").replace(/^[ ()]+|[ ()]+$/g,""));else if(["hybrid","on site","onsite","places abroad"].includes(w))hybrid=hybrid||w==="hybrid";else here.push(x.replace(/^\s*anywhere in\s+/i,""))}
  const only=far.length>0&&!here.length&&!hybrid,out=[];
  for(const x of only?far:here)for(const p of read(x,cc))out.push(!p.cc&&!p.area&&!p.maybe.length&&cc?labelOf({...p,cc}):p.label);
  return[once(out),only?"remote":remoteOk?"any":"onsite",only]}
const oldName=p=>own(LANDS,p.cc)?p.city||(LANDS[p.cc].st||{})[p.st]||LANDS[p.cc].n:"";
function settle(doc,home){if(!cfgIsObj(doc))return doc;if(!("locations"in doc||"remote_ok"in doc))return doc;
  const list=x=>(Array.isArray(x)?x:[]).map(String).filter(y=>y.trim()),key=l=>list(l).map(fold).sort().join("|"),N=list(doc.locations),remote=doc.remote_ok!==false,was=cfgIsObj(doc.old_was)?doc.old_was:null,had=list(doc.places);
  if(!("places"in doc||"way"in doc||"locations"in doc))return doc.remote_ok!==false?doc:{...doc,way:"onsite"};   /* only remote_ok: it says nothing about the places */
  /* only the start values: whoever saves places saves old_was too */
  const fresh=("places"in doc||"way"in doc)&&!(!was&&!had.length&&(doc.way==null||doc.way==="any"));
  if(fresh&&(!was||(key(was.locations)===key(N)&&(was.remote_ok!==false)===remote)))return"places"in doc?doc:{...doc,places:readOld(N,remote,home)[0]};
  let[places,way,only]=readOld(N,remote,home);
  if(fresh){const kept=[],cc=homeCc(home),before=new Set(list(was.locations).map(fold)),there=new Set(N.map(fold));
    for(const x of had){const q=asPlace(x);if(q.cc!==cc||!cc)kept.push(x);else if(there.has(fold(oldName(q))))places.push(x)}
    places=once([...places.filter(x=>!before.has(fold(oldName(asPlace(x))))||had.includes(x)),...kept]);
    if((was.remote_ok!==false)===remote&&!only)way=doc.way||"any"}
  return{...doc,places,way}}
/* what an older page or tool sees: never a place abroad, for which it would give the permission answers of the home country */
function oldFields(places,way,home){const cc=homeCc(home);places=places||[];let l=[];
  for(const x of places.length?places:cc?[landName(cc)]:[]){const p=asPlace(x);if(p.cc&&p.cc===cc)l.push(oldName(p));else if(p.area&&landsOf(p).has(cc))l.push(LANDS[cc].n)}
  l=uniq(l);if(!l.length)return{locations:places.length?["Places abroad"]:[],remote_ok:places.length?false:way!=="onsite"};
  const far=`Remote (${LANDS[cc].n})`;return way==="onsite"?{locations:[...l,"Hybrid"],remote_ok:false}:way==="remote"?{locations:[far],remote_ok:true}:{locations:[...l,far,"Hybrid"],remote_ok:true}}
const oldWith=(plan,home)=>{const o=oldFields(plan.places,plan.way,home);return{...o,old_was:cfgClone(o)}};

/* ----- the person who is open ----- */
function home(){const c=clientNow();for(const x of[pfVal("city"),c&&c.city,c?"":AJDEF.home]){const t=String(x||"").trim();if(t&&!t.includes("<")){const p=read(t)[0];return p&&p.cc?p.label:t}}return""}
const homeLand=()=>{const cc=homeCc(home());return cc?{cc,name:landName(cc),the:the(cc),cur:LANDS[cc].cur||""}:null};
/* the standard answers of the person who is open, as the page keeps them */
const savedAnswers=()=>{const d=flow.find(x=>x.id==="answers"||x.kind==="answers");return d&&Array.isArray(d.items)?d.items:[]};
/* a plan with everything that is left out filled in */
function person(m){m=m||{};const h=m.home!==undefined?m.home||"":home(),cc=homeCc(h),land=cc?[landName(cc)]:[],some=l=>Array.isArray(l)&&l.length?l:land;return{home:h,places:some(m.places),way:CHOICE.includes(m.way)?m.way:"any",remote_from:some(m.remote_from),rights:rightsOf({rights:m.rights!==undefined?m.rights:cfg("profile").rights},m.answers||savedAnswers(),h)}}
const plan=()=>{let S=null;try{S=window.ajSched&&window.ajSched()}catch(e){}return{...(S||{places:[],way:"any",remote_from:[]}),home:home()}};
/* a label without a comma, for a list in one line: "Dublin" at home, "Berlin (Germany)" abroad */
function short(x,at){const p=asPlace(x);return!p.city||!p.cc?x:p.cc===homeCc(at!==undefined?at:home())?p.city:`${p.city} (${LANDS[p.cc].n})`}
function planText(S,all){const h=homeCc(S.home!==undefined?S.home:home()),l=S.places||[];
  return(l.length?all||l.length<3?either(l.map(x=>short(x,h)),"and"):l.length+" places":h?"All of "+the(h):"No place yet")+({onsite:"",remote:", remote only"}[S.way]??", remote too")}

/* ----- languages ----- */
let langMemo=null;const langs=()=>langMemo||(langMemo=new Map(Object.entries(LANGS).flatMap(([n,more])=>[n,...more].map(x=>[fold(x),n]))));
const language=t=>langs().get(fold(String(t||"").split(/[(\[,:]| - /)[0]))||"";

/* ----- suggestions ----- */
let index=null;
function makeIndex(){index=[];learn();const add=(names,label,o)=>names.forEach((n,i)=>index.push({k:fold(n),label,alias:i>0,...o}));
  for(const cc in LANDS){const l=LANDS[cc];add([l.n,...(l.a||[])],landName(cc),{cc,g:1,n:l.li?0:1});
    for(const st in l.st||{})add([l.st[st]],labelOf({cc,st,city:"",area:""}),{cc,g:4,n:0});
    (l.city||[]).forEach((t,n)=>{const[ns,st]=townOf(t),label=labelOf({cc,st,city:ns[0],area:""}),s=own(SAME,fold(ns[0]))||"";add(ns,label,{cc,g:3,n:s===cc||s===cc+"-"+st?-1:n})})}
  for(const a in AREAS)add([AREAS[a].n,...(AREAS[a].a||[])],AREAS[a].n,{cc:"",area:a,g:2,n:0})}
/* the exact name first, then the home country, countries, areas, towns, states */
function suggest(text,at,kind){const q=fold(text);if(q.replace(/\s/g,"").length<2)return[];if(!index)makeIndex();const cc=homeCc(at),out=new Map();
  const rank=x=>[x.k===q?0:1,x.k.startsWith(q)?0:1,cc&&x.cc===cc?0:x.g,x.alias?1:0,x.n,x.label];
  const cmp=(a,b)=>{for(let i=0;i<a.r.length;i++)if(a.r[i]!==b.r[i])return a.r[i]<b.r[i]?-1:1;return 0};
  const put=(label,c,a)=>{if(label&&!out.has(label))out.set(label,{label,cc:c||"",area:a||""})};
  /* "Berlin, Germany" typed to the end: what it reads as */
  if(q.includes(" ")||/[,;]/.test(String(text)))read(text,"").forEach(p=>(p.maybe.length?p.maybe:[p]).forEach(m=>{if((m.cc||m.area)&&(kind!=="land"||(m.cc&&!m.st&&!m.city)))put(m.label,m.cc,m.area)}));
  index.filter(x=>(kind!=="land"||x.g===1)&&(x.k.startsWith(q)||x.k.includes(" "+q))).map(x=>({x,r:rank(x)})).sort(cmp).forEach(({x})=>put(x.label,x.cc,x.area));
  return[...out.values()].slice(0,6)}
const suggestLang=t=>{const q=fold(t);if(q.length<2)return[];return uniq([...langs()].filter(([k])=>k.startsWith(q)||k.includes(" "+q)).sort((a,b)=>(a[0]!==q)-(b[0]!==q)||a[0].localeCompare(b[0])).map(x=>x[1])).slice(0,6).map(label=>({label}))};

/* ----- one job: way, area and place, from its title and the short text of its place ----- */
const NO_OFFER=/\bremote[- ](?:teams?|first|monitoring|sensing|support|management|patient|access|desktop|control|site|sites|infrastructure|diagnos\w*|learning|deposit|areas?|locations?|communit\w*)\b/gi;
const JOINS=new Set(["/","|","\n","·","•"]),ordered=s=>WAYS.filter(w=>s.has(w));
const jobOf=r=>({title:String(r&&(r.title||r.role)||""),location:String(r&&r.location||"")});
function titleWays(title){const t=title.replace(NO_OFFER," "),s=new Set();
  if(/\bremote(?:ly)?\b|\bwork from home\b|\bwfh\b|\bhome[- ]office\b|\bhome[- ]based\b/i.test(t))s.add("remote");
  if(/\bhybrid\b(?! (?:cloud|infrastructure|events?|vehicles?|cars?|it)\b)/i.test(t))s.add("hybrid");
  if(/\bon-?site\b|\bin the office\b|\boffice[- ]based\b/i.test(t))s.add("onsite");
  if(s.has("hybrid")&&!/\bremote\s*(?:or|\/)\s*hybrid|hybrid\s*(?:or|\/)\s*remote/i.test(t))s.delete("remote");return s}
/* [way or "", places, taken out] for each piece of the location that says something */
function locationWays(location){const R=[];
  for(const p of pieces(location.replace(NO_OFFER," "),"")){const s=new Set(p.ways);if(s.has("hybrid")||s.has("onsite"))s.delete("remote");if(!s.size&&!p.places.length)continue;
    const way=s.size===1?[...s][0]:s.size?"hybrid":"",last=R[R.length-1],P=p.places;
    if(last&&JOINS.has(p.sep)&&last[0]&&!last[1].length&&P.length&&!way){last[1].push(...P);last[2].push(...p.out)}
    else if(last&&last[0]==="remote"&&last[1].length&&P.length&&!way&&![...last[1],...P].some(q=>q.city)){last[1].push(...P);last[2].push(...p.out)}
    else if(last&&(way==="hybrid"||way==="onsite")&&!P.length&&last[1].length)R.push([way,last[1].slice(),p.out.slice()]);
    else if(last&&JOINS.has(p.sep)&&way&&!P.length&&last[1].length&&!last[0])last[0]=way;
    else R.push([way,P.slice(),p.out.slice()])}
  return R}
function ways(row){const j=jobOf(row),R=locationWays(j.location),title=titleWays(j.title),s=new Set(R.map(r=>r[0]).filter(Boolean));
  if(s.size&&R.some(r=>!r[0]&&r[1].length))s.add("onsite");title.forEach(w=>s.add(w));if(title.has("hybrid")&&!R.some(r=>r[0]==="remote"))s.delete("onsite");
  return s.size?{ways:ordered(s),said:true}:{ways:["onsite"],said:false}}
const whole=p=>p.maybe.length?{...p,maybe:p.maybe.map(whole)}:p.city&&p.cc?mk(p.cc,"","","",{text:p.text}):p;
/* the lands that a title names for remote work: "US only", "UK-based remote role", "US remote" and "Remote (US)" */
let landRx=null;
function landRxs(){if(landRx)return landRx;const all=[];for(const cc in LANDS)all.push(LANDS[cc].n,...(LANDS[cc].a||[]));for(const k in AREAS)if(k!=="ANY")all.push(AREAS[k].n,...(AREAS[k].a||[]));["US","CA"].forEach(cc=>all.push(...Object.values(LANDS[cc].st)));
  const LN="(?:"+all.sort((a,b)=>b.length-a.length).map(x=>x.replace(/[.*+?^${}()|[\]\\/]/g,"\\$&")).join("|")+")",LNS=`(?:the )?${LN}(?:\\s*(?:,|/|&|\\bor\\b|\\band\\b)\\s*(?:the )?${LN})*`;
  /* small and capital letters both, for one part of a pattern: escapes and groups stay as they are */
  const ci=t=>t.replace(/\\.|\(\?.|[a-z]/g,x=>x.length>1?x:`[${x}${x.toUpperCase()}]`),ONE=ci("(?:candidates?|applicants?|residents?|talent|individuals|contractors?|roles?|positions?|job)");
  return landRx=[new RegExp(`(?:^|[^\\p{L}\\p{N}_-])(${LNS})(?:[\\s-]+${ci("only")}\\b(?=\\s*(?:$|[^\\p{L}\\p{N}_\\s]|(?:${ONE}|${ci("remote|based|please|for|at")})\\b))|[\\s-]+${ci("based")}\\s+(?:[\\p{L}\\p{N}_]+\\s+)?(?:${ONE}|${ci("remote(?! team)|only")})\\b|[\\s-]+${ci("remote")}(?=\\s*(?:$|[)\\]])|\\s+(?:${ONE}|${ci("only")})\\b))`,"gu"),
    new RegExp(`\\b${ci("remote")}\\s*(?:[(\\[,:/]|[\\-–—])\\s*(?:${ci("within |in |from ")})?(${LNS})\\s*(?:${ci("only")})?\\s*(?=$|[)\\].,;:|])`,"gu")]}
const dots=t=>t.replace(/\b((?:[A-Za-z]\.){2,})/g,(m,a,at,s)=>a.replace(/\./g,"")+(/^[\p{L}\p{N}]/u.test(s.slice(at+m.length))?" ":""));
const titleLands=t=>!/only|based|remote/i.test(t)?[]:landRxs().flatMap(rx=>[...dots(t).matchAll(rx)].flatMap(m=>read(m[1]).filter(p=>p.cc||p.area).map(whole)));
const distinct=l=>[...new Map(l.map(p=>[same(p),p])).values()];
function area(row){const j=jobOf(row),R=locationWays(j.location),far=R.filter(r=>r[0]==="remote"),said=far.length?far:R.filter(r=>!r[0]),there=titleLands(j.title);let here=said.flatMap(r=>r[1]).map(whole);
  const taken=said.flatMap(r=>r[2]),states=taken.filter(x=>x.includes("-")).map(x=>mk(...x.split("-"))),both=[];
  if(there.length&&here.length){   /* the narrower one counts */
    for(const a of there)for(const b of here.filter(p=>!p.maybe.length)){if(inside(a,b))both.push(a);else if(inside(b,a))both.push(b);else if(a.area&&b.area&&touches(a,b))both.push(landsOf(b).size<landsOf(a).size?b:a)}
    here=both.length?both:there}
  here=distinct(here.length?here:there);
  const out=uniq(said.flatMap(r=>r[1].some(p=>p.area)?[]:r[2].filter(x=>!x.includes("-")))).map(cc=>mk(cc)).filter(p=>!here.some(q=>(q.without||[]).includes(p.cc)));return{in:here,not:[...out,...distinct(states)],said:here.length+out.length>0}}

/* steps 1 and 2 of fits() in tools/world.py: [{state 0 out, 1 kept, 2 fits, why, way, cc}], the best first */
function where(row,m){const j=jobOf(row),said=ways(j),R=locationWays(j.location),want=new Set({any:WAYS,onsite:["onsite","hybrid"],remote:["remote"]}[m.way]),all=R.flatMap(r=>r[1]);let W=said.ways,unsure=false;
  if(!W.some(w=>want.has(w))){if(m.way==="onsite")return[{state:0,why:"Fully remote, not on-site or hybrid",way:"remote",cc:""}];
    if(!said.said){unsure=true;W=["remote"]}else{const at=either(all.map(sayIt).slice(0,3));return[{state:0,why:`Not remote: ${W[0]==="hybrid"?"hybrid":"on-site"}${at?" in "+at:""}`,way:W[0],cc:""}]}}
  const chosen=m.places.map(asPlace),out=[];
  for(const way of W.filter(w=>want.has(w))){
    if(way==="remote"){let r=remoteFits(j,m,chosen);if(unsure)r=r.state?{...r,state:1,why:"not known yet if it is remote"}:{...r,why:"It does not say that it is remote"};out.push({...r,way:unsure?"":way});continue}
    let mine=R.flatMap(r=>r[0]===way||!r[0]||(r[0]==="remote"&&R.length===1)?r[1]:[]);if(!mine.length)mine=all;
    if(!mine.length)out.push({state:1,why:"place not stated",way,cc:""});
    mine.forEach(p=>out.push({...placeFits(p,chosen),way:said.said?way:""}))}
  return out.map((x,i)=>[x,i]).sort((a,b)=>b[0].state-a[0].state||a[1]-b[1]).map(x=>x[0])}
function placeFits(p,chosen){const r={state:2,why:"",cc:p.cc};if(!chosen.length)return{...r,state:1,why:"home not noted"};
  if(p.maybe.length||!(p.cc||p.area))return p.maybe.length&&!p.maybe.some(x=>chosen.some(c=>touches(x,c)))?{...r,state:0,why:p.label+" is not a chosen place"}:{state:1,cc:"",why:"place not clear: "+p.label};
  if(!p.area&&chosen.some(c=>inside(p,c)))return r;if(chosen.some(c=>touches(p,c)))return{...r,state:1,why:`says only ${sayIt(p)}, not the ${p.area?"country":"town"}`};   /* of an area nobody can say if the person may work there */
  return{...r,state:0,why:up(sayIt(p))+" is not a chosen place"}}
const holds=(a,cc,h)=>a.st?a.cc===cc&&inside(h,a):inside(mk(cc),a);
function remoteFits(j,m,chosen){const a=area(j),from=m.remote_from.map(x=>asPlace(x).cc).filter(Boolean),r={state:2,why:"",cc:from[0]||""};if(!from.length)return{...r,state:1,why:"home not noted"};
  const h=m.home?asPlace(m.home):mk(from[0]),shut=new Set(a.not.filter(p=>!p.st||inside(h,p)).map(p=>p.cc)),left=from.filter(cc=>!shut.has(cc)),best=l=>l.find(cc=>(mayWork(cc,m)||{}).may)||l[0];   /* a country where the person may work goes first */
  if(!left.length){const st=a.not.filter(p=>p.st&&inside(h,p)).map(p=>p.label);return{...r,state:0,cc:best(from),why:"Remote, but not for people in "+either(st.length?st:from.map(the))}}r.cc=best(left);
  const clear=a.in.filter(p=>p.cc||p.area),dim=a.in.filter(p=>!(p.cc||p.area)),held=left.filter(cc=>clear.some(p=>holds(p,cc,h)));
  if(clear.length&&!held.length){const gone=left.filter(cc=>clear.some(p=>(p.without||[]).includes(cc)));if(gone.length)return{...r,state:0,why:"Remote, but not for people in "+either(gone.map(the))};
    if(!dim.some(p=>p.maybe.some(x=>left.some(cc=>holds(x,cc,h)))))return{...r,state:0,why:"Remote, but only for people in "+either(clear.map(sayIt).slice(0,4))}}
  if(held.length){r.cc=best(held);return chosen.length&&!clear.some(p=>chosen.some(c=>touches(p,c)))?{...r,state:0,why:up(sayIt(clear[0]))+" is not a chosen place"}:r}
  if(dim.length){const p=dim[0];return p.maybe.length&&!p.maybe.some(x=>left.some(cc=>holds(x,cc,h)))?{...r,state:0,why:"Remote, but only for people in "+p.label}:{state:1,cc:"",why:"place not clear: "+p.label}}
  return r}
const fitsPlace=(row,S)=>{const r=where(row,person(S||plan()))[0];return{ok:r.state>0,why:r.why,clear:r.state===2}};
/* way, remote_in and marks are written by the tools, which have read the posting: they go before what the short text says */
const wayOf=row=>{if(WAYS.includes(row&&row.way))return row.way;const w=ways(row);return!w.said?"":w.ways.length===1?w.ways[0]:where(row,person(plan()))[0].way};
const areaOf=row=>{if(row&&row.remote_in)return String(row.remote_in);if(wayOf(row)!=="remote")return"";const a=area(row);return a.in.length?a.in.map(p=>p.label).join(", "):a.not.length?`Anywhere (except ${a.not.map(p=>p.label).join(", ")})`:""};
const landOf=row=>{const p=read(row&&row.location)[0],code=p?p.cc||p.area:"";return{code,name:!code?"":p.cc?landName(code):AREAS[code].n}};

/* ----- searching ----- */
function searchAt(S,n){const m=person(S),R=new Map();
  for(const x of m.places){const p=asPlace(x);for(const q of p.area?AREAS[p.area].top.filter(cc=>landsOf(p).has(cc)).map(cc=>mk(cc)):p.cc?[p]:[]){const L=LANDS[q.cc],state=(L.st||{})[q.st]||"";
    if(!R.has(same(q)))R.set(same(q),{text:[q.city,["US","CA","AU"].includes(q.cc)||!q.city?state:"",L.n].filter(Boolean).join(", "),at:q.city?q.city+(["US","CA"].includes(q.cc)&&q.st?", "+q.st:""):state||L.n,town:q.city,state,cc:q.cc,name:L.n,li:L.li||"",remote:m.way==="remote"})}}
  return[...R.values()].slice(0,n||6)}

/* ----- right to work: the lines, and the two old standard answers as one line for the home country ----- */
const yes=v=>{const m=/^[^\p{L}\p{N}_]*(yes|no|true|false)(?![\p{L}\p{N}_])/iu.exec(String(v??""));return m?["yes","true"].includes(m[1].toLowerCase()):null};
/* "false" as a text is neither yes nor no */
const realLine=x=>{x={...x};["may","sponsor","citizen"].forEach(k=>{if(k in x&&typeof x[k]!=="boolean")x[k]=null});return x};
/* the line that counts for a country: its own, then EU or EEA, then "*" */
function mayWork(cc,m){const l=m.rights||[];for(const c of[cc,...["EU","EEA"].filter(u=>codesIn(u).has(cc)),"*"]){const x=l.find(y=>y.cc===c);if(x)return typeof x.may==="boolean"?x:null}return null}
/* is this standard answer one of the two old ones? "may", "sponsor" or "" */
function oldAnswer(q,cc){const m=/^\s*authori[sz]ed to work in (.+)/i.exec(String(q));return m?cc&&read(m[1]).some(p=>inside(mk(cc),p))?"may":"":/^\s*requires sponsorship/i.test(String(q))?"sponsor":""}
function rightsOf(profile,answers,at){const L=((profile||{}).rights||[]).filter(x=>cfgIsObj(x)&&x.cc).map(realLine),cc=homeCc(at!==undefined?at:home());if(L.length||!cc)return L;let may=null,sponsor=null;
  for(const[q,a]of Array.isArray(answers)?answers.map(x=>[x&&x.q,x&&x.a]):Object.entries(answers||{})){const k=oldAnswer(q,cc);if(k==="may"&&may===null)may=yes(a);else if(k==="sponsor"&&sponsor===null)sponsor=yes(a)}
  return may===null?[]:[{cc,may,sponsor,citizen:false,note:""}]}

/* ----- the resume ----- */
function jobAt(row,m){const R=where(row,m),r=R.find(x=>x.state),a=row&&row.remote_in&&row.way==="remote"?{in:read(row.remote_in)}:area(row),far=r&&r.way?r.way==="remote":ways(row).ways.join()==="remote"||(row&&row.way==="remote");
  if(far){const c=a.in.map(p=>p.cc);return[true,!c.length?[homeCc(m.home)]:c.every(Boolean)?c:[]]}
  return[false,r&&r.cc?[r.cc]:locationWays(jobOf(row).location).flatMap(x=>x[1]).map(p=>p.cc).slice(0,1)]}
const paper=(row,S)=>{const page=S&&S.page!==undefined?S.page:cfg("resume").page;if(page==="A4"||page==="Letter")return page;const l=jobAt(row,person(S||plan()))[1];return l.length&&l.every(cc=>cc==="US"||cc==="CA")?"Letter":"A4"};
const relocates=(row,S)=>{const m=person(S||plan());if((S&&S.relocate!==undefined?S.relocate:cfg("profile").relocate)!==true||!m.home)return false;const[far,l]=jobAt(row,m);return!far&&!!l[0]&&l[0]!==homeCc(m.home)};
const curs=()=>uniq(Object.values(LANDS).map(l=>l.cur).filter(Boolean)).sort();
return{placeOf,typed,known:p=>!!p.city&&listedAs(p.cc,p.st,p.city),landIn,inside,touches,labelOf,say:sayIt,the,names,fold,same,settle,oldFields,oldWith,home,homeLand,homeCc,plan,short,planText,suggest,suggestLang,language,ways,area,wayOf,areaOf,landOf,fitsPlace,searchAt,rightsOf,oldAnswer,savedAnswers,paper,relocates,curs,LANDS,AREAS,LANGS}})();

/* suggestions under a box. Enter in the box is left to the form; arrow down goes to the first one */
function sugBox(input,box,find,pick){let at=null;
  const draw=()=>{const l=input.value.trim().length>1?find(input.value):[],k=l.map(x=>x.label).join("|");if(k===at)return;at=k;box.innerHTML=l.map(x=>`<button type="button" class="sug-b" data-act="sug" data-arg="${esc(x.label)}">${esc(x.label)}</button>`).join("")};
  /* after a tap there is nothing more to suggest until he types again */
  box._pick=l=>{pick(l);box.innerHTML="";at=""};input.addEventListener("input",draw);
  /* the focus stays in the box while he taps: leaving it would show a message, and the button would move away under the finger */
  box.addEventListener("mousedown",e=>e.preventDefault());
  const step=(e,d)=>{const b=[...box.querySelectorAll("button")],i=b.indexOf(document.activeElement)+d;if(!b.length)return;e.preventDefault();(i<0?input:b[Math.min(i,b.length-1)]).focus()};
  input.addEventListener("keydown",e=>{if(e.key==="ArrowDown")step(e,1)});box.addEventListener("keydown",e=>{if(e.key==="ArrowDown")step(e,1);else if(e.key==="ArrowUp")step(e,-1)});return draw}
onAct("sug",b=>b.closest(".sug")._pick(b.dataset.arg));

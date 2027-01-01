"""Self-contained responsive remote UI; no external assets or persistent secrets."""
HTML = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>ExpertRF Remote</title>
<style>
:root{color-scheme:dark;font:15px system-ui,sans-serif;background:#0d131f;color:#e8f1fa}
*{box-sizing:border-box}[hidden]{display:none!important}body{margin:auto;max-width:1150px;padding:22px}
header{display:flex;align-items:center;justify-content:space-between;gap:10px;border-bottom:1px solid #2c3f52;padding-bottom:14px}
h1{font-size:26px;margin:0;color:#5edaf4}h2{margin:0;font-size:20px}small,.muted{color:#9eb5c9}
#connection{font-weight:700;color:#ffbf64}
form{display:flex;gap:8px;flex-wrap:wrap;margin:18px 0}
input,button{font:inherit;padding:11px 14px;border-radius:8px;border:1px solid #3a5366;background:#172a3b;color:#e8f1fa}
input{min-width:170px;flex:1}button{cursor:pointer;font-weight:600}button:hover:not(:disabled){background:#29485d}button:disabled{opacity:.4;cursor:default}
#login{background:#58d6ef;color:#091621;border:none}#message{min-height:24px;color:#ffc568}
#cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,340px),1fr));gap:16px}
.card{background:#152334;border:1px solid #2e475a;border-top:4px solid #50d8f1;border-radius:13px;padding:16px}
.card:nth-child(2){border-top-color:#6ce1b2}
.top{display:flex;justify-content:space-between;align-items:center;gap:8px}.model{font-size:14px;color:#a9bfd2}
.mode{font-weight:700;color:#6ce1b2}.tx{color:#ffb14f}.fault{color:#ff8a89}
.power{font-size:38px;font-weight:800;font-variant-numeric:tabular-nums;margin:14px 0}
.track{height:11px;border-radius:6px;background:#253a4c;overflow:hidden}
.fill{height:100%;width:100%;background:linear-gradient(90deg,#52dcb3,#ffe17c 60%,#ff7d75);clip-path:inset(0 100% 0 0)}
.scale{color:#a9bfd2;font-size:12px;text-align:right;margin-top:5px;font-variant-numeric:tabular-nums}
.scale.over,.metric .over{color:#ffb14f}
.metric strong.gauge{padding-bottom:6px;background:linear-gradient(to right,#50d8f1 var(--pct),#344b60 var(--pct)) left bottom/100% 3px no-repeat}
.metrics{display:grid;grid-template-columns:repeat(3,1fr);gap:7px;margin:16px 0}
.metric{background:#1b3042;border-radius:7px;padding:9px;min-width:0}
.metric span{font-size:11px;display:block;color:#a7bdcf}.metric strong{display:block;margin-top:4px;overflow-wrap:anywhere;font-size:15px}
.lcd{margin-top:12px;padding:10px;background:#07141c;color:#a7eaf3;border:1px solid #315668;border-radius:8px;font:clamp(8px,2vw,13px) monospace;line-height:1.45;white-space:pre;overflow:auto}.lcd mark{background:#54e2f2;color:#071720}.key-note{color:#ffc568;font-size:12px;min-height:18px;margin:8px 0}.keys{display:grid;grid-template-columns:repeat(3,1fr);gap:6px}.keys button{padding:9px 4px;font-size:13px}
#pair{margin-top:16px;background:#172638;border:1px solid #2e475a;border-radius:10px;padding:15px}
#pairNote{margin:8px 0}.warning{color:#ffc568}
footer{color:#a8bacb;font-size:12px;margin-top:18px;line-height:1.6}
.card,.metric,.lcd{min-width:0}
#connection{text-align:right;font-size:13px}
#connection[data-state="online"]{color:#72e7be}
#message{margin-bottom:12px;line-height:1.5;min-height:3em}
/* Keep the control panel in the layout while waiting for verified telemetry. */
#cards[data-waiting="true"] :is(.mode,.power,.fill,.scale,.metrics strong,.lcd,.key-note,.muted),#pair[data-waiting="true"] #pairNote{visibility:hidden}
#auth{align-items:center}
#access{margin-right:auto;font-size:14px;color:#afc8de}
#cards.single .keys{grid-template-columns:repeat(4,minmax(0,1fr))}
#cards.single .metrics{grid-template-columns:repeat(5,minmax(0,1fr))}
#cards.single .keys button{min-height:44px}
#cards.single .lcd{font-size:clamp(9px,1.8vw,16px);line-height:1.35}
#cards.single .lcd,.power,.metric strong{font-variant-numeric:tabular-nums}
#cards.single .keys button:enabled{border-color:#4e8399}
@media(max-width:700px){
 body{padding:12px}header{gap:6px}h1{font-size:20px}
 #connection{max-width:42%;font-size:11px}
 .card{padding:12px}.power{font-size:30px;margin:9px 0}
 #cards.single .metrics{grid-template-columns:repeat(3,minmax(0,1fr));gap:5px;margin:10px 0}
 .metric{padding:7px}.metric strong{font-size:14px}
 .keys button{font-size:12px;padding:7px 2px;overflow-wrap:anywhere}
 input{font-size:16px}#access{max-width:55%}
 #cards.single .lcd{font-size:clamp(8px,3.1vw,14px);padding:6px}
}
</style></head><body>
<header><div><small>M9XDT</small><h1>ExpertRF Remote</h1></div><div id="connection" role="status">Locked</div></header>
<form id="auth"><span id="access" hidden></span><input id="username" autocomplete="username" placeholder="Local username" aria-label="Local username" hidden><input id="token" type="password" autocomplete="off" placeholder="Access token from ExpertRF" aria-label="Access token" required><button id="login" type="submit" disabled>Connect</button><button id="logout" type="button" hidden>Disconnect</button></form>
<div id="message" role="status">Enter the temporary access token displayed in ExpertRF.</div>
<div id="cards" hidden></div>
<section id="pair" hidden><h2>Station</h2><div id="pairNote">No connection</div><button id="both" disabled>Standby both</button></section>
<footer>Use an encrypted VPN for off-site access. HTTP and SmartSDR TCP are unencrypted. The station operator authorises browser keys, LCD navigation and power separately. RF keying, tuning and firmware changes are unavailable here.</footer>
<script>
const q=id=>document.getElementById(id);
const fields=[["Band","band"],["TX antenna","antenna"],["Input","input"],["Level","level"],["ATU SWR","atu_swr"],["Antenna SWR","antenna_swr"],["ATU","atu"],["Bank","bank"],["PA volts","voltage"],["PA amps","current"],["Heatsink","heatsink"],["Warn / alarm","warning_alarm"],["Lower sink","lower_heatsink"],["Combiner","internal_combiner"],["RX antenna","rx_antenna"]];
const actions=[["Standby","standby"],["Operate","operate"],["Level","power"],["Input","input"],["Antenna","antenna"],["Display","display"],["Light on","light_on"],["Light off","light_off"]];
const menuActions=[["CAT","cat"],["◀ Prev","left"],["SET","set"],["Next ▶","right"]];
const lifecycleActions=[["Connect USB","connect"],["Power on","power_on"],["Power off","power_off"]];
const cards={};
for(const role of ["A","B"]){
 const c=document.createElement("article");c.className="card";
 c.innerHTML='<div class="top"><h2>AMP '+role+'</h2><span class="mode">OFFLINE</span></div><div class="model">No amplifier</div><div class="power">— W</div><div class="track"><div class="fill"></div></div><div class="scale"></div><div class="metrics"></div><div class="keys"></div>';
 const metrics={},buttons={};
 for(const [label,key] of fields){const d=document.createElement("div");d.className="metric";const t=document.createElement("span");t.textContent=label;const v=document.createElement("strong");v.textContent="—";d.append(t,v);c.querySelector(".metrics").append(d);metrics[key]=v;}
 for(const [label,key] of actions){const b=document.createElement("button");b.textContent=label;b.disabled=true;b.onclick=()=>send(role,key);c.querySelector(".keys").append(b);buttons[key]=b;}
 const keyNote=document.createElement("p");keyNote.className="key-note";c.append(keyNote);
 const menu=document.createElement("section");menu.hidden=true;
 const lcd=document.createElement("div");lcd.className="lcd";menu.append(lcd);
 const menuKeys=document.createElement("div");menuKeys.className="keys";menu.append(menuKeys);
 const menuButtons={};
 for(const [label,key] of menuActions){const b=document.createElement("button");b.textContent=label;b.disabled=true;b.onclick=()=>send(role,key);menuKeys.append(b);menuButtons[key]=b;}
 c.append(menu);
 const recovery=document.createElement("section");recovery.hidden=true;
 const recoveryNote=document.createElement("p");recoveryNote.className="muted";recovery.append(recoveryNote);
 const recoveryKeys=document.createElement("div");recoveryKeys.className="keys";recovery.append(recoveryKeys);
 const recoveryButtons={};
 for(const [label,key] of lifecycleActions){const b=document.createElement("button");b.textContent=label;b.disabled=true;b.onclick=()=>send(role,key,true);recoveryKeys.append(b);recoveryButtons[key]=b;}
 c.append(recovery);cards[role]={c,metrics,buttons,keyNote,menu,lcd,menuButtons,recovery,recoveryNote,recoveryButtons};q("cards").append(c);
}
let token="",state=null,epoch=0,busy=false,awaitingRefresh=false,accountMode=null,digestMode=false;
const enc=new TextEncoder();
const b64=a=>btoa(String.fromCharCode(...new Uint8Array(a)));
const unb64=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0));
async function postAuth(path,obj){
 const r=await fetch("/api/v1/auth/"+path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(obj),cache:"no-store",signal:AbortSignal.timeout(8000)});
 if(!r.ok)throw Error("Login failed or expired");
 return r.json();
}
// SHA-256 for ASCII Digest inputs on plain private-LAN HTTP, where
// Web Crypto's subtle.digest is unavailable. Uses the FIPS 180-4 round
// constants and padding; never transmits the passphrase or stored HA1.
function sha256Ascii(text){
 if(!/^[\x00-\x7f]*$/.test(text))throw Error("Use printable ASCII login details");
 const k=[
  0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
  0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
  0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
  0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
  0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
  0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
  0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
  0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2];
 const h=new Uint32Array([0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19]);
 const bytes=enc.encode(text), data=new Uint8Array(Math.ceil((bytes.length+9)/64)*64);
 data.set(bytes);data[bytes.length]=0x80;
 const view=new DataView(data.buffer);view.setUint32(data.length-4,bytes.length*8);
 const w=new Uint32Array(64), rotr=(x,n)=>(x>>>n)|(x<<(32-n));
 for(let off=0;off<data.length;off+=64){
  for(let j=0;j<16;j++)w[j]=view.getUint32(off+j*4);
  for(let j=16;j<64;j++){
   const a=w[j-15], b=w[j-2];
   w[j]=(w[j-16]+(rotr(a,7)^rotr(a,18)^(a>>>3))+w[j-7]+(rotr(b,17)^rotr(b,19)^(b>>>10)))>>>0;
  }
  let [a,b,c,d,e,f,g,z]=h;
  for(let j=0;j<64;j++){
   const t1=(z+(rotr(e,6)^rotr(e,11)^rotr(e,25))+((e&f)^(~e&g))+k[j]+w[j])>>>0;
   const t2=((rotr(a,2)^rotr(a,13)^rotr(a,22))+((a&b)^(a&c)^(b&c)))>>>0;
   z=g;g=f;f=e;e=(d+t1)>>>0;d=c;c=b;b=a;a=(t1+t2)>>>0;
  }
  [a,b,c,d,e,f,g,z].forEach((v,j)=>{h[j]=(h[j]+v)>>>0;});
 }
 return Array.from(h,v=>v.toString(16).padStart(8,"0")).join("");
}
async function digestProof(username,password){
 if(!/^[A-Za-z0-9_.@-]{1,64}$/.test(username)||!(/^[ -~]{4,128}$/).test(password))throw Error("Check username and password");
 if(!globalThis.crypto||!crypto.getRandomValues)throw Error("This browser cannot create a secure login nonce");
 const {realm,nonce}=await postAuth("start",{});
 if(realm!=="AmpSuite Remote"||typeof nonce!=="string"||!(/^[A-Za-z0-9_-]{43}$/).test(nonce))throw Error("Invalid server challenge");
 const cnonce=Array.from(crypto.getRandomValues(new Uint8Array(24)),v=>v.toString(16).padStart(2,"0")).join("");
 const ha1=sha256Ascii(username+":"+realm+":"+password);
 const ha2=sha256Ascii("POST:/api/v1/auth/finish");
 const response=sha256Ascii(ha1+":"+nonce+":00000001:"+cnonce+":auth:"+ha2);
 const answer=await postAuth("finish",{username,nonce,cnonce,response});
 if(typeof answer.token!=="string"||!(/^[A-Za-z0-9_-]{43}$/).test(answer.token))throw Error("Invalid login session");
 return answer.token;
}
async function hmac256(key,data){
 const k=await crypto.subtle.importKey("raw",key,{name:"HMAC",hash:"SHA-256"},false,["sign"]);
 return new Uint8Array(await crypto.subtle.sign("HMAC",k,data));
}
async function passwordProof(username,password){
 if(!window.isSecureContext||!crypto.subtle||location.protocol!=="https:")throw Error("Use the trusted HTTPS address for password login");
 if(!/^[A-Za-z0-9_.@-]{1,64}$/.test(username)||!(/^[ -~]{12,128}$/).test(password))throw Error("Check username and passphrase");
 const nonce=b64(crypto.getRandomValues(new Uint8Array(24))).replace(/\+/g,"-").replace(/\//g,"_").replace(/=+$/,"");
 const reply=await postAuth("start",{username,nonce});
 const m=/^r=([A-Za-z0-9_-]{54,128}),s=([A-Za-z0-9+/=]+),i=600000$/.exec(reply.server_first);
 if(!m||!m[1].startsWith(nonce)||m[1]===nonce)throw Error("Invalid server challenge");
 const salt=unb64(m[2]);if(salt.length!==24)throw Error("Invalid server salt");
 const key=await crypto.subtle.importKey("raw",enc.encode(password),"PBKDF2",false,["deriveBits"]);
 const salted=await crypto.subtle.deriveBits({name:"PBKDF2",hash:"SHA-256",salt,iterations:600000},key,256);
 const client=await hmac256(salted,enc.encode("Client Key"));
 const server=await hmac256(salted,enc.encode("Server Key"));
 const stored=await crypto.subtle.digest("SHA-256",client);
 const message=enc.encode("n="+username+",r="+nonce+","+reply.server_first+",c=biws,r="+m[1]);
 const signature=await hmac256(stored,message);
 const proof=b64(client.map((v,i)=>v^signature[i]));
 const expected=b64(await hmac256(server,message));
 const answer=await postAuth("finish",{nonce:m[1],proof});
 if(answer.server_signature!==expected||typeof answer.token!=="string")throw Error("Server proof failed");
 return answer.token;
}
function showAccess(){
 const active=!!token;
 q("username").hidden=active||!accountMode;
 q("username").required=!q("username").hidden;
 q("token").hidden=active;
 q("token").required=!q("token").hidden;
 q("login").hidden=active;
 q("logout").hidden=!active;
 q("access").hidden=!active;
 q("access").textContent=active?(accountMode?"Signed in":"Temporary access"):"";
}
async function authMode(){
 try{
  const r=await fetch("/api/v1/auth/mode",{cache:"no-store",signal:AbortSignal.timeout(4000)});
  if(!r.ok)throw Error();
  const mode=await r.json();accountMode=!!mode.password;digestMode=!!mode.digest;
  showAccess();
  q("login").textContent=accountMode?"Sign in":"Connect";
  q("token").placeholder=accountMode?"Password":"Access token from ExpertRF";
  q("token").setAttribute("aria-label",accountMode?"Password":"Access token");
  q("token").autocomplete=accountMode?"current-password":"off";
  q("message").textContent=digestMode?"Sign in using your ExpertRF username and password. Trusted LAN or encrypted VPN only.":accountMode?"Sign in using your locally configured username and passphrase.":"Enter the temporary access token displayed in ExpertRF.";
  q("login").disabled=false;
 }catch(_){q("message").textContent="Unable to determine login mode. Reload the page.";}
}
function setStatusWaiting(label){
 // The previous snapshot is not a new command authorisation; keep the
 // same layout, suppress potentially stale readings and leave keys disabled.
 q("cards").dataset.waiting="true";q("pair").dataset.waiting="true";
 q("connection").dataset.state="offline";
 q("connection").textContent=label;
}
function render(s){
 state=s;
 q("cards").dataset.waiting="false";q("pair").dataset.waiting="false";
 q("cards").hidden=!s;
 q("cards").classList.toggle("single",!!s?.single);
 q("pair").hidden=!s||!!s.single;
 cards.B.c.hidden=!s||!!s.single;
 cards.A.c.querySelector("h2").textContent=s?.single?"Live amplifier":"AMP A";
 const fresh=!!s&&(!s.single||!!s.amplifiers?.A);
 q("connection").dataset.state=fresh?"online":"offline";
 q("connection").textContent=!s?(token?"Waiting for status":"Signed out"):s.simulation?"SIMULATION":!fresh?"AMP OFFLINE":s.control_enabled?"ONLINE • control enabled":"ONLINE • monitor only";
 for(const role of ["A","B"]){
  const {c,metrics,buttons}=cards[role],a=s?.amplifiers?.[role];
  c.querySelector(".model").textContent=a?a.model:"No fresh status";
  const m=c.querySelector(".mode");m.textContent=a?a.rx_tx+" / "+a.mode:"OFFLINE";m.className="mode"+(a?.warning_alarm!=="N / N"&&a?" fault":a?.rx_tx==="TX"?" tx":"");
  const tx=a?.rx_tx==="TX", limit=a?.rf_scale_w;
  const watts=tx&&/^[0-9]+$/.test(a.watts)?Number(a.watts):null;
  c.querySelector(".power").textContent=watts!==null?watts+" W":a&&!tx?"RX":"— W";
  const ratio=limit&&watts!==null?Math.min(1,watts/limit):0;
  c.querySelector(".fill").style.clipPath="inset(0 "+(100-100*ratio)+"% 0 0)";
  const scale=c.querySelector(".scale"), over=!!limit&&watts>limit;
  scale.textContent=limit?(over?"Outside scale · ":"")+(a.rf_drive?"Drive · ":"")+"0–"+limit+" W":"";
  scale.classList.toggle("over",over);
  for(const [,key] of fields){
   let value=key==="level"?a?.level_label:a?.[key];
   if(key==="atu_swr"||key==="antenna_swr"){
    if(!tx||!(Number(value)>=1))value=null;
   }else if((key==="current"||key==="voltage")&&!tx&&Number(value)===0)value=null;
   const metric=metrics[key], bounds=a?.meter_ranges?.[key];
   if(bounds&&(value===""||!Number.isFinite(Number(value))))value=null;
   const valid=!!bounds&&value!=null;
   const temp=["heatsink","lower_heatsink","internal_combiner"].includes(key);
   const label=temp&&a?.temperature_unit?a.temperature_unit:"";
   metric.textContent=valid?value+label:value??"—";
   metric.classList.toggle("gauge",valid);
   metric.classList.toggle("over",valid&&(Number(value)<bounds[0]||Number(value)>bounds[1]));
   metric.title=valid?bounds[0]+"–"+bounds[1]+label:"";
   if(valid){
    const fraction=(Number(value)-bounds[0])/(bounds[1]-bounds[0]);
    metric.style.setProperty("--pct",Math.max(0,Math.min(100,100*fraction))+"%");
   }
  }
  for(const [,key] of actions)buttons[key].disabled=busy||!s?.allowed?.[role]?.includes(key);
  const rec=s?.lifecycle?.[role],card=cards[role],screen=s?.lcd?.[role];
  card.keyNote.textContent=s?.control_note||"";
  card.menu.hidden=!(s?.lcd_supported&&role==="A");
  const lcdSignature=JSON.stringify(screen||null);
  if(lcdSignature!==card.lcdSignature){
   card.lcdSignature=lcdSignature;
   card.lcd.replaceChildren();
   if(screen){
   for(let row=0;row<screen.lines.length;row++){
    const line=screen.lines[row],high=screen.highlights.filter(x=>x[0]===row);
    for(let col=0;col<line.length;col++){
     if(high.some(x=>col>=x[1]&&col<x[2])){const mark=document.createElement("mark");mark.textContent=line[col];card.lcd.append(mark);}
     else card.lcd.append(document.createTextNode(line[col]));
    }
    if(row<screen.lines.length-1)card.lcd.append(document.createTextNode("\n"));
   }
   }else card.lcd.textContent="Waiting for validated amplifier LCD…";
  }
  for(const [,key] of menuActions)card.menuButtons[key].disabled=busy||!s?.allowed?.[role]?.includes(key);
  card.recovery.hidden=!rec;
  card.recoveryNote.textContent=rec?rec.model+" • "+(rec.usb_present?"USB present":"USB absent")+" • "+rec.note:"";
  for(const [,key] of lifecycleActions)card.recoveryButtons[key].disabled=busy||!rec?.actions?.includes(key);
 }
 const p=s?.pair;
 q("pairNote").textContent=p?(p.note+(p.reported_sum_w===null?"":" • Reported sum "+p.reported_sum_w+" W • Difference "+p.difference_w+" W")):"No fresh station status";
 q("both").disabled=busy||!s?.allowed?.AB?.includes("standby");
}
async function poll(e){
 if(e!==epoch||!token)return;
 try{
  const r=await fetch("/api/v1/status",{headers:{Authorization:"Bearer "+token},cache:"no-store",signal:AbortSignal.timeout(1800)});
  if(e!==epoch)return;
  if(r.status===401){endSession("Sign-in rejected or expired. Sign in again.");return;}
  if(!r.ok)throw Error("Station unavailable");
  const j=await r.json();if(e!==epoch)return;
  if(awaitingRefresh){awaitingRefresh=false;busy=false;}
  render(j);
  if(!busy&&(q("message").textContent.startsWith("Connection:")||q("message").textContent==="Connecting…"))q("message").textContent="";
 }catch(err){
  if(e!==epoch)return;
  // A status read can briefly fail during or just after a command. Do not
  // collapse the panel or reveal stale telemetry to re-enable a key.
  if(busy&&state){setStatusWaiting("STATUS UNAVAILABLE");}
  else{render(null);q("message").textContent="Connection: "+err.message;}
 }
 if(e===epoch&&token)setTimeout(()=>poll(e),220);
}
async function send(role,action,lifecycle=false){
 if(busy||!(lifecycle?state?.lifecycle?.[role]?.actions:state?.allowed?.[role])?.includes(action))return;
 if(lifecycle&&action==="power_on"&&!confirm("Confirm this enrolled amplifier has front-panel power OFF, rear mains ON, and RF drive/PTT disabled. Send ONE USB wake pulse?"))return;
 if(lifecycle&&action==="power_off"&&!confirm("Confirm no RF drive/PTT and nobody is working on the amplifier. Switch it off from clear Standby RX?"))return;
 const rev=state.revision,e=epoch;
 if(action==="operate"&&!confirm("Confirm the station is in receive, antenna routing is correct and nobody is working on the equipment. Switch "+role+" to Operate?"))return;
 busy=true;render(state);q("message").textContent="Checking amplifier…";
 try{
 const r=await fetch(lifecycle?"/api/v1/lifecycle":"/api/v1/control",{method:"POST",headers:{Authorization:"Bearer "+token,"Content-Type":"application/json"},body:JSON.stringify({target:role,action,revision:rev}),signal:AbortSignal.timeout(4500)});
 if(e===epoch&&r.status===401){endSession("Session ended. Check the amplifier before retrying.");return;}
 const j=await r.json();if(e===epoch)q("message").textContent=j.result||j.error||"Unconfirmed";
 }catch(_){if(e===epoch)q("message").textContent="Outcome unconfirmed. Check equipment before retrying.";}
 finally{
  if(e===epoch){
   // Discard any pre-command polls, keeping the cards mounted and all keys
   // disabled until a new, successful status read confirms current state.
   awaitingRefresh=true;setStatusWaiting("Refreshing status…");poll(++epoch);
  }
 }
}
q("both").onclick=()=>send("AB","standby");
async function revoke(t){
 if(!accountMode||!t)return true;
 try{
  const r=await fetch("/api/v1/auth/logout",{method:"POST",headers:{Authorization:"Bearer "+t},cache:"no-store",keepalive:true,signal:AbortSignal.timeout(3000)});
  return r.ok;
 }catch(_){return false;}
}
function endSession(message){
 const prior=token;
 epoch++;token="";busy=false;awaitingRefresh=false;
 q("token").value="";q("username").value="";
 render(null);showAccess();
 q("message").textContent=message;
 return prior;
}
q("auth").onsubmit=async e=>{
 e.preventDefault();if(accountMode===null||token||q("login").disabled)return;
 const current=++epoch;render(null);q("login").disabled=true;
 let secret=q("token").value;q("token").value="";q("message").textContent="Connecting…";
 try{
  const next=accountMode?await (digestMode?digestProof:passwordProof)(q("username").value,secret):secret.trim();
  if(current!==epoch){await revoke(next);return;}
  if(!next)throw Error("Enter the station access token.");
  token=next;showAccess();poll(current);
 }catch(err){if(current===epoch)q("message").textContent=err.message;}
 finally{secret="";q("login").disabled=false;}
};
q("logout").onclick=async()=>{
 const prior=endSession("Disconnecting…"),current=epoch;
 const ok=await revoke(prior);
 if(current===epoch)q("message").textContent=!ok?"Disconnected here. Server sign-out is unconfirmed.":"Disconnected.";
};
// A reload must release the previous slot. The station also enforces expiry.
window.addEventListener("pagehide",()=>{
 if(token||accountMode!==null)void revoke(endSession("Disconnected. Sign in again."));
});
render(null);authMode();
</script></body></html>"""

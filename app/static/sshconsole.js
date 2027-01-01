/* Console tab: the FortiSwitch GUI's "SecureCRT Console" in the browser. Real terminal (xterm.js, vendored),
   one SSH shell per tab held by console.py; keystrokes are POSTed, output is long-polled. The GUI's palettes,
   highlight rules and Quick Actions bar are copied from Project Stage/fortiswitch_gui.py.
   The console DOM lives outside the page view, so open sessions survive switching NetDash tabs. */
(function(){
const PALETTES={
  "Catppuccin Mocha":{bg:"#1e1e2e",fg:"#cdd6f4",host:"#cba6f7",iface:"#89dceb",ok:"#a6e3a1",bad:"#f38ba8",kw:"#f9e2af",addr:"#fab387",vlan:"#f5c2e7",port:"#b4befe",mac:"#94e2d5",speed:"#89b4fa",power:"#f2cdcd"},
  "Dracula":{bg:"#282a36",fg:"#f8f8f2",host:"#bd93f9",iface:"#8be9fd",ok:"#50fa7b",bad:"#ff5555",kw:"#f1fa8c",addr:"#ffb86c",vlan:"#ff79c6",port:"#a4b9ef",mac:"#d4a373",speed:"#6fb3ff",power:"#f4a6a6"},
  "Nord":{bg:"#2e3440",fg:"#d8dee9",host:"#b48ead",iface:"#88c0d0",ok:"#a3be8c",bad:"#bf616a",kw:"#ebcb8b",addr:"#d08770",vlan:"#e8a2c8",port:"#81a1c1",mac:"#8fbcbb",speed:"#7b9fd4",power:"#f0c4a8"},
  "Monokai":{bg:"#272822",fg:"#f8f8f2",host:"#ae81ff",iface:"#66d9ef",ok:"#a6e22e",bad:"#f92672",kw:"#e6db74",addr:"#fd971f",vlan:"#ff6ac1",port:"#9ecbff",mac:"#a1efe4",speed:"#78a8ff",power:"#f5a3a3"},
  "Gruvbox Dark":{bg:"#282828",fg:"#ebdbb2",host:"#d3869b",iface:"#83a598",ok:"#b8bb26",bad:"#fb4934",kw:"#fabd2f",addr:"#fe8019",vlan:"#8ec07c",port:"#a89aff",mac:"#b0c4de",speed:"#7daea3",power:"#f2a6a6"},
  "Solarized Dark":{bg:"#002b36",fg:"#93a1a1",host:"#6c71c4",iface:"#2aa198",ok:"#859900",bad:"#dc322f",kw:"#b58900",addr:"#cb4b16",vlan:"#d33682",port:"#268bd2",mac:"#e3c9a8",speed:"#7fd4ff",power:"#f0a0a0"},
  "SecureCRT Classic":{bg:"#000000",fg:"#c0c0c0",host:"#00ffff",iface:"#ffff00",ok:"#00ff00",bad:"#ff4040",kw:"#ffffff",addr:"#ff80ff",vlan:"#ff8000",port:"#80c0ff",mac:"#40e0d0",speed:"#8080ff",power:"#ffc080"},
  "Solarized Light":{bg:"#fdf6e3",fg:"#586e75",host:"#6c71c4",iface:"#268bd2",ok:"#859900",bad:"#dc322f",kw:"#b58900",addr:"#cb4b16",vlan:"#d33682",port:"#2aa198",mac:"#8a6d3b",speed:"#5b6fd6",power:"#b0506e"},
  "Plain (No Colors)":{bg:"#1e1e2e",fg:"#cdd6f4"}
};
const LEGEND=[["host","Device"],["iface","Interface"],["port","Port #"],["vlan","VLAN ID"],["ok","Up/OK"],["bad","Down/Error"],["kw","Keyword"],["addr","IP"],["mac","MAC"],["speed","Speed"],["power","dBm"]];
const RULES=[
  ["addr",String.raw`\b(?:\d{1,3}\.){3}\d{1,3}(?:/\d{1,2})?\b`],
  ["mac",String.raw`\b(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}\b|\b(?:[0-9a-f]{4}\.){2}[0-9a-f]{4}\b`],
  ["speed",String.raw`\b\d+(?:\.\d+)?\s?[kmgt]?(?:bps|b/s|bit/s)(?!\w)|\b\d{2,6}(?:half|full|auto|fiber|[cslek]r\d?)\b|\b\d+[mg]?base-?[a-z0-9]+\b`],
  ["power",String.raw`(?<![\w.-])-?\d+(?:\.\d+)?\s?(?:dBm|mW)\b|(?<![\w.-])-?\d+\.\d+\s?C\b|(?<![\w.-])\d+(?:\.\d+)?\s?(?:volts?|V)\b`],
  ["bad",String.raw`\b(?:down|disabled?|errors?|fail(?:ed|ure)?|blocking|discarding|time[d ]?out|unreachable|denied|invalid|unknown|not\s+found|inactive|offline|half-duplex|alarm|critical)\b`],
  ["ok",String.raw`\b(?:up|enabled?|full-duplex|full|forwarding|established|active|online|success(?:ful)?|connected|ok|alive)\b`],
  ["iface",String.raw`\b(?:port\d+(?:[./:]\d+)*|internal\d*|mgmt\d*|vlan\d+|wan\d+|lan\d*|dmz\d*|agg\d+|lag\d+|loopback\d*|ssl\.root|sfp\d+|ether\d+|(?:gi|te|fa|eth|gigabitethernet|tengigabitethernet|fastethernet)\d+(?:/\d+)+)\b|\b__[\w-]+`],
  ["kw",String.raw`\b[\w-]*(?:vlan|stp|lldp|ospf|bgp|lacp|trunk|dhcp|poe|snmp|power)[\w-]*\b|\b(?:arp|mac|gateway|route|neighbor|area|interface|config|edit|set|unset|next|end|get|show|execute|diagnose|system|switch|router|physical-port|priority|cost|speed|duplex|mtu|ntp|dns)\b`]
];
const VLIST=String.raw`\d{1,4}(?:\s*-\s*\d{1,4})?(?:\s*,\s*\d{1,4}(?:\s*-\s*\d{1,4})?)*`;
const VALUE_RULES=[
  ["vlan",new RegExp(String.raw`\b(?:[\w-]*vlans?(?:-?ids?)?|vid)\b\s*[:=]?\s*(?<v>`+VLIST+String.raw`)\b`,"gid")],
  ["vlan",/\bvlan(?<v>\d{1,4})\b/gid],
  ["port",/\bport(?<v>\d+(?:[./:]\d+)*)\b/gid],
  ["port",/\b(?:gi|te|fa|eth|gigabitethernet|tengigabitethernet|fastethernet)(?<v>\d+(?:\/\d+)+)\b/gid],
  ["port",/\bports?\b\s*[:=]?\s*(?<v>\d{1,3}(?:\s*[-,]\s*\d{1,3})*)\b/gid]
];
const QUICK=[
  ["execute ping 8.8.8.8","Ping 8.8.8.8","#f38ba8"],["get switch physical-port","Ports Status","#a6e3a1"],
  ["get system interface","IP Interfaces","#89b4fa"],["get router info ospf neighbor","OSPF Neighbors","#f9e2af"],
  ["get router info ospf route","OSPF Routes","#cba6f7"],["get router info routing-table all","Routing Table","#fab387"],
  ["get router info arp","ARP Table","#89dceb"],["get switch lldp neighbors-detail","LLDP Detail","#94e2d5"],
  ["get switch modules status","SFP Status","#b4befe"],["@sfp-power","SFP Power","#74c7ec"],["get system status","System Status","#eba0f2"]
];
const H={'X-NetDash-Console':'1','Content-Type':'application/json'};
const capi=(u,body,method='POST')=>api(u,{method,headers:H,body:body===undefined?undefined:JSON.stringify(body)});
const esc2=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let pal=localStorageGet('nd-con-pal')||'Catppuccin Mocha';if(!PALETTES[pal])pal='Catppuccin Mocha';
function localStorageGet(k){try{return localStorage.getItem(k)}catch(e){return null}}
function localStorageSet(k,v){try{localStorage.setItem(k,v)}catch(e){}}

/* ---------- highlighting: whole lines only, never inside escape sequences ---------- */
const hex2sgr=h=>{const n=parseInt(h.slice(1),16);return `\x1b[38;2;${n>>16&255};${n>>8&255};${n&255}m`};
function makeHL(hostname){
  const host=String.raw`^[\w.\-]+~?(?:\s+\([^)]*\))?\s*[#$](?=\s|$)`+(hostname?'|'+hostname.replace(/[.*+?^${}()|[\]\\]/g,'\\$&'):'');
  const all=[["host",host],...RULES];
  return new RegExp(all.map(([n,p])=>`(?<${n}>${p})`).join('|'),'gi');
}
function paintLine(line,re,P){
  if(!P.host||!line||line.includes('\x1b')||line.length>2000)return line;
  const cls=new Array(line.length).fill(null);
  re.lastIndex=0;let m;
  while((m=re.exec(line))){if(!m[0]){re.lastIndex++;continue}
    const k=Object.keys(m.groups).find(g=>m.groups[g]!==undefined);for(let i=m.index;i<m.index+m[0].length;i++)cls[i]=k}
  for(const [k,vr] of VALUE_RULES){vr.lastIndex=0;let v;
    while((v=vr.exec(line))){if(!v[0]){vr.lastIndex++;continue}const [a,b]=v.indices.groups.v;for(let i=a;i<b;i++)cls[i]=k}}
  let out='',cur=null;
  for(let i=0;i<line.length;i++){const c=cls[i];if(c!==cur){out+=c&&P[c]?hex2sgr(P[c]):'\x1b[39m';cur=c}out+=line[i]}
  return cur?out+'\x1b[39m':out;
}
function paint(s,text){
  if(!text)return text;
  const P=PALETTES[pal];if(!P.host)return text;
  const parts=text.split('\n');const tail=parts.pop();          // the unfinished last line is written as it is
  return parts.map(l=>{const cr=l.endsWith('\r');const body=cr?l.slice(0,-1):l;return paintLine(body,s.re,P)+(cr?'\r':'')}).join('\n')+(parts.length?'\n':'')+tail;
}

/* ---------- persistent UI ---------- */
const root=document.createElement('div');root.id='conRoot';root.hidden=true;
const css=`#conRoot .cbar{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:0 0 10px}
#conRoot input,#conRoot select{padding:7px 9px;border:1px solid var(--line);border-radius:6px;background:var(--panel2);color:var(--text);font:inherit}
#conDev{width:300px;max-width:70vw}
#conRoot .conPick{position:relative;display:inline-block}
#conSug{position:absolute;z-index:60;left:0;top:calc(100% + 4px);min-width:100%;width:max-content;max-width:min(560px,92vw);max-height:min(360px,50vh);overflow:auto;
  background:var(--panel);border:1px solid var(--line);border-radius:8px;box-shadow:0 8px 24px rgba(0,0,0,.28);padding:4px;-webkit-overflow-scrolling:touch}
#conSug .s{display:flex;gap:10px;align-items:baseline;padding:10px 12px;border-radius:6px;cursor:pointer;white-space:nowrap;font-size:13px;color:var(--text)}
#conSug .s b{font-weight:600}#conSug .s span{color:var(--muted);font-size:12px}#conSug .s.on,#conSug .s:hover{background:var(--accent-soft)}
#conSug .none{padding:10px 12px;color:var(--muted);font-size:13px}#conRoot .leg{display:flex;flex-wrap:wrap;gap:4px;font:12px var(--mono,monospace)}
#conRoot .leg span{padding:2px 7px;border-radius:4px}#conRoot .acct{display:flex;gap:6px;align-items:center;font-size:12px;color:var(--muted)}
#conRoot .acct input{width:140px}#conTabs{display:flex;gap:2px;align-items:flex-end;border-bottom:1px solid var(--line);margin-top:4px;overflow-x:auto}
#conTabs .t{display:flex;align-items:center;gap:8px;padding:6px 10px;border:1px solid var(--line);border-bottom:none;border-radius:8px 8px 0 0;background:var(--panel2);cursor:pointer;font-size:13px;white-space:nowrap;color:var(--muted)}
#conTabs .t.on{background:var(--panel);color:var(--text);font-weight:600}#conTabs .t i{width:8px;height:8px;border-radius:50%;background:var(--ok)}#conTabs .t.dead i{background:var(--bad)}
#conTabs .t b{font-weight:400;opacity:.6;padding:0 2px}#conTabs .t b:hover{opacity:1;color:var(--bad)}#conTabs .plus{padding:6px 12px}
#conTerms{position:relative;height:calc(100vh - 330px);min-height:320px;border:1px solid var(--line);border-top:none;border-radius:0 0 8px 8px;overflow:hidden}
#conTerms .term{position:absolute;inset:0;padding:6px}#conTerms .empty{padding:40px;text-align:center;color:var(--muted)}
#conQuick{display:grid;grid-template-columns:repeat(auto-fit,minmax(110px,1fr));gap:6px;margin-top:10px}
#conQuick button{border:0;border-radius:6px;padding:8px 6px;font-weight:600;font-size:12px;color:#1e1e2e;cursor:pointer}#conQuick button:hover{filter:brightness(1.1)}
#conRoot .qh{font-size:12px;color:var(--muted);margin-top:12px}#conMsg{font-size:13px;min-height:1em}`;
const st=document.createElement('style');st.textContent=css;document.head.appendChild(st);
root.innerHTML=`<div class="bar"><h1 style="margin:0">Console</h1><span class="muted" style="margin-left:8px">SSH to any NetDash device. Every typed line is written to logs\\console_audit.log.</span></div>
<div class="cbar"><label class="acct">Select switch <span class="conPick"><input id="conDev" placeholder="type a name, IP or site..." autocomplete="off" autocapitalize="off" spellcheck="false" enterkeyhint="go"><div id="conSug" role="listbox" hidden></div></span></label>
 <button class="primary" id="conGo">Connect</button><button id="conClose">Disconnect (close tab)</button>
 <label class="acct">Colors <select id="conPal"></select></label><div class="leg" id="conLeg"></div></div>
<div class="cbar"><label class="acct"><input type="checkbox" id="conOwn"> Other account (this session only):</label>
 <span class="acct" id="conAcct" hidden><input id="conUser" placeholder="username" autocomplete="off"><input id="conPass" type="password" placeholder="password" autocomplete="new-password"></span>
 <span id="conMsg" class="muted"></span></div>
<div id="conTabs"></div><div id="conTerms"><div class="empty" id="conEmpty">Pick a device above and press Connect (or double-click a name in the list). Select text to copy, right-click to paste.</div></div>
<div class="qh">Quick actions (sent to the active tab)</div><div id="conQuick"></div>`;
document.body.appendChild(root);
const $c=s=>root.querySelector(s);
const sessions=[];let active=null,devs=[];

function drawLegend(){const P=PALETTES[pal];
  $c('#conLeg').innerHTML=LEGEND.map(([k,n])=>`<span style="background:${P.bg};color:${P[k]||P.fg}">${n}</span>`).join('')}
$c('#conPal').innerHTML=Object.keys(PALETTES).map(k=>`<option${k===pal?' selected':''}>${esc2(k)}</option>`).join('');
$c('#conPal').onchange=e=>{pal=e.target.value;localStorageSet('nd-con-pal',pal);drawLegend();
  const P=PALETTES[pal];sessions.forEach(s=>{s.term.options.theme={background:P.bg,foreground:P.fg,cursor:P.fg,selectionBackground:'#5a6b8c88'};s.el.style.background=P.bg})};
drawLegend();
$c('#conQuick').innerHTML=QUICK.map(([c,l,b],i)=>`<button data-q="${i}" style="background:${b}">${esc2(l)}</button>`).join('');
$c('#conOwn').onchange=e=>{$c('#conAcct').hidden=!e.target.checked};

function msg(t,bad){$c('#conMsg').textContent=t||'';$c('#conMsg').className=bad?'bad':'muted'}
function pick(){const v=$c('#conDev').value.trim();if(!v)return null;
  const m=v.match(/\(([\d.]+)\)\s*$/);const ip=m?m[1]:v;
  const d=devs.find(x=>x.ip===ip)||devs.find(x=>x.host.toLowerCase()===v.toLowerCase());
  return d?{ip:d.ip,host:d.host}:(/^\d{1,3}(\.\d{1,3}){3}$/.test(ip)?{ip,host:ip}:null)}

function activate(s){active=s;sessions.forEach(x=>{x.el.hidden=x!==s;x.tab.classList.toggle('on',x===s)});
  $c('#conEmpty').hidden=!!sessions.length;if(s){setTimeout(()=>{fit(s);s.term.focus()},0)}}
function fit(s){try{s.fit.fit();if(s.id&&!s.dead&&(s.cols!==s.term.cols||s.rows!==s.term.rows)){s.cols=s.term.cols;s.rows=s.term.rows;
  capi(`/api/console/${s.id}/resize`,{cols:s.cols,rows:s.rows}).catch(()=>{})}}catch(e){}}

let pendingOpen=null;   // set by window.ndConsoleOpen (the MikroTik tab's Terminal button)
async function connect(){
  const po=pendingOpen;pendingOpen=null;
  const d=po?{ip:po.ip,host:po.host||po.ip}:pick();if(!d){msg('Pick a device from the list or type an IP address',true);return}
  const own=!po&&$c('#conOwn').checked,user=own?$c('#conUser').value.trim():'',password=own?$c('#conPass').value:'';
  if(own&&(!user||!password)){msg('Enter the username and password for the other account',true);return}
  const P=PALETTES[pal];
  const el=document.createElement('div');el.className='term';el.style.background=P.bg;$c('#conTerms').appendChild(el);
  const term=new Terminal({fontFamily:'Cascadia Mono, Consolas, monospace',fontSize:13,scrollback:20000,cursorBlink:true,allowProposedApi:true,
    theme:{background:P.bg,foreground:P.fg,cursor:P.fg,selectionBackground:'#5a6b8c88'}});
  const fitA=new FitAddon.FitAddon();term.loadAddon(fitA);term.open(el);
  const tab=document.createElement('div');tab.className='t';tab.innerHTML=`<i></i><span>${esc2(d.host)}</span><b title="Close">&#10005;</b>`;
  $c('#conTabs').insertBefore(tab,$c('#conTabs .plus'));
  const s={id:null,ip:d.ip,host:d.host,term,fit:fitA,el,tab,since:0,dead:false,re:makeHL(d.host),q:'',sending:false};
  sessions.push(s);activate(s);fitA.fit();
  tab.onclick=e=>{if(e.target.tagName==='B')closeS(s);else activate(s)};
  term.writeln(`\x1b[2mConnecting to ${d.host} (${d.ip})...\x1b[0m`);msg('');
  try{const r=await capi('/api/console/open',{ip:d.ip,user,password,cols:term.cols,rows:term.rows,...(po?po.extra:{})});
    s.id=r.id;s.cols=term.cols;s.rows=term.rows;msg(`Connected to ${r.host} as ${r.user}`);if(own)$c('#conPass').value='';
  }catch(e){term.writeln(`\x1b[31m${e.message}\x1b[0m`);s.dead=true;tab.classList.add('dead');msg(e.message,true);return}
  term.onData(data=>send(s,data));
  term.onSelectionChange(()=>{const t=term.getSelection();if(t)navigator.clipboard?.writeText(t).catch(()=>{})});
  el.addEventListener('contextmenu',async e=>{e.preventDefault();try{const t=await navigator.clipboard.readText();if(t)send(s,t.replace(/\r?\n/g,'\r'))}catch(err){msg('Paste: allow clipboard access for this page, or use Ctrl+V',true)}});
  term.attachCustomKeyEventHandler(ev=>{   // Ctrl+C copies when text is selected (otherwise it is sent as break); Ctrl+V pastes
    if(ev.type==='keydown'&&ev.ctrlKey&&ev.key.toLowerCase()==='c'&&term.hasSelection())return false;
    return true});
  poll(s);
  if(po&&po.extra&&po.extra.then){const first=String(po.extra.then);setTimeout(()=>send(s,first+'\r'),1500)}
}
async function send(s,data){if(s.dead||!s.id)return;s.q+=data;if(s.sending)return;
  s.sending=true;try{while(s.q){const d=s.q;s.q='';await capi(`/api/console/${s.id}/send`,{data:d})}}
  catch(e){s.term.writeln(`\r\n\x1b[31m${e.message}\x1b[0m`);if(/closed|no such/.test(e.message))markDead(s)}finally{s.sending=false}}
function markDead(s){s.dead=true;s.tab.classList.add('dead')}
async function poll(s){
  while(!s.dead&&sessions.includes(s)){
    try{const r=await capi(`/api/console/${s.id}/read?since=${s.since}&wait=15`,undefined,'GET');
      if(r.data)s.term.write(paint(s,r.data));s.since=r.next;if(r.closed){markDead(s);break}}
    catch(e){if(/no such|closed/.test(e.message)){s.term.writeln(`\r\n\x1b[2m[${e.message}]\x1b[0m`);markDead(s);break}
      await new Promise(r=>setTimeout(r,2000))}
  }
}
function closeS(s){if(!s)return;s.dead=true;if(s.id)capi(`/api/console/${s.id}`,undefined,'DELETE').catch(()=>{});
  s.term.dispose();s.el.remove();s.tab.remove();sessions.splice(sessions.indexOf(s),1);activate(sessions[sessions.length-1]||null)}

const plus=document.createElement('div');plus.className='t plus';plus.textContent='+';plus.title='New tab for the selected device';
$c('#conTabs').appendChild(plus);plus.onclick=connect;
$c('#conGo').onclick=connect;$c('#conClose').onclick=()=>closeS(active);
/* device search: NetDash's own suggestion list (the browser's <datalist> barely works in Android's in-app browser) */
let sugRows=[],sugOn=-1;
const sugText=d=>[d.host,d.ip,d.site&&d.site!==d.ip?d.site:'',d.role].filter(Boolean).join(' ').toLowerCase();
function drawSug(){const box=$c('#conSug'),q=$c('#conDev').value.trim().toLowerCase();
  if(document.activeElement!==$c('#conDev')){box.hidden=true;return}
  const words=q.split(/\s+/).filter(Boolean);
  sugRows=devs.filter(d=>{const t=sugText(d);return words.every(w=>t.includes(w))}).slice(0,40);sugOn=sugRows.length===1?0:-1;
  box.innerHTML=sugRows.length?sugRows.map((d,i)=>`<div class="s${i===sugOn?' on':''}" role="option" data-i="${i}"><b>${esc2(d.host)}</b><span>${esc2(d.ip)}${d.site&&d.site!==d.ip?' · '+esc2(d.site):''}${d.role?' · '+esc2(d.role):''}</span></div>`).join('')
    :`<div class="none">${devs.length?'No device matches. Type an IP address to connect to it anyway.':'Device list not loaded yet.'}</div>`;
  box.hidden=false}
function takeSug(i){const d=sugRows[i];if(!d)return;$c('#conDev').value=`${d.host} (${d.ip})`;$c('#conSug').hidden=true;msg(`${d.host} selected - press Connect`)}
$c('#conDev').addEventListener('input',drawSug);$c('#conDev').addEventListener('focus',drawSug);
$c('#conDev').addEventListener('blur',()=>setTimeout(()=>{$c('#conSug').hidden=true},180));
// pointerdown, not click: picks the row before the input's blur hides the list (touch and mouse alike)
$c('#conSug').addEventListener('pointerdown',e=>{const r=e.target.closest('[data-i]');if(!r)return;e.preventDefault();takeSug(+r.dataset.i)});
$c('#conDev').addEventListener('keydown',e=>{const box=$c('#conSug');
  if((e.key==='ArrowDown'||e.key==='ArrowUp')&&!box.hidden&&sugRows.length){e.preventDefault();sugOn=(sugOn+(e.key==='ArrowDown'?1:-1)+sugRows.length)%sugRows.length;
    box.querySelectorAll('.s').forEach((x,i)=>x.classList.toggle('on',i===sugOn));box.querySelector('.s.on')?.scrollIntoView({block:'nearest'});return}
  if(e.key==='Escape'){box.hidden=true;return}
  if(e.key==='Enter'){e.preventDefault();if(!box.hidden&&sugOn>=0){takeSug(sugOn);return}box.hidden=true;$c('#conDev').blur();connect()}});
$c('#conQuick').onclick=async e=>{const b=e.target.closest('[data-q]');if(!b)return;const [cmd,label]=QUICK[b.dataset.q];
  const s=active;if(!s||s.dead||!s.id){msg('Connect a tab first',true);return}
  if(cmd==='@sfp-power'){s.term.write(`\r\n\x1b[2m[SFP Power] reading module power and port descriptions...\x1b[0m\r\n`);
    try{const r=await capi(`/api/console/${s.id}/sfp-power`,{});s.term.write(paint(s,r.report));send(s,'\r')}
    catch(err){s.term.writeln(`\x1b[31m[SFP Power] ${err.message}\x1b[0m`)}return}
  send(s,cmd+'\r');s.term.focus()};
addEventListener('resize',()=>{if(!root.hidden&&active)fit(active)});
addEventListener('beforeunload',()=>{sessions.forEach(s=>{if(s.id&&!s.dead)fetch((window.ND_CLOUD?'/api/relay/console/':'/api/console/')+s.id,{method:'DELETE',headers:H,keepalive:true})})});

/* ---------- route hook: show the persistent console inside the view, hide it on other tabs ---------- */
// open a Console tab straight away from another page: ndConsoleOpen('192.0.2.91','Lab Cisco ...',{mikrotik:true,host:...})
window.ndConsoleOpen=async function(ip,host,extra){
  pendingOpen={ip,host,extra:extra||{}};
  if(location.hash!=='#console'){location.hash='#console';await new Promise(r=>setTimeout(r,300))}
  if(root.hidden)await window.vConsole();
  connect();
};
window.vConsole=async function(){
  if(window.ND_CLOUD&&!(await ndRemoteGate('Console')))return;   // the online copy: only through a relaying NetDash
  if(false){
    const local='http://127.0.0.1:8088/#console';
    view.innerHTML=`<div class="bar"><h1 style="margin:0">Console</h1></div>
    <div class="panel" style="max-width:760px"><h2>The Console runs in the NetDash program</h2>
    <p>This is the online, read-only copy: it cannot open SSH sessions to your switches and firewalls. The Console works in
    <b>NetDash.exe</b> on a PC that is connected to the company network (LAN, or VPN to DC / DR), straight from that PC to the device.</p>
    <p><a href="${local}" target="_blank" rel="noopener"><button class="primary">Open the Console in my NetDash program</button></a></p>
    <ol class="sub" style="line-height:1.8">
      <li>Run <b>NetDash.exe</b> on this PC (the tray icon shows it is running).</li>
      <li>Connect to the company network or VPN.</li>
      <li>Press the button above, pick the device, Connect. First time on a PC: tray icon &gt; <i>Set SSH credentials</i>, or tick <i>Other account</i>.</li>
    </ol>
    <p class="muted">If the button shows "can't reach this page", NetDash.exe is not running on this PC.</p></div>`;
    return;
  }
  view.innerHTML='';view.appendChild(root);root.hidden=false;
  if(!devs.length){try{devs=(await api('/api/devices')).filter(d=>d.ip).sort((a,b)=>(a.site||'').localeCompare(b.site||'')||a.host.localeCompare(b.host))}catch(e){devs=[]}
  }
  activate(active);
};
addEventListener('hashchange',()=>{if(!location.hash.startsWith('#console')&&root.parentNode!==document.body){root.hidden=true;document.body.appendChild(root)}});
})();

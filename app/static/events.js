/* ---------- events: state changes between scans ---------- */
(()=>{const css=`
.ev-tabs{display:flex;gap:2px;border-bottom:1px solid var(--line);margin:0 0 14px}
.ev-tabs button{background:none;border:0;border-bottom:2px solid transparent;border-radius:0;padding:8px 14px;color:var(--muted);font-weight:600;font-size:12.5px;letter-spacing:.3px;text-transform:uppercase}
.ev-tabs button.on{color:var(--text);border-bottom-color:var(--accent,#2f6fde)}
.ev{display:grid;grid-template-columns:230px minmax(0,1fr);gap:0;border:1px solid var(--line);border-radius:10px;overflow:hidden;background:var(--panel)}
@media(max-width:900px){.ev{grid-template-columns:1fr}.ev-f{border-right:0!important;border-bottom:1px solid var(--line)}}
.ev-f{border-right:1px solid var(--line);padding:12px 12px 16px;font-size:13px}
.ev-f h4{margin:0 0 10px;font-size:11.5px;letter-spacing:.6px;text-transform:uppercase;color:var(--muted)}
.ev-f details{margin:0 0 10px}.ev-f summary{cursor:pointer;font-weight:600;padding:4px 0;list-style:none}.ev-f summary::-webkit-details-marker{display:none}
.ev-f summary:before{content:'\\25B8';display:inline-block;width:14px;color:var(--muted);transition:transform .15s}.ev-f details[open] summary:before{transform:rotate(90deg)}
.ev-f summary small{color:var(--muted);font-weight:400;margin-left:4px}
.ev-f label{display:flex;align-items:center;gap:7px;padding:3px 0 3px 14px;cursor:pointer}.ev-f label span{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ev-f label em{font-style:normal;color:var(--muted);font-size:11.5px;font-variant-numeric:tabular-nums}
.ev-m{min-width:0;padding:12px}
.ev-bar{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:10px}.ev-bar input[type=search]{flex:1;min-width:200px}
.ev-t{width:100%;border-collapse:collapse;font-size:13px}
.ev-t th{text-align:left;font-size:11.5px;color:var(--muted);font-weight:600;padding:7px 10px;border-bottom:1px solid var(--line);background:var(--panel2);position:sticky;top:0}
.ev-t td{padding:6px 10px;border-bottom:1px solid var(--line);vertical-align:top}
.ev-t tr.scan td{background:color-mix(in srgb,var(--panel2) 70%,transparent);font-size:12px;color:var(--muted);padding:5px 10px}
.ev-t tr.scan b{color:var(--text)}
.ev-t td.tm{white-space:nowrap;font-variant-numeric:tabular-nums}.ev-t td.nm{white-space:nowrap}
.sv{display:inline-flex;align-items:center;gap:6px;white-space:nowrap}.sv i{width:10px;height:10px;border-radius:50%}
.sv.down i{background:#d23f3f}.sv.warning i{background:#e0a030}.sv.up i{background:#2fae62}.sv.info i{background:#4a86e8}
.ev-wrap{max-height:calc(100vh - 290px);min-height:240px;overflow:auto;border:1px solid var(--line);border-radius:8px}
.ev-kpi{display:flex;gap:8px;flex-wrap:wrap;margin:0 0 12px}.ev-kpi div{border:1px solid var(--line);border-radius:8px;padding:6px 12px;display:grid;min-width:92px}
.ev-kpi b{font-size:18px;font-variant-numeric:tabular-nums}.ev-kpi span{font-size:11.5px;color:var(--muted)}
.ev-flap{border:1px solid color-mix(in srgb,var(--warn) 45%,var(--line));border-radius:10px;padding:10px 12px;margin:0 0 12px;background:color-mix(in srgb,var(--warn) 6%,var(--panel))}
.ev-t tr.burst td{background:color-mix(in srgb,var(--panel2) 55%,transparent)}
.dv-strip{margin:0 0 14px}
.dv-strip .hd{display:flex;align-items:baseline;gap:14px;flex-wrap:wrap;margin:0 0 8px;font-size:12.5px}
.dv-strip .lg{display:inline-flex;align-items:center;gap:6px;color:var(--text)}.dv-strip .lg i{width:10px;height:10px;border-radius:2px;display:inline-block}
.dv-plot{position:relative;display:flex;align-items:flex-end;gap:2px;height:68px;border-bottom:1px solid var(--line)}
.dv-plot.dense{gap:1px}
.dv-day{flex:1 1 0;min-width:2px;height:100%;display:flex;flex-direction:column-reverse;gap:2px;padding:0;margin:0;border:0;border-radius:0;background:none;box-shadow:none;cursor:pointer}
.dv-day:hover,.dv-day:focus-visible{background:color-mix(in srgb,var(--text) 7%,transparent);outline:none}
.dv-day i{display:block;width:100%;flex:none}.dv-day i.dn{background:var(--bad)}.dv-day i.ot{background:var(--accent)}
.dv-day i:last-child{border-radius:4px 4px 0 0}
.dv-plot.sel .dv-day:not(.on) i{opacity:.3}
.dv-tip{position:absolute;bottom:calc(100% + 6px);transform:translateX(-50%);background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:6px 10px;font-size:12px;line-height:1.6;white-space:nowrap;box-shadow:0 6px 18px rgba(0,0,0,.18);pointer-events:none;z-index:5}
.dv-ax{display:flex;justify-content:space-between;font-size:11px;color:var(--muted);margin-top:4px;font-variant-numeric:tabular-nums}
`;const st=document.createElement('style');st.textContent=css;document.head.appendChild(st)})();

const SEV={down:'Down',warning:'Warning',up:'Up',info:'Info'},SEVR={down:0,warning:1,up:2,info:3};
// "Today at 21:48", "Yesterday at 09:12", else the date
function evTime(at){if(!at)return'';const d=new Date(at.replace(' ','T')),t=at.slice(11,16),n=new Date();
  const day=x=>new Date(x.getFullYear(),x.getMonth(),x.getDate()).getTime(),k=(day(n)-day(d))/864e5;
  return k===0?`Today at ${t}`:k===1?`Yesterday at ${t}`:`${at.slice(0,10)} ${t}`}

async function vEvents(){
  await loadDevices();
  let st={};try{st=JSON.parse(sessionStorage.getItem('nd-ev'))||{}}catch(e){}
  const save=()=>{try{sessionStorage.setItem('nd-ev',JSON.stringify(st))}catch(e){}};
  st.tab=st.tab||'recent';st.hours=st.hours||24;
  view.innerHTML=`<div class="bar"><h1 style="margin:0">Events</h1><div class="grow"></div><span class="muted" id="evNext"></span></div>
  <p class="sub">State changes between network scans: ports going down or up, port-channel members, spanning tree, OSPF and LLDP neighbours, VRRP, optics and switches that stop answering. Every 15-minute poll is compared with the one before it.</p>
  <div class="ev-tabs"><button data-t="recent">Recent events</button><button data-t="compare">Compare two scans</button></div>
  <div id="evBody"></div>`;
  view.querySelectorAll('.ev-tabs button').forEach(b=>{b.classList.toggle('on',b.dataset.t===st.tab);b.onclick=()=>{st.tab=b.dataset.t;save();vEvents()}});
  api('/api/poll').then(p=>{const e=$('#evNext');if(e&&p)e.textContent=p.running?'Scanning now…':p.next?`Next scan ${evTime(p.next)}`:''}).catch(()=>{});
  const body=$('#evBody');
  const scans=await api('/api/events/scans');
  if(st.tab==='recent'){
    const D=await api('/api/events?hours='+st.hours);
    if(!scans.length){body.innerHTML=`<div class="panel empty">No scans recorded yet. The next live poll is stored as the starting point, and every poll after it lists what changed.</div>`;return}
    evTable(body,D.events,{st,save,group:true,scans,controls:`<select id="evH">${[[1,'Last hour'],[6,'Last 6 hours'],[24,'Last 24 hours'],[168,'Last 7 days'],[720,'Last 30 days'],[4320,'Last 180 days']]
      .map(([h,t])=>`<option value="${h}" ${+st.hours===h?'selected':''}>${t}</option>`).join('')}</select>`,
      note:`${scans.length} scans recorded since ${esc(evTime(D.first_scan))}.`});
    const h=$('#evH');if(h)h.onchange=()=>{st.hours=+h.value;save();vEvents()};
  }else{
    if(scans.length<2){body.innerHTML=`<div class="panel empty">Two scans are needed to compare. ${scans.length?`One scan so far (${esc(evTime(scans[0].at))}).`:'None yet.'} The next poll adds another.</div>`;return}
    const has=a=>scans.some(s=>s.at===a);if(!has(st.to))st.to=scans[0].at;if(!has(st.from)||st.from>=st.to)st.from=(scans.find(s=>s.at<st.to)||scans[1]).at;
    const opt=sel=>scans.map(s=>`<option value="${esc(s.at)}" ${s.at===sel?'selected':''}>${esc(evTime(s.at))}  (${s.ok}/${s.total} switches)</option>`).join('');
    body.innerHTML=`<div class="ev-bar" style="margin-bottom:12px"><label class="muted">From</label><select id="evA">${opt(st.from)}</select>
      <button id="evSw" title="Swap">⇄</button><label class="muted">to</label><select id="evB">${opt(st.to)}</select>
      <button id="evPrev" title="The scan before this one, against this one">Last change</button></div><div id="evC"></div>`;
    const run=async()=>{st.from=$('#evA').value;st.to=$('#evB').value;save();
      const C=await api(`/api/events/compare?from=${encodeURIComponent(st.from)}&to=${encodeURIComponent(st.to)}`);
      evTable($('#evC'),C.events,{st,save,group:false,note:`What is different on ${esc(evTime(C.to))} compared with ${esc(evTime(C.from))}. A port that went down and came back between the two scans shows no change here; Recent events lists every step.`})};
    $('#evA').onchange=run;$('#evB').onchange=run;
    $('#evSw').onclick=()=>{const a=$('#evA').value;$('#evA').value=$('#evB').value;$('#evB').value=a;run()};
    $('#evPrev').onclick=()=>{$('#evB').value=scans[0].at;$('#evA').value=scans[1].at;run()};
    run();
  }
}

// filters on the left (event name, severity, switch), search, table. Grouped by scan when group=true.
// one=true: a single device's events (its page's Events tab): no switch filter or column, and the search box is the
// device page's own "Search this tab" box, which drives the hidden #evQ.
function evTable(box,E,{st,save,group,controls='',note='',scans=[],one=false}){
  st.f=st.f||{};const F=st.f;
  const count=k=>{const m={};E.forEach(e=>m[e[k]]=(m[e[k]]||0)+1);return Object.entries(m)};
  const names=count('name').sort((a,b)=>b[1]-a[1]),sevs=count('sev').sort((a,b)=>SEVR[a[0]]-SEVR[b[0]]),hosts=count('host').sort((a,b)=>a[0].localeCompare(b[0]));
  const grp=(k,t,list,lab=x=>x)=>{const off=new Set(F[k]||[]);return `<details ${list.length&&list.length<12||F['o_'+k]?'open':''} data-g="${k}"><summary>${t}<small>(${list.length-list.filter(([v])=>off.has(v)).length} of ${list.length})</small></summary>
    ${list.map(([v,n])=>`<label><input type="checkbox" data-k="${k}" value="${esc(v)}" ${off.has(v)?'':'checked'}><span>${lab(v)}</span><em>${n}</em></label>`).join('')||'<p class="muted" style="margin:2px 0 0 14px">None</p>'}</details>`};
  const S={down:0,warning:0,up:0,info:0};E.forEach(e=>S[e.sev]=(S[e.sev]||0)+1);
  // an object that changed 3 times or more in this period is flapping: named once above the table, marked in it
  const fam=n=>n.replace(/ (Down|Up|Dead|Alive|Lost|New|Changed|Removed|Added|Inserted|Recovered|Reachable|Unreachable)$/,''),fkey=e=>`${e.ip}|${e.obj}|${fam(e.name)}`,FL={},OPEN=new Set();
  if(group)E.forEach(e=>{(FL[fkey(e)]=FL[fkey(e)]||[]).push(e)});
  const flaps=Object.values(FL).filter(l=>l.length>=3).sort((a,b)=>b.length-a.length),isFlap=e=>group&&FL[fkey(e)]&&FL[fkey(e)].length>=3;
  box.innerHTML=`<div class="ev-kpi"><div><b>${E.length}</b><span>changes</span></div><div><b class="bad">${S.down}</b><span>down</span></div>
    <div><b class="warn">${S.warning}</b><span>warning</span></div><div><b class="ok">${S.up}</b><span>recovered</span></div><div><b>${S.info}</b><span>info</span></div></div>
  ${flaps.length?`<div class="ev-flap" id="evFlap"><b>${flaps.length} flapping</b> <span class="muted">changed 3 times or more in this period. Click one to see only its changes.</span>
    <div class="chips" style="margin-top:8px">${flaps.slice(0,12).map(l=>`<button class="chip${F.fk===fkey(l[0])?' on':''}" data-fk="${esc(fkey(l[0]))}" title="${esc(l[0].msg)}">${one?'':esc(l[0].host)+' · '}${esc(fam(l[0].name))} ${esc(String(l[0].obj).split('|').pop())} <small>×${l.length}</small></button>`).join('')}${flaps.length>12?`<span class="muted" style="align-self:center">and ${flaps.length-12} more</span>`:''}</div></div>`:''}
  <div class="ev"><aside class="ev-f"><h4>Filters</h4>${grp('name','Event name',names)}${grp('sev','Severity',sevs,v=>`<span class="sv ${v}"><i></i>${SEV[v]||v}</span>`)}${one?'':grp('host','Switch',hosts)}
    <button id="evAll" style="margin-top:4px">Show all</button></aside>
  <div class="ev-m"><div class="ev-bar"><input type="search" id="evQ" placeholder="Search events…" value="${esc(F.q||'')}" ${one?'hidden':''}>${controls}${group?`<label title="Four or more changes of one kind on one switch in the same scan are shown as one line"><input type="checkbox" id="evGrp" ${F.grp!==false?'checked':''}> Group repeats</label>`:''}</div>
    <p class="muted" style="margin:0 0 8px;font-size:12.5px">${note}</p><div class="ev-wrap" id="evW"></div></div></div>`;
  const draw=()=>{const q=(F.q||'').toLowerCase(),off=k=>new Set(F[k]||[]),on=off('name'),os=off('sev'),oh=off('host');
    const R=E.filter(e=>!on.has(e.name)&&!os.has(e.sev)&&!oh.has(e.host)&&(!F.fk||!group||fkey(e)===F.fk)&&(!q||[e.name,e.host,e.msg,e.ip].join(' ').toLowerCase().includes(q)));
    if(!E.length){$('#evW').innerHTML=`<div class="empty">${group?'No changes in this period. Every scan matched the one before it.':'No differences between these two scans.'}</div>`;return}
    if(!R.length){$('#evW').innerHTML='<div class="empty">No events match the filters</div>';return}
    let last=null,rows='';
    const node=e=>one?'':`<td class="nm">${devIdx[e.ip]?devLink(e.ip):esc(e.host)}</td>`;
    const msg=e=>one&&e.host&&String(e.msg).startsWith(e.host+' - ')?String(e.msg).slice(e.host.length+3):e.msg;   // the device's own page: no "HOST - " prefix
    const row=e=>`<tr><td class="tm" title="${e.prev_at?esc(`Changed between the scans at ${e.prev_at} and ${e.at}`):esc(e.at)}">${esc(evTime(e.at))}</td><td class="nm">${esc(e.name)}${isFlap(e)?` <span class="pill warn" title="Changed ${FL[fkey(e)].length} times in this period">flapping</span>`:''}</td>${node(e)}
        <td><span class="sv ${e.sev}"><i></i>${SEV[e.sev]||esc(e.sev)}</span></td><td>${esc(msg(e))}</td></tr>`;
    // four or more changes of one kind on one switch in one scan (a VRRP failover moves 60 groups at once): one line
    const bkey=e=>`${e.at}|${e.host}|${e.name}`,cnt={},perScan={},done=new Set(),grp=group&&F.grp!==false;
    R.forEach(e=>{cnt[bkey(e)]=(cnt[bkey(e)]||0)+1;perScan[e.at]=(perScan[e.at]||0)+1});
    for(const e of R){
      if(group&&e.at!==last){last=e.at;const n=perScan[e.at];
        rows+=`<tr class="scan"><td colspan="${one?4:5}">Scan <b>${esc(evTime(e.at))}</b>${e.prev_at?` compared with ${esc(evTime(e.prev_at))}`:''} · ${n} change${n>1?'s':''}</td></tr>`}
      const k=bkey(e);
      if(grp&&cnt[k]>=4){if(done.has(k))continue;done.add(k);const op=OPEN.has(k);
        rows+=`<tr class="burst"><td class="tm">${esc(evTime(e.at))}</td><td class="nm">${esc(e.name)}</td>${node(e)}
          <td><span class="sv ${e.sev}"><i></i>${SEV[e.sev]||esc(e.sev)}</span></td><td><b>${cnt[k]} ×</b> ${esc(e.name)} in this scan <button class="lnk" data-b="${esc(k)}">${op?'hide':'show all'}</button></td></tr>`;
        if(op)rows+=R.filter(x=>bkey(x)===k).map(row).join('');continue}
      rows+=row(e)}
    $('#evW').innerHTML=`<table class="ev-t"><thead><tr><th style="width:150px">Time</th><th style="width:200px">Name</th>${one?'':'<th style="width:190px">Node Name</th>'}<th style="width:100px">Severity</th><th>Message</th></tr></thead><tbody>${rows}</tbody></table>`};
  box.querySelectorAll('.ev-f input[type=checkbox]').forEach(c=>c.onchange=()=>{const k=c.dataset.k,s=new Set(F[k]||[]);c.checked?s.delete(c.value):s.add(c.value);F[k]=[...s];save();
    const d=c.closest('details'),list=d.querySelectorAll('input'),n=[...list].filter(x=>x.checked).length;d.querySelector('summary small').textContent=`(${n} of ${list.length})`;draw()});
  box.querySelectorAll('.ev-f details').forEach(d=>d.ontoggle=()=>{F['o_'+d.dataset.g]=d.open;save()});
  $('#evAll').onclick=()=>{['name','sev','host'].forEach(k=>F[k]=[]);F.q='';F.fk='';box.querySelectorAll('#evFlap .chip').forEach(c=>c.classList.remove('on'));save();box.querySelectorAll('.ev-f input').forEach(c=>c.checked=true);$('#evQ').value='';
    box.querySelectorAll('.ev-f details').forEach(d=>{const l=d.querySelectorAll('input');d.querySelector('summary small').textContent=`(${l.length} of ${l.length})`});draw()};
  let t;$('#evQ').oninput=e=>{clearTimeout(t);t=setTimeout(()=>{F.q=e.target.value;save();draw()},150)};
  $('#evW').onclick=e=>{const b=e.target.closest('[data-b]');if(!b)return;OPEN.has(b.dataset.b)?OPEN.delete(b.dataset.b):OPEN.add(b.dataset.b);draw()};
  const g=$('#evGrp');if(g)g.onchange=()=>{F.grp=g.checked;save();draw()};
  const fl=$('#evFlap');if(fl)fl.onclick=e=>{const b=e.target.closest('[data-fk]');if(!b)return;F.fk=F.fk===b.dataset.fk?'':b.dataset.fk;save();
    fl.querySelectorAll('.chip').forEach(c=>c.classList.toggle('on',c.dataset.fk===F.fk));draw()};
  if(F.fk&&!(group&&FL[F.fk]&&FL[F.fk].length>=3)){F.fk='';save()}      // the flapping filter belongs to another period
  draw();
}

// ---------------------------------------------------------------------------------------------------------------
// Device page > Events tab: everything recorded for one device (up to 180 days back) with the Events page's filters,
// an events-per-day strip (click a day to list only that day) and the period as CSV. The device page's
// "Search this tab" box searches these events.
const evDay=k=>new Date(k+'T00:00').toLocaleDateString(undefined,{weekday:'short',day:'numeric',month:'short'});

async function devEvents(ip){
  const box=$('#dvEv');if(!box)return;
  let st={};try{st=JSON.parse(sessionStorage.getItem('nd-dev-ev'))||{}}catch(e){}
  const save=()=>{try{sessionStorage.setItem('nd-dev-ev',JSON.stringify(st))}catch(e){}};
  if(st.ip!==ip)st={hours:st.hours||168,ip};        // filters and the picked day belong to one device; the period is kept
  let D;try{D=await api(`/api/device/${encodeURIComponent(ip)}/events?hours=${st.hours}`)}
  catch(e){box.innerHTML=`<div class="empty"><span class="bad">${esc(e.message)}</span></div>`;return}
  if(!document.body.contains(box))return;
  if(!D.stored&&!D.device_scans){box.innerHTML='<div class="empty">No events for this device. Events are recorded for the switches in the 15-minute live poll, and this one has not been scanned yet.</div>';return}
  const R=[[24,'Last 24 hours'],[168,'Last 7 days'],[720,'Last 30 days'],[2160,'Last 90 days'],[4320,'Last 180 days']];
  const draw=()=>{
    if(st.day&&!D.events.some(e=>e.at.startsWith(st.day)))st.day='';
    const E=st.day?D.events.filter(e=>e.at.startsWith(st.day)):D.events;
    st.f=st.f||{};st.f.q=typeof _tabQ==='string'?_tabQ:(st.f.q||'');
    box.innerHTML=`${st.hours>=168?evStrip(D,st):''}<div id="dvEvT"></div>`;
    evTable($('#dvEvT'),E,{st,save,group:true,one:true,
      controls:`<select id="dvEvH" title="How far back">${R.map(([h,t])=>`<option value="${h}" ${+st.hours===h?'selected':''}>${t}</option>`).join('')}</select>
        ${st.day?`<button class="chip on" id="dvEvDay" title="Show the whole period again">${esc(evDay(st.day))} ✕</button>`:''}
        <a href="/api/device/${encodeURIComponent(ip)}/events?hours=${st.hours}&format=csv" download><button title="Every event of this period as a spreadsheet">Download CSV</button></a>`,
      note:`${D.events.length.toLocaleString()} event${D.events.length===1?'':'s'} in this period${D.truncated?' (the newest 5,000)':''}${st.day?`, ${E.length} on ${esc(evDay(st.day))}`:''}. `
        +`${D.stored.toLocaleString()} stored for this device${D.oldest?` since ${esc(evTime(D.oldest))}`:''}; events are kept ${D.keep_days} days.`});
    $('#dvEvH').onchange=e=>{st.hours=+e.target.value;st.day='';save();devEvents(ip)};
    const dd=$('#dvEvDay');if(dd)dd.onclick=()=>{st.day='';save();draw()};
    $('#evAll').addEventListener('click',()=>{const i=$('#tabQ'),n=$('#tabQN');if(i)i.value='';if(n)n.textContent='';_tabQ=''});
    const pl=box.querySelector('.dv-plot');if(pl)evStripWire(pl,D,st,()=>{save();draw()});
  };
  draw();
}

// one bar per day: down changes at the base (red), every other change above (accent); hover for the breakdown
function evStrip(D,st){
  const by={};D.days.forEach(x=>by[x.day]=x);
  const key=d=>`${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
  const days=[];for(let i=Math.ceil(st.hours/24)-1;i>=0;i--){const d=new Date();d.setDate(d.getDate()-i);const x=by[key(d)]||{};
    days.push({k:key(d),dn:x.down||0,ot:(x.warning||0)+(x.up||0)+(x.info||0)})}
  const max=Math.max(1,...days.map(d=>d.dn+d.ot)),H=58,px=v=>v?Math.max(2,Math.round(v/max*H)):0;
  const top=days.reduce((a,b)=>b.dn+b.ot>a.dn+a.ot?b:a,days[0]),sh=k=>new Date(k+'T00:00').toLocaleDateString(undefined,{month:'short',day:'numeric'});
  return `<div class="dv-strip"><div class="hd"><b>Events per day</b><span class="lg"><i style="background:var(--bad)"></i>Down</span><span class="lg"><i style="background:var(--accent)"></i>Other changes (warning, up, info)</span>
      <span class="muted">${top.dn+top.ot?`busiest day ${esc(sh(top.k))}: ${top.dn+top.ot} · click a day to list only that day`:'no changes in this period'}</span></div>
    <div class="dv-plot${days.length>90?' dense':''}${st.day?' sel':''}">${days.map(d=>`<button class="dv-day${d.k===st.day?' on':''}" data-d="${d.k}" aria-label="${esc(evDay(d.k))}: ${d.dn+d.ot} changes, ${d.dn} down">${
      d.dn?`<i class="dn" style="height:${px(d.dn)}px"></i>`:''}${d.ot?`<i class="ot" style="height:${px(d.ot)}px"></i>`:''}</button>`).join('')}<div class="dv-tip" hidden></div></div>
    <div class="dv-ax"><span>${esc(sh(days[0].k))}</span><span>${esc(sh(days[Math.floor(days.length/2)].k))}</span><span>Today</span></div></div>`}

function evStripWire(pl,D,st,redraw){
  const tip=pl.querySelector('.dv-tip'),by={};D.days.forEach(x=>by[x.day]=x);
  const show=b=>{const x={down:0,warning:0,up:0,info:0,...by[b.dataset.d]},t=x.down+x.warning+x.up+x.info;
    tip.innerHTML=`<b>${esc(evDay(b.dataset.d))}</b> · ${t} change${t===1?'':'s'}<br>${['down','warning','up','info'].map(s=>`<span class="sv ${s}"><i></i>${x[s]} ${s}</span>`).join(' &nbsp; ')}`;
    tip.hidden=false;const w=tip.offsetWidth,c=b.offsetLeft+b.offsetWidth/2;tip.style.left=Math.min(pl.clientWidth-w/2,Math.max(w/2,c))+'px'};
  pl.onmouseover=e=>{const b=e.target.closest('.dv-day');if(b)show(b)};pl.onfocusin=e=>{const b=e.target.closest('.dv-day');if(b)show(b)};
  pl.onmouseleave=()=>{tip.hidden=true};pl.onfocusout=()=>{tip.hidden=true};
  pl.onclick=e=>{const b=e.target.closest('.dv-day');if(!b)return;st.day=st.day===b.dataset.d?'':b.dataset.d;redraw()}}

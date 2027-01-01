/* ---------- Polling page: live SSH poll status + persisted log ---------- */
(()=>{const st=document.createElement('style');st.textContent=`
.plog{background:var(--panel2);border:1px solid var(--line);border-radius:8px;height:min(58vh,640px);overflow:auto;font:12.5px/1.6 var(--mono);padding:6px 0}
.plog .r{display:grid;grid-template-columns:140px 64px 180px 1fr;gap:10px;padding:1px 12px}
.plog .r:hover{background:var(--panel)}
.plog .r.cycle{border-top:1px solid var(--line);margin-top:4px;padding-top:5px;font-weight:600}
.plog .t{color:var(--muted)}.plog .h{color:var(--muted);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.lv{font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:.3px}
.lv.ok{color:var(--ok)}.lv.error{color:var(--bad)}.lv.warn{color:var(--warn)}.lv.cycle{color:var(--accent)}.lv.info,.lv.cmd{color:var(--muted)}
.plog .r.cmd .m{color:var(--muted)}
#paForm[hidden],#paForm [hidden]{display:none}
@media(max-width:800px){.plog .r{grid-template-columns:1fr;gap:0;padding:4px 12px}}
`;document.head.appendChild(st)})();

let POLL_SINCE=0,POLL_TIMER=null;
// Poll accounts: extra SSH logins for switches the main account cannot open (poll_accounts.py). Passwords only go in.
async function drawAccounts(){const box=$('#paccts');if(!box||CLOUD)return;
  const call=(p,b)=>api('/api/poll/accounts'+p,{method:'POST',headers:{'X-NetDash-Console':'1','Content-Type':'application/json'},body:JSON.stringify(b||{})});
  const head='<div class="bar"><h2 style="margin:0">Poll accounts</h2><div class="grow"></div><button id="paAdd" aria-expanded="false" aria-controls="paForm">Add account</button></div>';
  let S;try{S=await call('')}catch(e){
    if(!$('#paccts'))return;
    box.innerHTML=`<h2>Poll accounts</h2><p class="muted">${/not found/i.test(e.message)?'Restart NetDash to use this. The running copy is older than this page.':esc(e.message)}</p>`;return}
  if(!$('#paccts'))return;
  const sw=DEV.filter(d=>d.role!=='firewall').sort((a,b)=>(a.host||a.ip).localeCompare(b.host||b.ip));
  const scope=a=>a.networks.length?a.networks.map(n=>n.replace(/\/32$/,'')).join(', '):'All switches';
  const rows=[...(S.main&&!S.main_added?[{name:'Main account',user:S.main,networks:[],enabled:true,main:true}]:[]),...S.accounts];
  box.innerHTML=head+`<p class="sub" style="margin-bottom:10px">Add a login for switches the main account cannot open. An account limited to a network is tried first there; one for all switches is tried last. Each is tried once per switch, so a wrong password is not repeated.</p>
    ${rows.length?table([{h:'Name',f:a=>esc(a.name),v:a=>a.name},{h:'Username',f:a=>esc(a.user),v:a=>a.user,cls:'mono'},{h:'Used on',f:a=>a.main?'All switches':esc(scope(a)),v:a=>scope(a)},
      {h:'Status',f:a=>a.enabled?'<span class="ok">On</span>':'<span class="muted">Off</span>',v:a=>a.enabled?1:0},
      {h:'',f:a=>a.main?'':`<button data-pa-on="${esc(a.id)}" data-to="${a.enabled?'':'1'}" style="padding:3px 10px;font-size:12px">${a.enabled?'Turn off':'Turn on'}</button> <button data-pa-del="${esc(a.id)}" data-name="${esc(a.name)}" style="padding:3px 10px;font-size:12px">Remove</button>`}],rows,{}):'<div class="empty">No account saved yet. Add one to start polling.</div>'}
    <form class="form" id="paForm" hidden autocomplete="off" style="max-width:780px;margin-top:14px">
      <label>Username<input name="user" required maxlength="64" autocomplete="off" spellcheck="false"></label>
      <label>Password<input name="pass" type="password" required maxlength="256" autocomplete="new-password"></label>
      <label>Name (optional)<input name="name" maxlength="60" placeholder="e.g. Warehouse switches"></label>
      <label>Use on<select name="scope">${S.main?'<option value="nets">Only these networks</option>':''}<option value="all">All switches</option></select></label>
      <label class="full" id="paNets">Networks<input name="networks" placeholder="10.1.2.0/24, 10.1.3.7" spellcheck="false"></label>
      <label class="full">Test on this switch first<input name="test" list="paSw" required placeholder="Type a name or address" spellcheck="false"><datalist id="paSw">${sw.map(d=>`<option value="${esc(d.ip)}">${esc(d.host||'')}</option>`).join('')}</datalist></label>
      <p class="full bad" id="paErr" role="alert" style="margin:0" hidden></p>
      <div class="full" style="display:flex;gap:10px;align-items:center"><button class="primary" id="paSave">Test and save</button><button type="button" id="paCancel">Cancel</button>
        <span class="muted" style="font-size:12.5px">Saved only if the switch accepts the login.</span></div></form>`;
  const form=$('#paForm'),nets=()=>{$('#paNets').hidden=form.scope.value==='all'};
  nets();form.scope.onchange=nets;
  const show=on=>{form.hidden=!on;$('#paAdd').setAttribute('aria-expanded',on);if(on)form.user.focus();else form.reset(),nets(),$('#paErr').hidden=true};
  $('#paAdd').onclick=()=>show(form.hidden);$('#paCancel').onclick=()=>show(false);
  const fail=m=>{const e=$('#paErr');e.textContent=m;e.hidden=false};
  form.onsubmit=async e=>{e.preventDefault();const b=$('#paSave'),all=form.scope.value==='all',t=form.test.value.trim();
    const dev=sw.find(d=>d.ip===t)||sw.find(d=>(d.host||'').toLowerCase()===t.toLowerCase());
    if(!all&&!form.networks.value.trim())return fail('Enter at least one network, or choose All switches');
    if(!dev)return fail('Choose a switch from the list to test on');
    $('#paErr').hidden=true;b.disabled=true;b.textContent='Testing…';
    try{const r=await call('/add',{name:form.name.value,user:form.user.value,pass:form.pass.value,networks:all?'':form.networks.value,test_ip:dev.ip});
      toast(`Saved. ${r.tested} accepted the login`);drawAccounts()}
    catch(err){form.pass.value='';fail(err.message);b.disabled=false;b.textContent='Test and save'}};
  box.onclick=async e=>{const on=e.target.closest('[data-pa-on]'),del=e.target.closest('[data-pa-del]');if(!on&&!del)return;
    if(del&&!confirm(`Remove the account "${del.dataset.name}"? NetDash forgets its password.`))return;
    try{await call(on?'/enable':'/remove',on?{id:on.dataset.paOn,enabled:!!on.dataset.to}:{id:del.dataset.paDel});toast(del?'Account removed':'Saved');drawAccounts()}catch(err){toast(err.message)}}}
async function vPolling(){
  clearTimeout(POLL_TIMER);POLL_SINCE=0;
  let f={lvl:'all',cmd:false,q:'',follow:true};try{f={...f,...JSON.parse(sessionStorage.getItem('nd-plog')||'{}')}}catch(e){}
  view.innerHTML=`<div class="bar"><h1 style="margin:0">Polling</h1><span id="pstate" class="muted"></span><div class="grow"></div><button id="ppause" title="Stop or resume automatic background polling on this PC">⏹ Stop polling</button><button id="pstop" hidden title="Abort only the currently running poll cycle without pausing future timed polls">Abort cycle</button><button id="pfnow">Poll firewalls now</button><button class="primary" id="pnow">Poll switches now</button></div>
  <p class="sub">Read-only SSH poll of every switch every 15 minutes, and of the FortiGates every 2 hours.<br><span id="pskip" class="warn"></span><span id="pbk"></span></p>
  <h2 style="margin:4px 0 8px">Switches <span class="muted" style="font-size:13px;font-weight:400">every 15 min</span></h2>
  <div class="kpis" id="pk"></div>
  <h2 style="margin:14px 0 8px">Firewalls <span class="muted" style="font-size:13px;font-weight:400">every 2 h</span> <span id="pfstate" class="muted" style="font-size:13px;font-weight:400"></span></h2>
  <div class="kpis" id="pkf"></div>
  <div class="panel"><div class="bar"><h2 style="margin:0">Last cycle by switch</h2><div class="grow"></div><button id="precheck" hidden title="Poll the failed switches again now (earlier refused logins are tried again once)">Recheck failed</button></div><div id="pdev"></div></div>
  <div class="panel"><h2>Last cycle by firewall</h2><div id="pfw"></div></div>
  ${CLOUD?'':'<div class="panel" id="paccts"></div>'}
  <div class="panel"><div class="bar"><h2 style="margin:0">Log</h2><div class="grow"></div>
    <select id="flvl"><option value="all">All events</option><option value="cycle">Cycle start / finish</option><option value="problems">Errors and warnings</option><option value="ok">Device results</option></select>
    <label class="tg"><input type="checkbox" id="fcmd" ${f.cmd?'checked':''}> Show commands</label>
    <input id="fq" placeholder="Filter switch or text" value="${esc(f.q)}" style="width:200px">
    <label><input type="checkbox" id="ffol" ${f.follow?'checked':''}> Follow</label></div>
    <div class="plog" id="plog"><div class="empty">Loading log</div></div></div>`;
  $('#flvl').value=f.lvl;
  const LOG=[];
  const save=()=>{f={lvl:$('#flvl').value,cmd:$('#fcmd').checked,q:$('#fq').value,follow:$('#ffol').checked};try{sessionStorage.setItem('nd-plog',JSON.stringify(f))}catch(e){};drawLog()};
  ['#flvl','#fcmd','#ffol'].forEach(s=>$(s).onchange=save);$('#fq').oninput=save;
  $('#pnow').onclick=async()=>{$('#pnow').disabled=true;try{await api('/api/poll/run',{method:'POST',body:'{}'});toast('Poll started');tick(1500)}catch(e){toast(e.message);$('#pnow').disabled=false}};
  if($('#ppause'))$('#ppause').onclick=async()=>{const b=$('#ppause'),wantResume=b.dataset.paused==='1';b.disabled=true;
    try{await api(wantResume?'/api/poll/resume':'/api/poll/pause',{method:'POST',body:'{}'});
      toast(wantResume?'Automatic polling resumed on this PC':'Polling stopped on this PC');
      if(typeof liveTick==='function')liveTick();tick(500)}
    catch(e){toast(e.message);b.disabled=false}};
  $('#pstop').onclick=async()=>{const b=$('#pstop');b.disabled=true;b.textContent='Aborting…';
    try{await api('/api/poll/stop',{method:'POST',body:'{}'});toast('Stopping current cycle: unstarted devices are skipped, nothing is stored');tick(1500)}
    catch(e){toast(e.message);b.disabled=false;b.textContent='Abort cycle'}};
  $('#pfnow').onclick=async()=>{$('#pfnow').disabled=true;try{await api('/api/fw-poll/run',{method:'POST',body:'{}'});toast('Firewall poll started');tick(1500)}catch(e){toast(e.message);$('#pfnow').disabled=false}};
  const recheck=async(ips,btn)=>{if(btn)btn.disabled=true;
    try{await api('/api/poll/recheck',{method:'POST',body:JSON.stringify({ips})});toast(`Rechecking ${ips.length} switch${ips.length>1?'es':''}`);tick(1500)}
    catch(e){toast(e.message);if(btn)btn.disabled=false}};
  $('#pdev').onclick=e=>{const b=e.target.closest('[data-recheck]');if(b)recheck([b.dataset.recheck],b)};
  $('#precheck').onclick=e=>recheck(JSON.parse(e.target.dataset.ips||'[]'),e.target);
  const dur=s=>s.last_start&&s.last_end&&s.last_end>=s.last_start?Math.round((new Date(s.last_end.replace(' ','T'))-new Date(s.last_start.replace(' ','T')))/1000):null;
  const kpis=(s,devs,noun)=>{const ok=devs.filter(d=>d.ok).length,d=dur(s);
    return `<div class="kpi"><span>${noun} OK</span><b class="${devs.length-ok?'warn':'ok'}">${devs.length?`${ok}/${devs.length}`:'-'}</b></div>
      <div class="kpi"><span>Last poll</span><b style="font-size:16px">${esc(s.last_end||'never')}</b></div>
      <div class="kpi"><span>Cycle time</span><b>${d!=null?`${Math.floor(d/60)}m ${d%60}s`:'-'}</b></div>
      <div class="kpi"><span>Next poll</span><b style="font-size:16px">${esc(s.running?'after this one':(s.next||'-'))}</b></div>`};
  const okCell={h:'Result',f:d=>d.ok?'<span class="sev" style="background:color-mix(in srgb,var(--ok) 15%,transparent);color:var(--ok)">OK</span>':'<span class="sev high">Failed</span>',v:d=>d.ok?1:0};
  function drawFw(s){if(!s)return;
    const devs=Object.entries(s.devices||{}).map(([ip,d])=>({ip,...d})).sort((a,b)=>a.ok-b.ok||a.host.localeCompare(b.host));
    $('#pfstate').innerHTML=s.running?'<span class="warn">polling now</span>':s.paused?'<span class="warn">stopped</span>':!s.configured?'<span class="bad">no SSH credentials</span>':s.last_end?`<span class="ok">live</span> as ${esc(s.user||'')}`:'waiting for first poll';
    $('#pfnow').disabled=!s.configured||s.running;
    $('#pkf').innerHTML=kpis(s,devs,'Firewalls');
    const n=k=>({f:d=>d.counts?.[k]??'-',v:d=>d.counts?.[k]||0});
    $('#pfw').innerHTML=table([okCell,
      {h:'Firewall',f:d=>devLink(d.ip),v:d=>d.host},{h:'IP',k:'ip',cls:'mono'},
      {h:'Time',f:d=>d.secs!=null?d.secs+'s':'-',v:d=>d.secs||0},
      {h:'Interfaces',...n('intf')},{h:'Routes',...n('routes')},{h:'ARP',...n('arp')},{h:'OSPF',...n('ospf')},
      {h:'IPsec',f:d=>d.counts?`${d.counts.ipsec-d.counts.ipsec_down}/${d.counts.ipsec}`:'-',v:d=>d.counts?.ipsec||0},
      {h:'Tunnels down',f:d=>d.counts?`<span class="${d.counts.ipsec_down?'bad':''}">${d.counts.ipsec_down}</span>`:'-',v:d=>d.counts?.ipsec_down||0},
      {h:'SD-WAN dead',f:d=>d.counts?`<span class="${d.counts.sla_dead?'bad':''}">${d.counts.sla_dead}</span>`:'-',v:d=>d.counts?.sla_dead||0},
      {h:'Error',f:d=>`<span class="bad">${esc(d.error||'')}</span>`}],devs,{empty:'No firewall poll since NetDash started. Click Poll firewalls now.'})}

  function keep(r){if(r.level==='cmd'&&!f.cmd)return false;
    if(f.lvl==='cycle'&&r.level!=='cycle')return false;
    if(f.lvl==='problems'&&!['error','warn'].includes(r.level))return false;
    if(f.lvl==='ok'&&!['ok','error','warn'].includes(r.level))return false;
    const q=f.q.trim().toLowerCase();return !q||`${r.host||''} ${r.ip||''} ${r.msg}`.toLowerCase().includes(q)}
  function drawLog(){const box=$('#plog');if(!box)return;const rows=LOG.filter(keep);
    box.innerHTML=rows.length?rows.map(r=>`<div class="r ${r.level}"><span class="t">${esc(r.at)}</span><span class="lv ${r.level}">${r.level==='cmd'?'cmd':esc(r.level)}</span><span class="h" title="${esc(r.ip||'')}">${esc(r.host||'')}</span><span class="m">${esc(r.msg)}</span></div>`).join('')
      :'<div class="empty">No log entries match. The log fills as the poller runs.</div>';
    if(f.follow)box.scrollTop=box.scrollHeight}
  function drawStatus(s,sf){
    const devs=Object.entries(s.devices||{}).map(([ip,d])=>({ip,...d})).sort((a,b)=>a.ok-b.ok||a.host.localeCompare(b.host));
    const ok=devs.filter(d=>d.ok).length,bad=devs.length-ok,anyRun=!!(s.running||(sf&&sf.running));
    $('#pstate').innerHTML=s.running?'<span class="warn">polling now</span>':s.paused?'<span class="warn">polling stopped</span>':!s.configured?'<span class="bad">no SSH credentials</span>':s.last_end?`<span class="ok">live</span> as ${esc(s.user||'')}`:'waiting for first poll';
    $('#pnow').disabled=!s.configured||s.running;
    const sk=$('#pskip');if(sk)sk.innerHTML=s.skipped?esc(s.skipped)+'<br>':'';
    const pb=$('#ppause');if(pb){pb.hidden=/Android/i.test(navigator.userAgent);pb.disabled=false;
      const showResume=!!s.paused&&!anyRun;pb.dataset.paused=showResume?'1':'0';
      pb.textContent=showResume?'▶ Resume polling':'⏹ Stop polling';
      pb.style.borderColor=showResume?'var(--ok)':'var(--bad)';pb.style.color=showResume?'var(--ok)':'var(--bad)'}
    const st=$('#pstop');if(st){st.hidden=!anyRun;if(!anyRun){st.disabled=false;st.textContent='Abort cycle'}}
    $('#pk').innerHTML=kpis(s,devs,'Switches');
    const failed=devs.filter(d=>!d.ok&&!d.stopped).map(d=>d.ip),rb=$('#precheck');
    if(rb){rb.hidden=!failed.length;rb.disabled=s.running;rb.textContent=`Recheck failed (${failed.length})`;rb.dataset.ips=JSON.stringify(failed)}
    $('#pdev').innerHTML=table([okCell,
      {h:'Switch',f:d=>devLink(d.ip),v:d=>d.host},{h:'IP',k:'ip',cls:'mono'},{h:'Login',f:d=>`<span style="white-space:nowrap">${esc(d.login||'-')}</span>`,v:d=>d.login||''},
      {h:'Time',f:d=>d.secs!=null?d.secs+'s':'-',v:d=>d.secs||0},
      {h:'LLDP',f:d=>d.counts?.lldp??'-',v:d=>d.counts?.lldp||0},{h:'Trunks',f:d=>d.counts?.trunks??'-',v:d=>d.counts?.trunks||0},
      {h:'OSPF',f:d=>d.counts?.ospf??'-',v:d=>d.counts?.ospf||0},{h:'VRRP',f:d=>d.counts?.vrrp??'-',v:d=>d.counts?.vrrp||0},
      {h:'SFP',f:d=>d.counts?.sfp??'-',v:d=>d.counts?.sfp||0},
      {h:'LOW/LOS',f:d=>d.counts?`<span class="${d.counts.sfp_bad?'bad':''}">${d.counts.sfp_bad}</span>`:'-',v:d=>d.counts?.sfp_bad||0},
      {h:'Error',f:d=>`<span class="bad">${esc(d.error||'')}</span>`},
      {h:'',f:d=>d.ok?'':`<button data-recheck="${esc(d.ip)}" ${s.running?'disabled':''} style="padding:3px 10px;font-size:12px">Recheck</button>`}],devs,{empty:'No poll has finished since NetDash started. Click Poll now.'})}
  async function tick(delay){clearTimeout(POLL_TIMER);POLL_TIMER=setTimeout(async()=>{
    if(!location.hash.startsWith('#polling'))return;
    try{const [s,rows,sf]=await Promise.all([api('/api/poll'),api('/api/poll/log?since='+POLL_SINCE),api('/api/fw-poll').catch(()=>null)]);
      if(rows.length){LOG.push(...rows);POLL_SINCE=rows[rows.length-1].id;if(LOG.length>3000)LOG.splice(0,LOG.length-3000);drawLog()}
      drawStatus(s,sf);drawFw(sf);tick(s.running||sf?.running?3000:15000)}catch(e){tick(15000)}},delay)}
  await loadDevices();
  drawAccounts();
  api('/api/state').then(x=>{const e=$('#pbk'),b=x.backup;if(e)e.textContent=b?`Database backup: ${b.file}, ${(b.size/1048576).toFixed(1)} MB, taken ${b.at} · ${b.count} daily copies kept in ${b.dir}`:'Database backup: none yet. One is taken every day.'}).catch(()=>{});
  const [s,rows,sf]=await Promise.all([api('/api/poll'),api('/api/poll/log?limit=3000'),api('/api/fw-poll').catch(()=>null)]);
  LOG.push(...rows);POLL_SINCE=rows.length?rows[rows.length-1].id:0;drawStatus(s,sf);drawFw(sf);drawLog();tick(s.running||sf?.running?3000:15000);
}

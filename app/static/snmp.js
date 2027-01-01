// Device page > SNMP tab: what the switch's config backup says about SNMP access from this PC, and a live read-only
// test (system info and every interface with status, speed and counters). The community stays on the NetDash PC
// (set_snmp.py); the page only learns whether one is saved.
(()=>{const st=document.createElement('style');st.textContent='#snT:disabled{opacity:.45;cursor:not-allowed;filter:saturate(.4)}';document.head.appendChild(st)})();
const fmtBytes=n=>{if(n==null||isNaN(n))return'—';const u=['B','KB','MB','GB','TB','PB'];let i=0;n=+n;while(n>=1024&&i<u.length-1){n/=1024;i++}return (i?n.toFixed(1):n)+' '+u[i]};
const fmtSpeed=m=>!m?'—':m>=1000?(m/1000)+'G':m+'M';

async function devSnmp(ip){
  const box=$('#dvSnmp');if(!box)return;
  let C;try{C=await api('/api/snmp/check?ip='+encodeURIComponent(ip))}catch(e){box.innerHTML=`<div class="empty"><span class="bad">${esc(e.message)}</span></div>`;return}
  if(!document.body.contains(box))return;
  const S=C.settings,R=C.readiness,yes=(b,t='yes',f='no')=>b?`<span class="ok">${t}</span>`:`<span class="bad">${f}</span>`;
  const cfg=!R?`<p class="muted">No config backup for this device, so NetDash cannot tell how SNMP is set up on it. A test will still show whether it answers.</p>`
    :`<dl class="meta" style="margin-top:4px">
        <div><dt>SNMP agent</dt><dd>${R.agent==='enable'?'<span class="ok">enabled</span>':`<span class="bad">${esc(R.agent)}</span>`}</dd></div>
        <div><dt>Communities</dt><dd>${R.communities.length||'<span class="bad">none</span>'}${R.v3_users?` <span class="muted">· ${R.v3_users} SNMPv3 user(s)</span>`:''}</dd></div>
        <div><dt>This PC</dt><dd class="mono">${esc(C.pc_ip||'?')}</dd></div>
        <div><dt>Interfaces allowing SNMP</dt><dd>${R.interfaces.filter(i=>i.snmp_allowed).map(i=>esc(i.name)).join(', ')||'<span class="bad">none</span>'}</dd></div></dl>
      ${R.communities.length?table([{h:'Community',f:c=>`#${c._i+1} <span class="muted">(name not shown)</span>`},{h:'Status',f:c=>yes(c.status==='enable',c.status,c.status)},
        {h:'v2c queries',f:c=>yes(c.v2c==='enable',c.v2c,c.v2c)},{h:'v1 queries',f:c=>esc(c.v1)},
        {h:'Allowed managers',f:c=>c.hosts.length?c.hosts.map(h=>`${esc(h.net)}${h.type!=='any'?` <span class="muted">(${esc(h.type)})</span>`:''}`).join('<br>'):'<span class="muted">any (no host list)</span>',cls:'mono'},
        {h:'This PC allowed',f:c=>c.this_pc_allowed==null?'<span class="muted">?</span>':yes(c.this_pc_allowed)}],R.communities.map((c,i)=>({...c,_i:i}))):''}
      ${R.problems.length?`<div class="ev-flap" style="margin-top:12px"><b>Why SNMP from NetDash would not work yet</b><ul style="margin:6px 0 0 18px;padding:0">${R.problems.map(p=>`<li>${esc(p)}</li>`).join('')}</ul></div>`
        :'<p class="ok" style="margin:12px 0 0">The config allows SNMP v2c queries from this PC.</p>'}
      <p class="muted" style="font-size:12.5px;margin:8px 0 0">From the config backup taken ${esc(C.backup_at||'?')}.</p>`;
  box.innerHTML=`<div class="bar" style="margin-bottom:6px"><h3 style="margin:0">SNMP access</h3><div class="grow"></div>
      ${S.configured?`<span class="muted">Community saved on the NetDash PC (v${esc(S.version)})</span>`:'<span class="warn">No community saved yet</span>'}
      <button class="primary" id="snT" ${S.configured?'':'disabled title="Save the community first: python set_snmp.py"'}>Test SNMP now</button></div>
    ${S.configured?'':`<p class="muted" style="margin:0 0 10px">Save the community on the NetDash PC the same way as the SSH login: run <code>python set_snmp.py</code> in the NetDash folder. It is typed at a hidden prompt and never shown in the page.</p>`}
    ${cfg}<div id="snR" style="margin-top:14px"></div>`;
  const b=$('#snT');if(b)b.onclick=async()=>{b.disabled=true;b.textContent='Testing…';const out=$('#snR');out.innerHTML='<p class="muted">Asking the switch over SNMP…</p>';
    let T;try{T=await api('/api/snmp/test?ip='+encodeURIComponent(ip))}catch(e){out.innerHTML=`<p class="bad">${esc(e.message)}</p>`;b.disabled=false;b.textContent='Test SNMP now';return}
    if(!document.body.contains(out))return;b.disabled=false;b.textContent='Test again';snmpResult(out,T.probe)};
}

function snmpResult(out,P){
  if(!P.ok){out.innerHTML=`<div class="ev-flap"><b class="bad">No SNMP answer</b> <span class="muted">(${P.took_ms} ms)</span><p style="margin:6px 0 0">${esc(P.error)}</p>${P.hint?`<p class="muted" style="margin:6px 0 0;font-size:12.5px">${esc(P.hint)}</p>`:''}</div>`;return}
  const s=P.system,I=P.interfaces,up=I.filter(i=>i.oper==='up').length;
  out.innerHTML=`<p style="margin:0 0 8px"><span class="ok">SNMP works.</span> <b>${esc(s.name)}</b> answered in ${P.took_ms} ms · up ${esc(s.uptime)} · ${I.length} interfaces, ${up} up · ${esc(I[0]?I[0].counters:'')} counters</p>
    <p class="muted" style="font-size:12.5px;margin:0 0 10px">${esc(s.descr)}${s.location?` · ${esc(s.location)}`:''}</p>
    ${table([{h:'#',k:'index',v:r=>r.index},{h:'Interface',k:'name',cls:'mono'},{h:'Alias',k:'alias'},
      {h:'Admin',f:r=>esc(r.admin)},{h:'Oper',f:r=>`<span class="${r.oper==='up'?'ok':'muted'}">${esc(r.oper)}</span>`,v:r=>r.oper},
      {h:'Speed',f:r=>fmtSpeed(r.speed_mbps),v:r=>r.speed_mbps},
      {h:'In (total)',f:r=>fmtBytes(r.in_octets),v:r=>r.in_octets||0},{h:'Out (total)',f:r=>fmtBytes(r.out_octets),v:r=>r.out_octets||0},
      {h:'In err',f:r=>r.in_errors?`<span class="warn">${r.in_errors}</span>`:(r.in_errors??'—'),v:r=>r.in_errors||0},
      {h:'Out err',f:r=>r.out_errors?`<span class="warn">${r.out_errors}</span>`:(r.out_errors??'—'),v:r=>r.out_errors||0},
      {h:'In disc',k:'in_discards'},{h:'Out disc',k:'out_discards'}],I)}
    <p class="muted" style="font-size:12.5px">Byte and error counts are totals since the switch last started. Per-port traffic over time needs these counters read every few minutes and stored, the next step once SNMP answers.</p>`;
  const q=$('#tabQ');if(q&&q.value)q.dispatchEvent(new Event('input'))}

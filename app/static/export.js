/* ---------- export: download the site's data as one JSON file ---------- */
(()=>{const css=`
.xp-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:10px;margin:0 0 16px}
.xp-card{display:grid;grid-template-columns:auto 1fr;gap:4px 10px;align-items:start;border:1px solid var(--line);border-radius:10px;padding:12px 14px;background:var(--panel);cursor:pointer;transition:border-color .15s,background .15s}
.xp-card:hover{border-color:color-mix(in srgb,var(--accent,#2f6fde) 50%,var(--line))}
.xp-card.on{border-color:var(--accent,#2f6fde);background:color-mix(in srgb,var(--accent,#2f6fde) 7%,var(--panel))}
.xp-card input{margin-top:3px}.xp-card b{font-size:14px}.xp-card small{grid-column:2;color:var(--muted);font-size:12.5px;line-height:1.45}
.xp-card em{grid-column:2;font-style:normal;font-size:12px;color:var(--muted);font-variant-numeric:tabular-nums}
.xp-card.warn.on{border-color:var(--warn);background:color-mix(in srgb,var(--warn) 8%,var(--panel))}
.xp-row{display:flex;gap:18px;flex-wrap:wrap;align-items:flex-start;margin:0 0 16px}
.xp-row h3{margin:0 0 8px;font-size:13px;color:var(--muted);text-transform:uppercase;letter-spacing:.5px}
.xp-seg{display:flex;gap:4px;flex-wrap:wrap}.xp-seg button.on{background:var(--accent,#2f6fde);color:#fff;border-color:transparent}
.xp-devs{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:2px 14px;max-height:260px;overflow:auto;border:1px solid var(--line);border-radius:8px;padding:8px 10px;margin-top:8px}
.xp-devs[hidden]{display:none}
.xp-devs label{display:flex;gap:7px;align-items:center;font-size:13px;padding:2px 0}.xp-devs label span{color:var(--muted);font-size:11.5px;margin-left:auto}
.xp-go{display:flex;gap:10px;align-items:center;flex-wrap:wrap;border-top:1px solid var(--line);padding-top:14px}
.xp-go code{font-size:12px;background:var(--panel2);border:1px solid var(--line);border-radius:6px;padding:5px 8px;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.xp-prev{width:100%;border-collapse:collapse;font-size:13px;margin-top:12px}.xp-prev td,.xp-prev th{padding:5px 8px;border-bottom:1px solid var(--line);text-align:left}
.xp-prev td:last-child,.xp-prev th:last-child{text-align:right;font-variant-numeric:tabular-nums}
`;const st=document.createElement('style');st.textContent=css;document.head.appendChild(st)})();

async function vExport(){
  await loadDevices();
  const I=await api('/api/export/info');
  const S=lsGet('nd-export',null)||{parts:I.parts.filter(p=>p.default).map(p=>p.key),scope:'all',pick:[],hours:168};
  const save=()=>lsSet('nd-export',S);
  const C=I.counts,cnt={devices:`${C.devices} devices`,records:`${C.records.toLocaleString()} records`,backups:`${C.backups} configs`,events:`${C.events} events recorded`};
  view.innerHTML=`<div class="bar"><h1 style="margin:0">Export data</h1></div>
  <p class="sub">Download what NetDash knows as one JSON file. The inventory, device tables and config backups use the same layout as the *_ai_context.json scans, so that part can be imported back.</p>
  <div class="xp-grid" id="xpParts">${I.parts.map(p=>`<label class="xp-card${p.key==='backups'?' warn':''}${S.parts.includes(p.key)?' on':''}" data-k="${p.key}">
    <input type="checkbox" value="${p.key}" ${S.parts.includes(p.key)?'checked':''}><b>${esc(p.label)}</b><small>${esc(p.desc)}</small>${cnt[p.key]?`<em>${esc(cnt[p.key])}</em>`:''}</label>`).join('')}</div>
  <div class="panel"><div class="xp-row">
    <div style="flex:1;min-width:300px"><h3>Devices</h3><div class="xp-seg" id="xpScope">${[['all','All'],['switch','Switches'],['firewall','Firewalls'],['pick','Choose']].map(([k,t])=>`<button data-s="${k}" class="${S.scope===k?'on':''}">${t}</button>`).join('')}</div>
      <div class="xp-devs" id="xpDevs" ${S.scope==='pick'?'':'hidden'}>${I.devices.map(d=>`<label><input type="checkbox" value="${esc(d.ip)}" ${S.pick.includes(d.ip)?'checked':''}>${esc(d.host||d.ip)}<span>${esc(d.ip)}</span></label>`).join('')}</div></div>
    <div><h3>Events and history</h3><div class="xp-seg" id="xpHours">${[[24,'24 h'],[168,'7 days'],[720,'30 days'],[2160,'90 days'],[4320,'180 days']].map(([h,t])=>`<button data-h="${h}" class="${+S.hours===h?'on':''}">${t}</button>`).join('')}</div></div></div>
    <div class="xp-go"><button class="primary" id="xpGo">Download JSON</button><button id="xpPrev">Preview contents</button><button id="xpCopy" title="Copy the link: the same export from a script or another tool">Copy API link</button>
      <span class="muted" id="xpNote"></span></div><div id="xpOut"></div></div>`;
  const ips=()=>S.scope==='all'?[]:S.scope==='pick'?S.pick:I.devices.filter(d=>S.scope==='firewall'?d.role==='firewall':d.role!=='firewall').map(d=>d.ip);
  const url=()=>{const q=new URLSearchParams({parts:S.parts.join(','),hours:S.hours});const d=ips();if(d.length)q.set('devices',d.join(','));return '/api/export?'+q.toString()};
  const note=()=>{const d=ips(),n=S.scope==='all'?I.devices.length:d.length;
    $('#xpNote').textContent=!S.parts.length?'Pick at least one part.':S.scope==='pick'&&!d.length?'Pick at least one device.':`${S.parts.length} part${S.parts.length>1?'s':''}, ${n} device${n===1?'':'s'}${S.parts.includes('backups')?' · includes full configs':''}`;
    const ok=S.parts.length&&!(S.scope==='pick'&&!d.length);['#xpGo','#xpPrev','#xpCopy'].forEach(s=>$(s).disabled=!ok)};
  $('#xpParts').onchange=e=>{const c=e.target.closest('.xp-card');c.classList.toggle('on',e.target.checked);
    S.parts=[...$('#xpParts').querySelectorAll('input:checked')].map(i=>i.value);save();note()};
  $('#xpScope').onclick=e=>{const b=e.target.closest('button');if(!b)return;S.scope=b.dataset.s;save();$('#xpScope').querySelectorAll('button').forEach(x=>x.classList.toggle('on',x===b));$('#xpDevs').hidden=S.scope!=='pick';note()};
  $('#xpDevs').onchange=()=>{S.pick=[...$('#xpDevs').querySelectorAll('input:checked')].map(i=>i.value);save();note()};
  $('#xpHours').onclick=e=>{const b=e.target.closest('button');if(!b)return;S.hours=+b.dataset.h;save();$('#xpHours').querySelectorAll('button').forEach(x=>x.classList.toggle('on',x===b))};
  $('#xpGo').onclick=()=>{const a=document.createElement('a');a.href=url();a.download='';document.body.appendChild(a);a.click();a.remove();toast('Export started')};
  $('#xpCopy').onclick=async()=>{const u=location.origin+url();try{await navigator.clipboard.writeText(u);toast('Link copied')}catch(e){$('#xpOut').innerHTML=`<p><code>${esc(u)}</code></p>`}};
  $('#xpPrev').onclick=async()=>{const b=$('#xpPrev');b.disabled=true;$('#xpOut').innerHTML='<p class="muted">Building…</p>';
    try{const r=await fetch(url()),txt=await r.text(),doc=JSON.parse(txt);
      const size=n=>n>1048576?(n/1048576).toFixed(1)+' MB':n>1024?Math.round(n/1024)+' KB':n+' B';
      const rows=Object.entries(doc).filter(([k])=>!['scan_name','exported_at','parts','filter'].includes(k)).map(([k,v])=>{
        const n=Array.isArray(v)?v.length:v&&typeof v==='object'?(v.nodes?`${v.nodes.length} nodes, ${v.links.length} links`:v.links?`${v.links.length} links`:Object.keys(v).length+' fields'):'';
        return `<tr><td class="mono">${esc(k)}</td><td>${esc(String(n))}${Array.isArray(v)?' items':''}</td><td>${size(JSON.stringify(v).length)}</td></tr>`}).join('');
      $('#xpOut').innerHTML=`<table class="xp-prev"><thead><tr><th>Key in the file</th><th>Contents</th><th>Size</th></tr></thead><tbody>${rows}</tbody>
        <tfoot><tr><th>Total</th><th></th><th>${size(txt.length)}</th></tr></tfoot></table>`}
    catch(e){$('#xpOut').innerHTML=`<p class="bad">${esc(e.message)}</p>`}b.disabled=false;note()};
  note();
}

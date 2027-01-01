/* ---------- History: per-link optics timeline (cuts) and Reports: health report view / PDF ---------- */
(()=>{const st=document.createElement('style');st.textContent=`
.hl-range{display:inline-flex;border:1px solid var(--line);border-radius:8px;overflow:hidden}
.hl-range button{border:0;border-radius:0;background:var(--panel);padding:6px 12px}.hl-range button.on{background:var(--accent-soft);color:var(--accent);font-weight:600}
.hlink{border:1px solid var(--line);border-radius:10px;background:var(--panel);padding:12px 14px;margin-bottom:10px}
.hlink.dark{border-color:color-mix(in srgb,var(--bad) 55%,var(--line))}
.hlink h3{margin:0;font-size:14px;display:flex;gap:8px;align-items:baseline;flex-wrap:wrap}.hlink h3 .mono{font-size:12px;color:var(--muted);font-weight:500}
.hbad{display:inline-block;border-radius:99px;padding:1px 9px;font-size:12px;font-weight:600}
.hbad.bad{background:color-mix(in srgb,var(--bad) 16%,transparent);color:var(--bad)}.hbad.warn{background:color-mix(in srgb,var(--warn) 16%,transparent);color:var(--warn)}.hbad.ok{background:color-mix(in srgb,var(--ok) 14%,transparent);color:var(--ok)}
.hrow{display:grid;grid-template-columns:136px 1fr;gap:10px;align-items:center;margin-top:6px;cursor:pointer}
.hrow .pl{font:12px var(--mono);color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.hbar{position:relative;height:14px;border-radius:4px;background:color-mix(in srgb,var(--line) 70%,transparent);overflow:hidden}
.hbar i{position:absolute;top:0;bottom:0}.hbar i.ok{background:var(--ok)}.hbar i.warn{background:var(--warn)}.hbar i.bad{background:color-mix(in srgb,var(--bad) 70%,var(--warn))}
.hbar i.dark{background:var(--bad)}.hbar i.na{background:color-mix(in srgb,var(--accent) 45%,transparent)}.hbar i.nodata{background:repeating-linear-gradient(135deg,transparent 0 4px,color-mix(in srgb,var(--muted) 35%,transparent) 4px 6px)}
.haxis{display:grid;grid-template-columns:136px 1fr;gap:10px;font-size:11px;color:var(--muted);margin-top:4px}.haxis div{display:flex;justify-content:space-between}
.hcuts{margin-top:10px}.hcuts table{font-size:12.5px}
.hchart{margin:6px 0 2px 146px}.hchart svg{width:100%;height:120px;display:block}
.hlg{display:flex;gap:14px;flex-wrap:wrap;font-size:12px;color:var(--muted);margin:8px 0 14px}.hlg span{display:inline-flex;gap:6px;align-items:center}.hlg i{width:14px;height:10px;border-radius:2px;display:inline-block}
.rep-cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,460px),1fr));gap:16px}.rep-cards .kpis{grid-template-columns:repeat(2,minmax(0,1fr))}
.rep-frame{width:100%;height:78vh;border:1px solid var(--line);border-radius:10px;background:#fff}
@media(max-width:800px){.hrow,.haxis{grid-template-columns:1fr}.hchart{margin-left:0}}
`;document.head.appendChild(st)})();

const H_LABEL={dark:'No light (cut)',bad:'Low Rx',warn:'High Rx',ok:'OK',na:'No reading',nodata:'No poll data'};
const hDur=m=>m<60?`${Math.round(m)} min`:m<1440?`${Math.floor(m/60)} h ${Math.round(m%60)} min`:`${Math.floor(m/1440)} d ${Math.floor(m%1440/60)} h`;
const hT=s=>new Date(s.replace(' ','T'));

async function vHistory(){
  let hours=+(sessionStorage.getItem('nd-hh')||24);
  view.innerHTML=`<div class="bar"><h1 style="margin:0">Link history</h1><span class="muted" id="hsince"></span><div class="grow"></div>
    <div class="hl-range" id="hrange">${[[24,'24 hours'],[168,'7 days'],[720,'30 days'],[2160,'90 days']].map(([h,t])=>`<button data-h="${h}" class="${h===hours?'on':''}">${t}</button>`).join('')}</div></div>
  <p class="sub">Every live poll (every 15 minutes) records each fibre's light level. A link member is as bad as its worse end. A cut starts at the first poll with no light and ends at the first poll with light again.</p>
  <div class="kpis" id="hk"></div>
  <div class="hlg">${['ok','warn','bad','dark','na','nodata'].map(k=>`<span><i class="hbar-k" style="background:${k==='nodata'?'repeating-linear-gradient(135deg,transparent 0 3px,var(--muted) 3px 5px)':`var(--${({ok:'ok',warn:'warn',bad:'warn',dark:'bad',na:'accent'})[k]})`}"></i>${H_LABEL[k]}</span>`).join('')}</div>
  <div id="hl"><div class="empty">Loading history</div></div>
  <div class="panel" id="hother"></div>`;
  $('#hrange').onclick=e=>{const b=e.target.closest('button');if(!b)return;sessionStorage.setItem('nd-hh',b.dataset.h);vHistory()};
  const D=await api('/api/history?hours='+hours);
  const t0=hT(D.from),t1=hT(D.to),span=t1-t0,pct=t=>Math.max(0,Math.min(100,(hT(t)-t0)/span*100));
  $('#hsince').textContent=D.recording_since?`Recording since ${D.recording_since}. Earlier cuts were not recorded.`:'No history yet';
  const cuts=D.links.reduce((n,l)=>n+l.cuts.length,0),darkNow=D.links.filter(l=>l.dark_now).length,down=D.links.reduce((n,l)=>n+l.down_min,0);
  $('#hk').innerHTML=`<div class="kpi"><b class="${darkNow?'bad':'ok'}">${darkNow}</b><span>links with a dark member now</span></div>
    <div class="kpi"><b class="${cuts?'warn':''}">${cuts}</b><span>member cuts in this range</span></div>
    <div class="kpi"><b>${hDur(down)}</b><span>total member downtime in range</span></div>
    <div class="kpi"><b>${D.links.length}</b><span>inter-switch links tracked</span></div>`;
  const tick=f=>{const d=new Date(t0.getTime()+span*f);return hours>48?d.toLocaleDateString([], {month:'short',day:'numeric'})+' '+d.toTimeString().slice(0,5):d.toTimeString().slice(0,5)};
  $('#hl').innerHTML=D.links.map((l,li)=>`<div class="hlink${l.dark_now?' dark':''}" data-i="${li}">
    <h3>${esc(l.a)} <span class="muted" style="font-weight:400">to</span> ${esc(l.b)} <span class="mono">${esc(l.trunk||'')}</span>
      ${l.dark_now?`<span class="hbad bad">${l.dark_now} dark now</span>`:`<span class="hbad ok">all members lit</span>`}
      ${l.cuts.length?`<span class="hbad warn">${l.cuts.length} cut${l.cuts.length>1?'s':''}, ${hDur(l.down_min)} down</span>`:''}</h3>
    ${l.members.map((m,mi)=>`<div class="hrow" data-m="${mi}" title="Click for the Rx graph">
      <span class="pl">${esc(m.a_port||'-')} / ${esc(m.b_port||'-')}${m.missing?' *':''}</span>
      <div class="hbar">${m.segs.map(([a,b,s])=>`<i class="${s}" style="left:${pct(a)}%;width:${Math.max(.15,pct(b)-pct(a))}%" title="${esc(H_LABEL[s])}: ${esc(a)} to ${esc(b)}"></i>`).join('')}</div></div><div class="hchart" id="hc-${li}-${mi}"></div>`).join('')}
    <div class="haxis"><span></span><div><span>${tick(0)}</span><span>${tick(.5)}</span><span>${tick(1)}</span></div></div>
    ${l.cuts.length?`<div class="hcuts"><table><thead><tr><th>Member</th><th>No light at</th><th>Light last seen</th><th>Cut detected</th><th>Restored</th><th>Down for</th></tr></thead><tbody>${l.cuts.map(c=>{
      const end=c.end?hT(c.end):t1,mins=(end-hT(c.start))/6e4;
      return `<tr><td class="mono">${esc(c.a_port||'-')} / ${esc(c.b_port||'-')}</td><td>${esc(c.ends.join(', '))}</td><td>${esc(c.last_light||'before recording')}</td>
        <td class="bad">${esc(c.start)}</td><td>${c.end?esc(c.end):'<span class="bad">still dark</span>'}</td><td>${c.last_light||c.end?hDur(mins):'at least '+hDur(mins)}</td></tr>`}).join('')}</tbody></table></div>`:''}
    </div>`).join('')||'<div class="empty">No links</div>';
  // click a member: Rx of both ends over the range
  $('#hl').onclick=e=>{const r=e.target.closest('.hrow');if(!r)return;const li=+r.closest('.hlink').dataset.i,mi=+r.dataset.m,box=$(`#hc-${li}-${mi}`);
    if(box.innerHTML){box.innerHTML='';return}const l=D.links[li],m=l.members[mi];box.innerHTML=rxChart(m,t0,t1,l)};
  $('#hother').innerHTML=`<h2>Other ports that changed state</h2><p class="sub">Ports not on an inventoried link (other sites, spares).</p>`+
    table([{h:'When',k:'at',cls:'mono'},{h:'Switch',k:'host'},{h:'Port',k:'port',cls:'mono'},{h:'Description',k:'description'},
      {h:'Change',f:r=>`${esc(H_LABEL[r.state_from]||r.state_from)} <span class="muted">to</span> <span class="${r.state_to==='dark'?'bad':r.state_to==='ok'?'ok':'warn'}">${esc(H_LABEL[r.state_to]||r.state_to)}</span>`},
      {h:'Rx',f:r=>r.rx==null?'-':(+r.rx).toFixed(2)+' dBm'}],D.other_events,{empty:'No state changes recorded in this range yet.'});
  if(MOTION())gsap.from('#hl .hbar i',{scaleX:0,transformOrigin:'left',duration:.5,stagger:{amount:.4},ease:'power2.out',clearProps:'transform'});
}
function rxChart(m,t0,t1,l){const W=600,H=110,P=26,span=t1-t0;
  const pts=[...m.rx.a,...m.rx.b].map(p=>p[1]).filter(v=>v!=null);if(!pts.length)return'<p class="muted" style="margin:4px 0">No Rx readings in this range.</p>';
  const lo=Math.min(-25,...pts),hi=Math.max(2,...pts),x=t=>P+(Math.max(0,Math.min(1,(hT(t)-t0)/span)))*(W-P-4),y=v=>4+(hi-v)/(hi-lo)*(H-20);
  const line=(arr,c)=>{const p=arr.filter(q=>q[1]!=null);return p.length?`<polyline fill="none" stroke="${c}" stroke-width="1.6" points="${p.map(q=>x(q[0]).toFixed(1)+','+y(q[1]).toFixed(1)).join(' ')}"/>`+p.map(q=>`<circle cx="${x(q[0]).toFixed(1)}" cy="${y(q[1]).toFixed(1)}" r="1.6" fill="${c}"><title>${esc(q[0])}  ${(+q[1]).toFixed(2)} dBm</title></circle>`).join(''):''};
  const grid=[0,-10,-20].filter(v=>v<=hi&&v>=lo).map(v=>`<line x1="${P}" x2="${W-4}" y1="${y(v)}" y2="${y(v)}" stroke="var(--line)"/><text x="2" y="${y(v)+3}" font-size="9" fill="var(--muted)">${v}</text>`).join('');
  return `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">${grid}${line(m.rx.a,'var(--accent)')}${line(m.rx.b,'var(--warn)')}</svg>
    <div class="hlg" style="margin:2px 0 8px"><span><i style="background:var(--accent)"></i>Rx at ${esc(l.a)} ${esc(m.a_port||'')}</span><span><i style="background:var(--warn)"></i>Rx at ${esc(l.b)} ${esc(m.b_port||'')}</span><span>dBm, a gap in a line means no light</span></div>`}

async function vReports(){
  let pv=sessionStorage.getItem('nd-rpv')||'network';
  view.innerHTML=`<div class="bar"><h1 style="margin:0">Reports</h1><span class="muted" id="rsince"></span></div>
  <p class="sub">Two reports from the latest poll. Each Download PDF also saves a copy in the reports folder.</p>
  <div class="rep-cards">
    <div class="panel rep-card"><div class="bar"><h2 style="margin:0">Network report</h2><div class="grow"></div>
      <a href="/api/report?kind=network" target="_blank" rel="noopener"><button>Open</button></a><button class="primary" data-pdf="network">Download PDF</button></div>
      <p class="sub" style="margin:4px 0 10px">VLANs allowed on one end of a trunk only, and OSPF problems: adjacencies not up, cost different each way.</p>
      <div class="kpis" id="rk-network"></div></div>
    <div class="panel rep-card"><div class="bar"><h2 style="margin:0">Fibre report</h2><div class="grow"></div>
      <a href="/api/report?kind=fiber" target="_blank" rel="noopener"><button>Open</button></a><button class="primary" data-pdf="fiber">Download PDF</button></div>
      <p class="sub" style="margin:4px 0 10px">Fibre with no light now, cuts recorded in the last 7 days (start, restore, duration), and other dark ports.</p>
      <div class="kpis" id="rk-fiber"></div></div>
  </div>
  <div class="panel"><h2>Saved reports</h2><div id="rsaved"></div></div>
  <div class="panel"><div class="bar"><h2 style="margin:0">Preview</h2><div class="grow"></div>
    <div class="hl-range" id="rpv"><button data-k="network">Network</button><button data-k="fiber">Fibre</button></div></div>
    <iframe class="rep-frame" id="rframe" title="Report preview"></iframe></div>`;
  const setPv=k=>{pv=k;sessionStorage.setItem('nd-rpv',k);$('#rframe').src='/api/report?kind='+k;
    document.querySelectorAll('#rpv button').forEach(b=>b.classList.toggle('on',b.dataset.k===k))};
  $('#rpv').onclick=e=>{const b=e.target.closest('button');if(b)setPv(b.dataset.k)};setPv(pv);
  const S=await api('/api/report/summary');
  $('#rsince').textContent=`Latest poll ${S.poll_at}, ${S.polled} of ${S.total} switches answered`;
  const k=(n,label,c)=>`<div class="kpi"><b class="${n?c:'ok'}">${n}</b><span>${label}</span></div>`;
  $('#rk-network').innerHTML=k(S.vlan,'trunks with VLANs on one end only','warn')+k(S.ospf_cost,'OSPF links with a different cost each way','warn')+
    k(S.ospf_down,'OSPF adjacencies not up','bad')+k(S.stp_blocked,'trunks blocked by spanning tree','warn');
  $('#rk-fiber').innerHTML=k(S.dark_members,'inter-switch link members with no light','bad')+k(S.dark_ports['Backbone uplinks']||0,'other backbone uplinks with no light','bad')+
    k(S.dark_ports['Links to other sites']||0,'links to other sites with no light','warn')+k(S.cuts_7d,`cuts recorded in 7 days (${S.cuts_open} still dark)`,'warn')+k(S.pc_down,'port-channels completely down','bad');
  // the list loads on its own: if another page was opened meanwhile there is nothing to fill
  const drawSaved=async()=>{const L=await api('/api/reports'),box=$('#rsaved');if(!box)return;box.innerHTML=table([{h:'Report',f:r=>`<a href="/reports/${encodeURIComponent(r.name)}" target="_blank" rel="noopener">${esc(r.name)}</a>`},
    {h:'Kind',f:r=>r.name.startsWith('fiber')?'Fibre':'Network'},{h:'Type',f:r=>r.name.endsWith('.pdf')?'PDF':'HTML'},{h:'Saved',k:'at'},{h:'Size',f:r=>`${Math.round(r.size/1024)} KB`,v:r=>r.size}],L,{empty:'No saved reports yet. Download a PDF to save one.'})};
  drawSaved();
  view.querySelectorAll('[data-pdf]').forEach(b=>b.onclick=async()=>{const kind=b.dataset.pdf;b.disabled=true;b.textContent='Preparing PDF…';
    try{const r=await fetch('/api/report.pdf?kind='+kind);if(!r.ok)throw new Error((await r.json().catch(()=>({}))).error||r.status);
      const blob=await r.blob(),name=(r.headers.get('Content-Disposition')||'').match(/filename="([^"]+)"/)?.[1]||kind+'-report.pdf';
      const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=name;document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),5000);
      toast('PDF saved: '+name);drawSaved()}catch(e){toast('PDF failed: '+e.message)}finally{b.disabled=false;b.textContent='Download PDF'}});
}

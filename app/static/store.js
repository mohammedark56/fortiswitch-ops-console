/* Store tab: part numbers installed in the network (device models + optics, from the polls) next to the
   operator's own stock (added here, saved in netdash.db table store_items). Server: store.py, /api/store.
   Charts: plain HTML bars (dataviz method: thin marks, 4px rounded data end, 2px gap, hover tooltip,
   legend for the 2-series chart, colours from the validated reference palette slots 1-2). */
async function vStore(){
  let D=null,editId=null,qItem='';
  const FK='nd-store-filters';
  let FL={kind:'',site:'',health:'',q:''};
  try{FL={...FL,...JSON.parse(sessionStorage.getItem(FK)||'{}')}}catch(e){}
  const css=`.st-root{--st-s1:#2a78d6;--st-s2:#eb6834;--st-track:#eef0f3}
@media (prefers-color-scheme:dark){:root:where(:not([data-theme="light"])) .st-root{--st-s1:#3987e5;--st-s2:#d95926;--st-track:#222831}}
:root[data-theme="dark"] .st-root{--st-s1:#3987e5;--st-s2:#d95926;--st-track:#222831}
.st-form{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:8px;align-items:end}
.st-form label,.st-filters label{display:flex;flex-direction:column;gap:4px;font-size:12px;color:var(--muted)}
.st-form input,.st-form select,.st-form textarea,.st-filters input,.st-filters select{padding:7px 9px;border:1px solid var(--line);border-radius:6px;background:var(--panel2);color:var(--text);font:inherit}
.st-form textarea{min-height:34px;resize:vertical}.st-form .wide{grid-column:span 2}
.st-btns{display:flex;gap:8px;margin-top:10px}.st-where{margin:0;padding-left:18px;font-size:12px;line-height:1.6}
.st-where li .muted{margin-left:6px}.st-num{font-variant-numeric:tabular-nums}
.st-tools{display:flex;gap:8px;align-items:center;margin:0 0 10px}.st-tools input{flex:1;max-width:320px;padding:7px 9px;border:1px solid var(--line);border-radius:6px;background:var(--panel2);color:var(--text)}
.st-err{color:var(--bad);font-size:13px;margin-top:8px;min-height:1em}
.st-filters{display:flex;flex-wrap:wrap;gap:10px;align-items:end;margin:0 0 12px}.st-filters .grow{flex:1;min-width:200px}
.st-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px;margin:0 0 12px}
.st-kpi{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.st-kpi b{display:block;font-size:26px;line-height:1.1;font-variant-numeric:tabular-nums;color:var(--text)}
.st-kpi span{font-size:12px;color:var(--muted)}.st-kpi .st-stat{display:inline-flex;align-items:center;gap:5px;font-size:12px;margin-top:2px}
.st-charts{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:12px;margin:0 0 12px}
.st-chart h3{margin:0 0 2px;font-size:14px}.st-chart .sub{margin:0 0 10px;font-size:12px}
.st-legend{display:flex;gap:14px;font-size:12px;color:var(--muted);margin:0 0 8px}.st-legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px;vertical-align:-1px}
.st-bars{display:flex;flex-direction:column;gap:6px}
.st-row{display:grid;grid-template-columns:minmax(90px,38%) 1fr auto;gap:8px;align-items:center;font-size:12px;cursor:pointer;border-radius:4px;padding:2px 4px}
.st-row:hover{background:var(--panel2)}.st-row.on{background:var(--accent-soft)}
.st-row .lb{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--text)}
.st-row .vl{font-variant-numeric:tabular-nums;color:var(--muted);text-align:right;min-width:52px}
.st-track{display:flex;flex-direction:column;gap:2px}
.st-bar{height:10px;border-radius:0 4px 4px 0;min-width:2px}.st-bar.z{min-width:0}
.st-tip{position:fixed;z-index:50;pointer-events:none;background:var(--panel);color:var(--text);border:1px solid var(--line);border-radius:8px;padding:7px 9px;font-size:12px;line-height:1.5;box-shadow:0 4px 14px rgba(0,0,0,.18);max-width:300px}
.st-tip i{display:inline-block;width:8px;height:8px;border-radius:2px;margin-right:5px}
.st-empty{color:var(--muted);font-size:13px;padding:8px 0}`;
  const st=document.getElementById('st-css');if(st)st.textContent=css;else{const s=document.createElement('style');s.id='st-css';s.textContent=css;document.head.appendChild(s)}

  view.innerHTML=`<div id="stRoot" class="st-root"><div class="bar"><h1 style="margin:0">Store</h1><span class="muted" id="stSum"></span></div>
  <p class="sub">Your stock next to what is installed in the network. Installed part numbers come from the switch and firewall polls (models and SFP / QSFP optics); the stock list is yours. Click a bar to filter.</p>
  <div class="st-filters">
    <label>Kind<select id="fKind"></select></label>
    <label>Site<select id="fSite"></select></label>
    <label>Optic health<select id="fHealth"><option value="">All</option><option value="ok">Light OK</option><option value="bad">LOW / LOS only</option></select></label>
    <label class="grow">Search<input id="fQ" placeholder="Part number, device, port, label..." autocomplete="off"></label>
    <button id="fClear">Clear filters</button>
  </div>
  <div class="st-kpis" id="stKpis"></div>
  <div class="st-charts">
    <div class="panel st-chart"><h3>Installed by site</h3><p class="sub muted">Units installed, filtered</p><div id="chSite"></div></div>
    <div class="panel st-chart"><h3>Optics by type</h3><p class="sub muted">SFP / QSFP modules by reported type</p><div id="chType"></div></div>
    <div class="panel st-chart"><h3>Top part numbers: installed vs in store</h3>
      <div class="st-legend"><span><i style="background:var(--st-s1)"></i>Installed</span><span><i style="background:var(--st-s2)"></i>In stock</span></div><div id="chTop"></div></div>
  </div>
  <div class="panel"${window.ND_CLOUD?' hidden':''}><h2 id="stFormH">Add to store</h2>
    <div class="st-form">
      <label>Part number *<input id="stPart" list="stParts" autocomplete="off" placeholder="e.g. WST-SFP+ER-I"></label>
      <label>Kind<select id="stKind"></select></label>
      <label class="wide">Description<input id="stDesc" placeholder="e.g. 10G ER SFP+ 40 km"></label>
      <label>Quantity<input id="stQty" type="number" min="0" value="1"></label>
      <label>Status<select id="stStatus"></select></label>
      <label>Location<input id="stLoc" placeholder="e.g. HQ IT store, shelf 2"></label>
      <label class="wide">Serial numbers<textarea id="stSer" placeholder="one per line or comma separated"></textarea></label>
      <label class="wide">Notes<textarea id="stNotes"></textarea></label>
    </div>
    <datalist id="stParts"></datalist>
    <div class="st-btns"><button class="primary" id="stSave">Add</button><button id="stCancel" hidden>Cancel edit</button></div>
    <div class="st-err" id="stErr"></div>
  </div>
  <div class="panel"><div class="bar"><h2 style="margin:0">In store</h2><div class="grow"></div><button id="stCsvItems">Export CSV</button></div>
    <div class="st-tools"><input id="stQItem" placeholder="Filter part, serial, location..."></div><div id="stItems"></div></div>
  <div class="panel"><div class="bar"><h2 style="margin:0">Installed in the network</h2><span class="muted" id="stInstN" style="margin-left:8px"></span><div class="grow"></div><button id="stCsvInst">Export CSV</button></div>
    <div id="stInst"></div></div>
  <div class="st-tip" id="stTip" hidden></div></div>`;

  const F={part:'#stPart',kind:'#stKind',description:'#stDesc',qty:'#stQty',status:'#stStatus',location:'#stLoc',serials:'#stSer',notes:'#stNotes'};
  const val=()=>Object.fromEntries(Object.entries(F).map(([k,s])=>[k,$(s).value]));
  const fill=it=>Object.entries(F).forEach(([k,s])=>{$(s).value=it?(it[k]??''):(k==='qty'?1:k==='status'?'In stock':k==='kind'?'SFP / optic':'')});
  const setEdit=it=>{editId=it?it.id:null;fill(it);$('#stSave').textContent=it?'Save changes':'Add';$('#stCancel').hidden=!it;
    $('#stFormH').textContent=it?`Edit item #${it.id}`:'Add to store';$('#stErr').textContent='';if(it)$('#stPart').focus()};
  const has=(o,q)=>!q||JSON.stringify(o).toLowerCase().includes(q.toLowerCase());
  const num=n=>`<span class="st-num">${n}</span>`;
  const fmt=n=>Number(n).toLocaleString();

  /* ---- filters: one state drives tiles, charts and the installed table ---- */
  const saveF=()=>{try{sessionStorage.setItem(FK,JSON.stringify(FL))}catch(e){}};
  const filtered=()=>{const q=FL.q.trim().toLowerCase();
    return D.installed.map(p=>{
      if(FL.kind&&p.kind!==FL.kind)return null;
      if(FL.health&&p.kind!=='SFP / optic')return null;
      const partHit=!q||`${p.part} ${p.description||''}`.toLowerCase().includes(q);
      const w=p.where.filter(x=>(!FL.site||x.site===FL.site)&&(!FL.health||(FL.health==='bad'?x.health==='bad':x.health!=='bad'))&&
        (partHit||`${x.host} ${x.ip} ${x.port} ${x.label||''}`.toLowerCase().includes(q)));
      return w.length?{...p,where:w,count:w.length}:null}).filter(Boolean)};

  /* ---- charts: horizontal bars, one row per category, hover tooltip, click = filter ---- */
  const bars=(el,rows,series,{onPick,picked,empty='Nothing to show with these filters'}={})=>{
    if(!rows.length){$(el).innerHTML=`<div class="st-empty">${empty}</div>`;return}
    const max=Math.max(1,...rows.flatMap(r=>r.v));
    $(el).innerHTML=`<div class="st-bars">${rows.map((r,i)=>`<div class="st-row${picked&&picked===r.key?' on':''}" data-i="${i}" role="button" tabindex="0" aria-label="${esc(r.label)}: ${r.v.map((v,j)=>`${series[j].name} ${v}`).join(', ')}">
      <span class="lb" title="${esc(r.label)}">${esc(r.label)}</span>
      <span class="st-track">${r.v.map((v,j)=>`<span class="st-bar${v?'':' z'}" style="width:${v/max*100}%;background:var(${series[j].c})"></span>`).join('')}</span>
      <span class="vl">${r.v.map(fmt).join(' / ')}</span></div>`).join('')}</div>`;
    const tip=$('#stTip');
    $(el).querySelectorAll('.st-row').forEach(row=>{const r=rows[row.dataset.i];
      row.onmousemove=e=>{tip.hidden=false;tip.innerHTML=`<b>${esc(r.label)}</b><br>${r.v.map((v,j)=>`<i style="background:var(${series[j].c})"></i>${series[j].name}: <b>${fmt(v)}</b>`).join('<br>')}${r.extra?`<br><span class="muted">${esc(r.extra)}</span>`:''}`;
        const x=Math.min(e.clientX+14,innerWidth-tip.offsetWidth-8),y=Math.min(e.clientY+14,innerHeight-tip.offsetHeight-8);tip.style.left=x+'px';tip.style.top=y+'px'};
      row.onmouseleave=()=>{tip.hidden=true};
      const pick=()=>{tip.hidden=true;onPick&&onPick(r.key)};row.onclick=pick;row.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();pick()}};
    })};
  const S1=[{name:'Installed',c:'--st-s1'}],S2=[{name:'Installed',c:'--st-s1'},{name:'In stock',c:'--st-s2'}];

  const drawDash=()=>{
    const P=filtered();
    const units=P.reduce((a,p)=>a+p.count,0);
    const stock=P.reduce((a,p)=>a+(p.in_stock||0),0);
    const weak=P.filter(p=>p.kind==='SFP / optic').reduce((a,p)=>a+p.where.filter(w=>w.health==='bad').length,0);
    const noSpare=P.filter(p=>!(p.in_stock>0)).length;
    const isOpt=p=>p.kind==='SFP / optic';
    const sfpInst=P.filter(isOpt).reduce((a,p)=>a+p.count,0);
    const sfpAll=D.installed.filter(isOpt).reduce((a,p)=>a+p.count,0);
    const shown=new Set(P.filter(isOpt).map(p=>p.part.toUpperCase())),anyF=FL.kind||FL.site||FL.health||FL.q;
    const sfpStock=D.items.filter(i=>i.status==='In stock'&&i.kind==='SFP / optic'&&(!anyF||shown.has(i.part.toUpperCase()))).reduce((a,i)=>a+i.qty,0);
    $('#stKpis').innerHTML=[
      [fmt(sfpInst+sfpStock),'SFP / optics in total',`<span class="st-stat muted">${fmt(sfpInst)} installed · ${fmt(sfpStock)} in stock${anyF&&sfpInst!==sfpAll?` · ${fmt(sfpAll)} installed overall`:''}</span>`],
      [fmt(P.length),'part numbers'],[fmt(units),'units installed'],[fmt(stock),'units in stock for these parts'],
      [fmt(noSpare),'part numbers with no spare in stock'],
      [fmt(weak),'optics with LOW / LOS light',weak?`<span class="st-stat bad">&#9888; check these ports</span>`:`<span class="st-stat ok">&#10003; all optics OK</span>`]
    ].map(([b,s,x])=>`<div class="st-kpi"><b>${b}</b><span>${s}</span>${x?'<br>'+x:''}</div>`).join('');
    // by site
    const bySite={};P.forEach(p=>p.where.forEach(w=>{bySite[w.site||'Unknown']=(bySite[w.site||'Unknown']||0)+1}));
    bars('#chSite',Object.entries(bySite).sort((a,b)=>b[1]-a[1]).map(([k,v])=>({key:k,label:k,v:[v]})),S1,
      {picked:FL.site,onPick:k=>setF('site',FL.site===k?'':k)});
    // optics by type (module description)
    const byType={};P.filter(p=>p.kind==='SFP / optic').forEach(p=>{const t=(p.description||'Unknown').replace(/^SFP\/SFP\+\s*/,'');byType[t]=(byType[t]||0)+p.count});
    bars('#chType',Object.entries(byType).sort((a,b)=>b[1]-a[1]).map(([k,v])=>({key:k,label:k,v:[v]})),S1,
      {picked:FL.q,empty:'No optics with these filters',onPick:k=>setF('q',FL.q===k?'':k)});
    // top parts installed vs stock
    const top=[...P].sort((a,b)=>b.count-a.count).slice(0,10);
    bars('#chTop',top.map(p=>({key:p.part,label:p.part,v:[p.count,p.in_stock||0],extra:`${p.kind}${p.description?' · '+p.description:''}`})),S2,
      {picked:FL.q,onPick:k=>setF('q',FL.q===k?'':k)});
    drawInst(P);
  };
  const setF=(k,v)=>{FL[k]=v;saveF();syncF();drawDash()};
  const syncF=()=>{$('#fKind').value=FL.kind;$('#fSite').value=FL.site;$('#fHealth').value=FL.health;if($('#fQ').value!==FL.q)$('#fQ').value=FL.q};

  const drawItems=()=>{
    const rows=D.items.filter(i=>has(i,qItem));
    $('#stItems').innerHTML=table([
      {h:'Part number',f:r=>`<span class="mono">${esc(r.part)}</span>`,v:r=>r.part},
      {h:'Kind',k:'kind'},{h:'Description',k:'description'},
      {h:'Qty',f:r=>num(r.qty),v:r=>String(r.qty).padStart(6,'0')},
      {h:'Status',f:r=>`<span class="pill ${r.status==='In stock'?'ok':r.status==='Faulty / RMA'?'bad':''}">${esc(r.status)}</span>`,v:r=>r.status},
      {h:'Location',k:'location'},
      {h:'Serials',f:r=>`<span class="mono" style="font-size:12px">${esc((r.serials||'').split(/[\n,]+/).map(s=>s.trim()).filter(Boolean).join(', '))}</span>`,v:r=>r.serials||''},
      {h:'Notes',k:'notes'},{h:'Updated',k:'updated_at'},
      {h:'',f:r=>window.ND_CLOUD?'':`<button data-ed="${r.id}">Edit</button> <button data-del="${r.id}">Delete</button>`}],
      rows,{empty:D.items.length?'No item matches the filter':'Nothing in store yet. Add your first item above.'});
  };
  const drawInst=P=>{
    $('#stInstN').textContent=`${P.length} of ${D.installed.length} part numbers`;
    $('#stInst').innerHTML=table([
      {h:'Part number',f:r=>`<span class="mono">${esc(r.part)}</span>`,v:r=>r.part},
      {h:'Kind',k:'kind'},{h:'Type',k:'description'},
      {h:'Installed',f:r=>num(r.count),v:r=>String(r.count).padStart(6,'0')},
      {h:'In store',f:r=>`${num(r.in_stock)}${r.reserved?` <span class="muted">+${r.reserved} reserved</span>`:''}${r.faulty?` <span class="bad">${r.faulty} faulty</span>`:''}${r.ordered?` <span class="muted">${r.ordered} ordered</span>`:''}`,
        v:r=>String(r.in_stock).padStart(6,'0')},
      {h:'Where',f:r=>`<details><summary>${r.where.length} location${r.where.length>1?'s':''}</summary><ul class="st-where">${
        r.where.map(w=>`<li>${esc(w.host||w.ip)}${w.port?` · ${esc(w.port)}`:''}${w.site?`<span class="muted">${esc(w.site)}</span>`:''}${w.label?`<span class="muted">${esc(w.label)}</span>`:''}${w.health==='bad'?' <span class="bad">&#9888; LOW/LOS</span>':''}</li>`).join('')}</ul></details>`},
      {h:'',f:r=>window.ND_CLOUD?'':`<button data-addpart="${esc(r.part)}" data-kind="${esc(r.kind)}" data-desc="${esc(r.description||'')}">Add stock</button>`}],
      P,{empty:'No part matches the filters'});
  };
  const drawAll=()=>{
    const stock=D.items.filter(i=>i.status==='In stock').reduce((a,i)=>a+i.qty,0);
    const inst=D.installed.reduce((a,p)=>a+p.count,0);
    $('#stSum').textContent=`${D.installed.length} part numbers installed (${fmt(inst)} units) · ${D.items.length} store lines, ${fmt(stock)} units in stock`;
    $('#stParts').innerHTML=[...new Set([...D.installed.map(p=>p.part),...D.items.map(i=>i.part)])].map(p=>`<option value="${esc(p)}">`).join('');
    const kinds=[...new Set(D.installed.map(p=>p.kind))].sort(),sites=[...new Set(D.installed.flatMap(p=>p.where.map(w=>w.site||'Unknown')))].sort();
    $('#fKind').innerHTML=`<option value="">All kinds</option>`+kinds.map(k=>`<option>${esc(k)}</option>`).join('');
    $('#fSite').innerHTML=`<option value="">All sites</option>`+sites.map(k=>`<option>${esc(k)}</option>`).join('');
    if(FL.kind&&!kinds.includes(FL.kind))FL.kind='';if(FL.site&&!sites.includes(FL.site))FL.site='';
    syncF();drawItems();drawDash();
  };
  const load=async()=>{D=await api('/api/store');
    if(!$('#stKind').options.length){$('#stKind').innerHTML=D.kinds.map(k=>`<option>${esc(k)}</option>`).join('');
      $('#stStatus').innerHTML=D.statuses.map(k=>`<option>${esc(k)}</option>`).join('');fill(null)}
    drawAll()};
  const csv=(name,head,rows)=>{const q=v=>`"${String(v??'').replace(/"/g,'""')}"`;
    const blob=new Blob(['﻿'+[head.map(q).join(','),...rows.map(r=>r.map(q).join(','))].join('\r\n')],{type:'text/csv'});
    const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)};

  $('#fKind').onchange=e=>setF('kind',e.target.value);
  $('#fSite').onchange=e=>setF('site',e.target.value);
  $('#fHealth').onchange=e=>setF('health',e.target.value);
  let qt=null;$('#fQ').oninput=e=>{clearTimeout(qt);qt=setTimeout(()=>setF('q',e.target.value),150)};
  $('#fClear').onclick=()=>{FL={kind:'',site:'',health:'',q:''};saveF();syncF();drawDash()};
  $('#stSave').onclick=async()=>{const b=$('#stSave');b.disabled=true;$('#stErr').textContent='';
    try{await api(editId?`/api/store/${editId}`:'/api/store',{method:editId?'PUT':'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(val())});
      setEdit(null);await load()}catch(e){$('#stErr').textContent=e.message}finally{b.disabled=false}};
  $('#stCancel').onclick=()=>setEdit(null);
  // part number typed or picked from the list -> fill Kind and Description: your own earlier store entry for that
  // part first (your wording), else what the network reports. A description you typed yourself is never replaced.
  let autoDesc='';
  const lookup=pn=>{const u=pn.trim().toUpperCase();if(!u||!D)return null;
    const mine=[...D.items].reverse().find(i=>i.part.toUpperCase()===u&&(i.description||i.kind));
    const inst=D.installed.find(x=>x.part.toUpperCase()===u);
    if(!mine&&!inst)return null;
    const typ=inst?((inst.description||'').replace(/^SFP\/SFP\+\s*/,'')||inst.part):'';
    return {kind:(mine&&mine.kind)||(inst&&inst.kind)||'',
      desc:(mine&&mine.description)||(inst?(inst.kind==='SFP / optic'?`${typ} optic`:`${inst.kind} ${inst.part}`):'')}};
  const autofill=()=>{if(editId)return;   // editing an existing item: keep its own kind / description
    const m=lookup($('#stPart').value);const d=$('#stDesc');
    if(!m){if(d.value===autoDesc){d.value='';autoDesc=''}return}
    if(m.kind&&[...$('#stKind').options].some(o=>o.value===m.kind))$('#stKind').value=m.kind;
    if(!d.value||d.value===autoDesc){d.value=m.desc;autoDesc=m.desc}};
  $('#stPart').addEventListener('input',autofill);$('#stPart').addEventListener('change',autofill);
  $('#stQItem').oninput=e=>{qItem=e.target.value;drawItems()};
  $('#stRoot').addEventListener('click',async e=>{   // on this page's own root: re-opening the tab must not stack handlers
    const ed=e.target.closest('[data-ed]'),del=e.target.closest('[data-del]'),ap=e.target.closest('[data-addpart]');
    if(ed){setEdit(D.items.find(i=>i.id==ed.dataset.ed));$('#stFormH').scrollIntoView({behavior:'smooth',block:'start'})}
    if(del){const it=D.items.find(i=>i.id==del.dataset.del);
      if(it&&confirm(`Delete ${it.qty} x ${it.part} (${it.status}) from the store list?`)){
        try{await api(`/api/store/${it.id}`,{method:'DELETE'});if(editId===it.id)setEdit(null);await load()}catch(err){alert(err.message)}}}
    if(ap){setEdit(null);$('#stPart').value=ap.dataset.addpart;$('#stKind').value=ap.dataset.kind;$('#stDesc').value=ap.dataset.desc;
      $('#stFormH').scrollIntoView({behavior:'smooth',block:'start'});$('#stQty').focus()}
  });
  $('#stCsvItems').onclick=()=>csv('store-items.csv',['Part number','Kind','Description','Qty','Status','Location','Serials','Notes','Added','Updated'],
    D.items.map(i=>[i.part,i.kind,i.description,i.qty,i.status,i.location,(i.serials||'').replace(/\s*\n\s*/g,', '),i.notes,i.added_at,i.updated_at]));
  $('#stCsvInst').onclick=()=>csv('installed-parts.csv',['Part number','Kind','Type','Site','Device','IP','Port','Port label','Light'],
    filtered().flatMap(p=>p.where.map(w=>[p.part,p.kind,p.description,w.site,w.host,w.ip,w.port,w.label||'',w.health==='bad'?'LOW/LOS':''])));
  await load();
}

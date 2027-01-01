/* Devices page: "Scan subnet" - auto-detect FortiSwitches (port 22 sweep + one SSH login each), like the
   FortiSwitch Operations Console. Server side: subnet_scan.py, /api/scan*. */
(function(){
const $=s=>document.querySelector(s);
const css=`#scanDlg{width:min(680px,94vw);border:1px solid var(--line);border-radius:12px;background:var(--panel);color:var(--text);padding:18px}
#scanDlg::backdrop{background:rgba(0,0,0,.45)}#scanDlg label{display:block;font-size:13px;color:var(--muted);margin:10px 0 4px}
#scanDlg input{width:100%;padding:8px 10px;border:1px solid var(--line);border-radius:6px;background:var(--panel2)}
.scan-prog{height:6px;border-radius:3px;background:var(--panel2);overflow:hidden;margin:12px 0 6px}.scan-prog i{display:block;height:100%;background:var(--accent);width:0;transition:width .3s}
.scan-log{height:220px;overflow:auto;font:12px/1.5 var(--mono);background:var(--panel2);border:1px solid var(--line);border-radius:6px;padding:8px;margin-top:8px}
.scan-log .warn{color:var(--warn)}.scan-log .bad{color:var(--bad)}.scan-log .ok{color:var(--ok)}
.scan-btns{display:flex;gap:8px;justify-content:flex-end;margin-top:12px}`;
const st=document.createElement('style');st.textContent=css;document.head.appendChild(st);
const dlg=document.createElement('dialog');dlg.id='scanDlg';
dlg.innerHTML=`<h2 style="margin:0 0 4px">Auto-detect switches in a subnet</h2>
<p class="muted" style="margin:0;font-size:13px">Sweeps SSH (port 22), then logs in once per host with the saved poll account and runs only <span class="mono">get system status</span>. New FortiSwitches are added and polled from then on; FortiGates and other hosts are listed, not added. A refused login is not retried.</p>
<label for="scanNets">Subnets or ranges (comma or space separated)</label><input id="scanNets" placeholder="192.0.2.0/24, 198.51.100.10-60" autocomplete="off">
<label for="scanSite">Site for the new switches (empty = guess from the hostname)</label><input id="scanSite" list="scanSites" autocomplete="off"><datalist id="scanSites"></datalist>
<div id="scanRun" hidden><div class="scan-prog"><i id="scanBar"></i></div><div class="muted" id="scanTxt" style="font-size:13px"></div><div class="scan-log" id="scanLog"></div></div>
<div class="scan-btns"><button id="scanClose">Close</button><button id="scanStop" hidden>Stop</button><button class="primary" id="scanGo">Scan &amp; add</button></div>`;
document.body.appendChild(dlg);
let timer=null,seen=0;
const show=s=>{
  const run=$('#scanRun');run.hidden=false;
  const pct=s.phase==='SSH probe'?50+(s.open?s.probed/s.open*50:50):(s.total?s.swept/s.total*50:0);
  $('#scanBar').style.width=(s.running?pct:100)+'%';
  $('#scanTxt').textContent=`${s.running?s.phase:s.phase==='stopped'?'Stopped':'Done'} · ${s.swept}/${s.total} swept · ${s.open} on SSH · ${s.probed} probed · ${(s.added||[]).length} added`+
    ((s.failed||[]).length?` · ${s.failed.length} failed`:'');
  const lg=$('#scanLog'),L=s.log||[],total=s.log_n??L.length,fresh=Math.min(Math.max(0,total-seen),L.length);   // lines not shown yet (the server keeps the last 400)
  if(fresh)L.slice(-fresh).forEach(l=>{const d=document.createElement('div');d.className=l.level;d.textContent=`${l.t}  ${l.msg}`;lg.appendChild(d)});
  seen=total;lg.scrollTop=lg.scrollHeight;
  $('#scanStop').hidden=!s.running;$('#scanGo').disabled=!!s.running;
};
const tick=async()=>{try{const s=await api('/api/scan');show(s);if(!s.running){clearInterval(timer);timer=null;if((s.added||[]).length){toast(`${s.added.length} switch(es) added`);if(location.hash.startsWith('#devices')||!location.hash)route()}}}catch(e){}};
window.openScan=async()=>{
  $('#scanSites').innerHTML=[...new Set((typeof DEV!=='undefined'?DEV:[]).map(d=>d.site).filter(Boolean))].sort().map(s=>`<option value="${esc(s)}">`).join('');
  dlg.showModal();
  try{const s=await api('/api/scan');if(s.subnets){$('#scanNets').value=s.subnets.join(', ');$('#scanSite').value=s.site||'';seen=0;$('#scanLog').innerHTML='';show(s);if(s.running&&!timer)timer=setInterval(tick,1500)}}catch(e){}
};
$('#scanGo').onclick=async()=>{
  try{$('#scanLog').innerHTML='';seen=0;const s=await api('/api/scan/start',{method:'POST',body:JSON.stringify({subnets:$('#scanNets').value,site:$('#scanSite').value})});
    show(s);if(!timer)timer=setInterval(tick,1500)}catch(e){toast(e.message)}};
$('#scanStop').onclick=()=>api('/api/scan/stop',{method:'POST'}).catch(e=>toast(e.message));
$('#scanClose').onclick=()=>dlg.close();
})();

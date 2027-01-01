/* ---------- Alerts page: which changes are sent, to which channels, and what was sent ---------- */
(()=>{const st=document.createElement('style');st.textContent=`
.al-grid{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:16px;align-items:start}
@media(max-width:1100px){.al-grid{grid-template-columns:1fr}}
.al-names{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:2px 14px}
.al-names label{display:flex;align-items:center;gap:8px;padding:3px 0;font-size:13.5px;cursor:pointer}
.al-ch{border:1px solid var(--line);border-radius:10px;padding:12px 14px;margin-bottom:12px;background:var(--panel2)}
.al-ch h3{margin:0 0 2px;font-size:14px;display:flex;gap:8px;align-items:center}
.al-ch p{margin:0 0 10px;font-size:12.5px;color:var(--muted)}
.al-ch .form{grid-template-columns:1fr 1fr}.al-ch input,.al-ch select{background:var(--panel);min-width:0}
.al-ch .bar{margin:10px 0 0}
.al-msg{white-space:pre-wrap;font:12px/1.5 var(--mono);max-width:720px}
`;document.head.appendChild(st)})();

async function vAlerts(){
  const A=await api('/api/alerts'),R=A.rules,C=A.channels;
  const pill=on=>on?'<span class="pill ok">set up</span>':'<span class="pill muted">not set up</span>';
  const any=C.telegram.set||C.webhook.set||C.email.set;
  view.innerHTML=`<div class="bar"><h1 style="margin:0">Alerts</h1><span id="alState" class="${any&&R.enabled?'ok':'muted'}">${!any?'no channel set up yet':R.enabled?'on':'paused'}</span><div class="grow"></div>
    <label class="tg"><input type="checkbox" id="alOn" ${R.enabled?'checked':''}> Send alerts</label><button class="primary" id="alTest" ${any?'':'disabled'}>Send a test message</button></div>
  <p class="sub">After every poll the changes ticked below go out as one message per channel. Many changes of one kind on one device become a single line, and the same item is not repeated while it keeps flapping.</p>
  <div class="al-grid">
    <div class="panel"><h2>What to send</h2><div class="al-names" id="alNames">${A.all_names.map(n=>`<label><input type="checkbox" value="${esc(n)}" ${R.names.includes(n)?'checked':''}>${esc(n)}</label>`).join('')}</div>
      <div class="bar" style="margin:14px 0 0"><label>Do not repeat the same item for <input id="alCool" type="number" min="0" max="1440" value="${R.cooldown_min}" style="width:76px"> minutes</label>
        <button id="alDef" title="Tick the events that take a site or a link down, and their recovery">Back to the defaults</button><span class="muted" id="alSaved"></span></div></div>
    <div class="panel"><h2>Where to send</h2>
      <div class="al-ch"><h3>Telegram ${pill(C.telegram.set)}</h3><p>Create a bot with @BotFather, add it to a chat or group, and enter the bot token and the chat id.</p>
        <form class="form" data-ch="telegram"><label>Bot token<input name="token" type="password" autocomplete="off" placeholder="${C.telegram.token?'stored ('+esc(C.telegram.token)+'), leave empty to keep':'123456:ABC…'}"></label>
          <label>Chat id<input name="chat_id" value="${esc(C.telegram.chat_id)}" placeholder="-1001234567890"></label>
          <div class="full bar"><button class="primary">Save</button>${C.telegram.set?'<button type="button" data-rm="telegram" class="danger">Remove</button>':''}</div></form></div>
      <div class="al-ch"><h3>Webhook ${pill(C.webhook.set)}${C.webhook.host?` <span class="muted mono" style="font-weight:400;font-size:12px">${esc(C.webhook.host)}</span>`:''}</h3><p>Microsoft Teams (a workflow "when a webhook request is received"), Slack, or any address that accepts a JSON POST.</p>
        <form class="form" data-ch="webhook"><label class="full">Webhook address<input name="url" type="password" autocomplete="off" placeholder="${C.webhook.set?'stored, leave empty to keep':'https://…'}"></label>
          <label>Format<select name="kind">${[['teams','Microsoft Teams'],['slack','Slack'],['generic','Plain JSON']].map(([k,t])=>`<option value="${k}" ${C.webhook.kind===k?'selected':''}>${t}</option>`).join('')}</select></label>
          <div class="full bar"><button class="primary">Save</button>${C.webhook.set?'<button type="button" data-rm="webhook" class="danger">Remove</button>':''}</div></form></div>
      <div class="al-ch"><h3>E-mail ${pill(C.email.set)}</h3><p>Sent through your mail server (SMTP). Several recipients: separate them with commas.</p>
        <form class="form" data-ch="email"><label>SMTP server<input name="host" value="${esc(C.email.host)}" placeholder="smtp.example.com"></label>
          <label>Port<input name="port" type="number" value="${esc(C.email.port)}"></label>
          <label>Security<select name="security">${[['starttls','STARTTLS (587)'],['ssl','SSL (465)'],['none','None (25)']].map(([k,t])=>`<option value="${k}" ${C.email.security===k?'selected':''}>${t}</option>`).join('')}</select></label>
          <label>User<input name="user" value="${esc(C.email.user)}" autocomplete="off"></label>
          <label>Password<input name="password" type="password" autocomplete="off" placeholder="${C.email.password?'stored, leave empty to keep':''}"></label>
          <label>From<input name="from" value="${esc(C.email.from)}" placeholder="netdash@example.com"></label>
          <label class="full">To<input name="to" value="${esc(C.email.to)}" placeholder="you@example.com, team@example.com"></label>
          <div class="full bar"><button class="primary">Save</button>${C.email.set?'<button type="button" data-rm="email" class="danger">Remove</button>':''}</div></form></div>
      <p class="muted" style="font-size:12.5px;margin:0">Tokens and passwords are kept in alerts.json in the NetDash folder, readable by your Windows account only, and are never shown again here.</p></div>
  </div>
  <div class="panel"><h2>Sent</h2>${table([{h:'When',k:'at',cls:'mono'},{h:'Channel',k:'channel'},
    {h:'Result',f:r=>r.ok?'<span class="ok">sent</span>':`<span class="bad">failed</span> <span class="muted">${esc(r.error||'')}</span>`,v:r=>r.ok},
    {h:'Message',f:r=>`<div class="al-msg">${esc(r.text)}</div>`}],A.log,{empty:'Nothing sent yet.'})}</div>`;
  const saved=t=>{const e=$('#alSaved');if(e){e.textContent=t;setTimeout(()=>{if(e.textContent===t)e.textContent=''},2500)}};
  const putRules=async()=>{try{await api('/api/alerts/rules',{method:'PUT',body:JSON.stringify({enabled:$('#alOn').checked,cooldown_min:+$('#alCool').value||0,
      names:[...$('#alNames').querySelectorAll('input:checked')].map(i=>i.value)})});saved('Saved');
      const s=$('#alState');s.textContent=!any?'no channel set up yet':$('#alOn').checked?'on':'paused';s.className=any&&$('#alOn').checked?'ok':'muted'}catch(e){toast(e.message)}};
  $('#alNames').onchange=putRules;$('#alOn').onchange=putRules;$('#alCool').onchange=putRules;
  $('#alDef').onclick=()=>{$('#alNames').querySelectorAll('input').forEach(i=>i.checked=A.default_names.includes(i.value));putRules()};
  view.querySelectorAll('form[data-ch]').forEach(f=>f.onsubmit=async e=>{e.preventDefault();
    try{await api('/api/alerts/channel',{method:'PUT',body:JSON.stringify({name:f.dataset.ch,...Object.fromEntries(new FormData(f))})});toast('Saved');route()}catch(err){toast(err.message)}});
  view.querySelectorAll('[data-rm]').forEach(b=>b.onclick=async()=>{if(!confirm('Remove this channel and its stored secret?'))return;
    try{await api('/api/alerts/channel',{method:'PUT',body:JSON.stringify({name:b.dataset.rm,remove:true})});toast('Removed');route()}catch(err){toast(err.message)}});
  $('#alTest').onclick=async e=>{const b=e.currentTarget;b.disabled=true;b.textContent='Sending…';
    try{const r=await api('/api/alerts/test',{method:'POST',body:'{}'});toast(r.results.map(x=>`${x.channel}: ${x.ok?'sent':'failed'}`).join(' · '));route()}
    catch(err){toast(err.message);b.disabled=false;b.textContent='Send a test message'}};
}

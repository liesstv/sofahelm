'use strict';
const el = id => document.getElementById(id);
let challenge = location.hash.slice(1);
history.replaceState(null, '', '/');
let room = el('room').value, state, events, lease, refreshID = 0, qrTimer, editTimer;
const notice = text => el('notice').textContent = text;
function hideCode() {
  clearTimeout(qrTimer);
  el('local').removeAttribute('href');
  if (el('qr').src) URL.revokeObjectURL(el('qr').src);
  el('qr').removeAttribute('src');
  el('qr').hidden = el('hint').hidden = true;
}
function resetEdit() {
  clearTimeout(editTimer);
  lease = null;
  el('phrase').value = '';
  el('entry').hidden = true;
}
function signedOut() {
  events?.close();
  events = null;
  resetEdit();
  hideCode();
  el('display').textContent = '';
  el('controls').hidden = el('logout').hidden = true;
  el('sign').hidden = false;
}
async function api(action, fields = {}) {
  const response = await fetch('/api', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body:JSON.stringify({action,room,revision:state?.revision,...fields})
  });
  if (response.status === 401) signedOut();
  if (!response.ok) throw new Error(String(response.status));
  return action === 'qr' ? {image:await response.blob(),code:response.headers.get('X-Local-Handoff')} : response.json();
}
function problem(err) {
  notice({'409':'This field changed or the code expired. Request a new code.',
          '403':'Code invalid or expired.', '401':'Sign in with the temporary login.'}[err.message]
          || 'Connection lost. Check the simulator.');
}
async function refresh() {
  const seq = ++refreshID;
  const rooms = await api('rooms');
  if (seq !== refreshID) return;
  const next = rooms[room];
  if (next?.revision !== state?.revision) hideCode();
  state = next;
  if (lease && state?.revision !== lease.revision) {
    resetEdit();
    notice('Search closed or updated.');
  }
  el('controls').hidden = !!lease;
  el('panel').hidden = !state;
  el('enroll').hidden = !!state;
  el('display').textContent = '';
  el('show').hidden = true;
  if (!state) return;
  el('app').textContent = state.app[0].toUpperCase()+state.app.slice(1);
  el('app').parentElement.dataset.app = state.app;
  if (state.app === 'search' && !lease) {
    try {
      const text = await api('display');
      if (seq !== refreshID) return;
      el('display').textContent = text;
      el('show').hidden = false;
    } catch (err) {
      if (err.message !== '403') throw err;
    }
  }
}
async function start() {
  await api('rooms');
  el('sign').hidden = true;
  el('logout').hidden = false;
  notice('');
  if (challenge) {
    const key = challenge;
    challenge = '';
    try {
      lease = await api('scan',{key});
      room = el('room').value = lease.room;
      el('target').textContent = el('room').selectedOptions[0].text + ' · Search';
      el('entry').hidden = false;
      el('phrase').focus();
      editTimer = setTimeout(() => {
        resetEdit();notice('Editor expired. Scan a new code.');refresh().catch(problem);
      },120000);
    } catch (err) { problem(err); }
  }
  events?.close();
  events = new EventSource('/events');
  events.onmessage = () => refresh().catch(problem);
  events.onerror = () => {
    resetEdit();hideCode();notice('Reconnecting…');refresh().catch(problem);
  };
  await refresh();
}
function bind(id,fn,event='click') {
  el(id).addEventListener(event, async e => {
    e.preventDefault();
    notice('');
    try { await fn(); } catch (err) { problem(err); }
  });
}
bind('sign',async () => {
  const key = el('password').value;
  el('password').value = '';
  await api('login',{key});await start();
},'submit');
bind('logout',async () => {await api('logout');signedOut();});
bind('room',async () => {
  room = el('room').value;
  hideCode();state = null;el('panel').hidden = true;el('code').value = '';
  await refresh();
},'change');
bind('enroll',async () => {
  const key = el('code').value;
  el('code').value = '';
  await api('pair',{key});await refresh();
},'submit');
for (const op of ['home','photos','search']) bind(op,async () => {
  await api(op);await refresh();
});
bind('show',async () => {
  const target=room, revision=state.revision;
  const {image,code} = await api('qr');
  if (target!==room || revision!==state?.revision) return;
  hideCode();
  el('local').href = '/#'+code;
  el('qr').src = URL.createObjectURL(image);
  el('qr').hidden = el('hint').hidden = false;
  qrTimer = setTimeout(hideCode,90000);
});
bind('cancel',async () => {resetEdit();await refresh();});
bind('entry',async () => {
  if (!lease) return;
  const key = lease.key, text = el('phrase').value;
  resetEdit();
  try {await api('send',{key,text});notice('Sent to TV.');}
  finally {await refresh();}
},'submit');
start().catch(problem);
// Camera links can reopen the current document with only a new fragment.
window.addEventListener('hashchange', () => {
  if (!location.hash) return;
  challenge = location.hash.slice(1);
  history.replaceState(null, '', '/');
  resetEdit();
  hideCode();
  start().catch(problem);
});

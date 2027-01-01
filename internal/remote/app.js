'use strict';
const el = id => document.getElementById(id);
const tvRoom = new URLSearchParams(location.search).get('tv');
const isTV = ['living','bedroom'].includes(tvRoom);
if (isTV) {
  document.body.classList.add('tv');
  el('room').value = tvRoom;
  el('room').parentElement.hidden = true;
  el('tools').hidden = false;
  el('roomname').textContent = el('room').selectedOptions[0].text;
  document.title = el('roomname').textContent + ' · SofaHelm TV';
}
let photos = [], index = 0, paused = false, slideshow, localHome = false;
let challenge = location.hash.slice(1);
history.replaceState(null, '', isTV ? '/?tv='+tvRoom : '/');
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
  discard();
  clearTimeout(editTimer);
  lease = null;
  el('phrase').value = '';
  el('entry').hidden = true;
}
function signedOut() {
  ++refreshID;
  state = null;
  clearPhotos();
  el('picture').removeAttribute('src');
  el('file').value = '';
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
    body:JSON.stringify({action,room,revision:state?.revision,generation:state?.generation,...fields})
  });
  if (response.status === 401) signedOut();
  if (!response.ok) throw new Error(String(response.status));
  return action === 'qr' ? {image:await response.blob(),code:response.headers.get('X-Local-Handoff')} : response.json();
}
function problem(err) {
  notice({'409':'This field changed or the code expired. Request a new code.',
          '429':'TV busy. Try again.', '503':'TV unavailable. Check its state before retrying.', '403':'Code invalid or expired.', '401':'Sign in with the temporary login.'}[err.message]
          || 'Connection lost. Check the simulator.');
}
async function refresh() {
  const seq = ++refreshID;
  const rooms = await api('rooms');
  if (seq !== refreshID) return;
  const next = rooms[room];
  if (next?.generation !== (lease?.generation ?? state?.generation) || !next?.online) {
    hideCode();
    if (lease) {resetEdit();notice('TV disconnected. Scan again.');}
  }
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
  for (const id of ['home','photos','search','left','right','select']) el(id).disabled = !state.online;
  if (!state.online) {
    el('app').textContent = 'Offline';
    el('intro').hidden = true;
    el('app').hidden = false;
    el('eyebrow').hidden = false;
    el('eyebrow').textContent = 'Waiting for TV';
    return;
  }
  el('eyebrow').textContent = 'SIMULATED DISPLAY';
  el('app').textContent = state.app[0].toUpperCase()+state.app.slice(1);
  el('app').parentElement.dataset.app = state.app;
  el('openTV').hidden = isTV;
  el('openTV').href = '/?tv='+room;
  el('arrows').hidden = isTV || state.app !== 'home';
  for (const [n,id] of ['photos','search'].entries())
    el(id).setAttribute('aria-current',String(n === state.focus));
  if (localHome) {
    el('sync').disabled = !navigator.onLine;
    return;
  }
  paintTV(state.app);
  if (state.app === 'search' && !lease) {
    try {
      const text = await api('display');
      if (seq !== refreshID || localHome) return;
      el('display').textContent = text;
      el('show').hidden = false;
    } catch (err) {
      if (err.message !== '403') throw err;
    }
  }
}
let startID=0;
async function start() {
  const seq=++startID;
  await api('rooms');
  if (seq!==startID) return;
  el('sign').hidden = true;
  el('logout').hidden = false;
  notice('');
  if (challenge) {
    const key = challenge;
    challenge = '';
    try {
      const grant = await api('scan',{key});
      if (seq!==startID) return;
      lease = grant;
      room = el('room').value = lease.room;
      el('target').textContent = el('room').selectedOptions[0].text + ' · Search';
      el('entry').hidden = false;
      el('phrase').focus();
      editTimer = setTimeout(() => {
        resetEdit();notice('Editor expired. Scan a new code.');refresh().catch(problem);
      },120000);
    } catch (err) {
      if (seq!==startID) return;
      problem(err);
    }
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
// Serialize gestures from this tab, but discard them after a room switch
// or a long stall. Never retry a failed control request.
let pending = Promise.resolve();
for (const op of ['home','photos','search','left','right','select']) bind(op,() => {
  const target = room, generation = state?.generation, expires = Date.now()+750;
  pending = pending.then(async () => {
    if (!state || room !== target || generation !== state.generation || Date.now() >= expires) return;
    try { await api(op,{expires}); }
    catch (err) {
      if (isTV && op==='home' && err instanceof TypeError) stopLocally();
      throw err;
    }
    await refresh();
  }).catch(problem);
  return pending;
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
  if (!lease || active) return;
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
  history.replaceState(null, '', isTV ? '/?tv='+tvRoom : '/');
  resetEdit();
  hideCode();
  start().catch(problem);
});

let active;
function releaseAudio(job) {
  clearTimeout(job.timer);
  if (job.node) job.node.port.onmessage = null;
  job.stream?.getTracks().forEach(t => t.stop());
  if (job.context.state !== 'closed') job.context.close().catch(()=>{});
}
function discard(message='') {
  const job = active;
  active = null;
  if (job) {
    releaseAudio(job);
    job.socket?.close();
  }
  el('voice').textContent = message;
  el('record').textContent = 'Start dictation';
  el('record').setAttribute('aria-pressed','false');
  el('abort').hidden = true;
  for (const id of ['record','send','phrase','lang','hold']) el(id).disabled = false;
}
function finish() {
  const job = active;
  if (!job || job.done) return;
  if (!job.recording) return discard('Recording cancelled.');
  job.done = true;
  releaseAudio(job);
  el('record').disabled = true;
  el('record').setAttribute('aria-pressed','false');
  el('voice').textContent = 'Mic off · Transcribing locally…';
  if (job.socket.readyState === WebSocket.OPEN) job.socket.send('finish');
  else discard('Connection lost.');
}
async function dictate(held) {
  if (active || !lease) return;
  if (!navigator.mediaDevices?.getUserMedia || !window.AudioWorkletNode)
    return discard('Microphone capture unavailable. Type instead.');
  let context;
  try { context = new AudioContext({sampleRate:16000}); }
  catch { return discard('Audio format unavailable. Type instead.'); }
  const job = active = {context,held};
  for (const id of ['send','phrase','lang']) el(id).disabled = true;
  el('abort').hidden = false;
  el('voice').textContent = 'Checking local speech…';
  el('record').textContent = 'Stop';
  try {
    await job.context.resume();
    await job.context.audioWorklet.addModule('/capture.js');
    if (active !== job) return;
    const ws = job.socket = new WebSocket(location.origin.replace(/^http/,'ws')+'/speech');
    ws.onopen = () => {
      if (active === job) ws.send(JSON.stringify({room,key:lease.key,lang:el('lang').value}));
    };
    ws.onclose = () => {
      if (active === job) discard('Speech connection closed. Type or retry.');
    };
    ws.onmessage = async e => {
      if (active !== job) return;
      const result = JSON.parse(e.data);
      if (result.status === 'final') {
        el('phrase').value = result.text;
        discard('Review your text before sending.');
        return;
      }
      if (result.status !== 'ready') {
        discard(({busy:'Local worker busy.',unavailable:'No local worker configured.',invalid:'Recording too short or field expired.'})[result.status] || 'Could not transcribe. Try again.');
        return;
      }
      el('voice').textContent = 'Waiting for microphone permission…';
      try {
        const stream = await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true}});
        if (active !== job) {stream.getTracks().forEach(t=>t.stop());return;}
        job.stream = stream;
        const node = job.node = new AudioWorkletNode(job.context,'pcm');
        node.port.onmessage = event => {
          if (active !== job || job.done) return;
          if (ws.readyState !== WebSocket.OPEN || ws.bufferedAmount > 16000) return discard('Audio interrupted.');
          ws.send(event.data);
        };
        stream.getAudioTracks()[0].onended = () => {
          if (active === job && !job.done) discard('Microphone disconnected.');
        };
        job.context.createMediaStreamSource(stream).connect(node).connect(job.context.destination);
        job.recording = true;
        el('record').setAttribute('aria-pressed','true');
        el('voice').textContent = '● Recording · Local Whisper · 20 seconds max';
        job.timer = setTimeout(finish,19500);
      } catch {
        if (active === job) discard('Microphone unavailable. Check permission or type.');
      }
    };
  } catch {
    if (active === job) discard('Audio setup failed. Type instead.');
  }
}
el('record').onclick = () => active ? finish() : dictate(false);
el('abort').onclick = () => discard('Recording discarded.');
el('hold').onpointerdown = e => {
  if (!e.isPrimary || active) return;
  el('hold').setPointerCapture(e.pointerId);
  dictate(true);
};
el('hold').onpointerup = () => {if (active?.held) finish();};
el('hold').onpointercancel = () => {if (active?.held) discard();};
el('hold').onlostpointercapture = () => {if (active?.held && !active.done) discard();};
window.addEventListener('pagehide', () => resetEdit());
document.addEventListener('visibilitychange', () => {
  if (document.hidden && active) discard('Recording discarded.');
});

function clearPhotos() {
  clearInterval(slideshow);
  slideshow = null;
  photos.forEach(url => URL.revokeObjectURL(url));
  photos = [];
  index = 0;
  el('picture').removeAttribute('src');
  el('picture').hidden = true;
}
function advance(delta) {
  if (!photos.length) return;
  index = (index+delta+photos.length)%photos.length;
  el('picture').src = photos[index];
}
function paintTV(app) {
  document.body.dataset.app = app;
  if (!isTV) return;
  const home = app === 'home';
  el('intro').hidden = el('guide').hidden = !home;
  el('eyebrow').hidden = el('app').hidden = home;
  el('summary').textContent = photos.length
    ? photos.length+' selected · Arrow keys to browse · Space to pause'
    : 'Choose photos above to start a private slideshow.';
  const viewing = app === 'photos' && photos.length > 0;
  el('picture').hidden = !viewing;
  if (!viewing) paused = false;
  el('picture').dataset.paused = String(paused);
  if (!viewing || paused) {
    clearInterval(slideshow);
    slideshow = null;
  } else if (!slideshow && photos.length > 1) {
    slideshow = setInterval(() => advance(1), 10000);
  }
}
el('file').onchange = () => {
  const files = Array.from(el('file').files).filter(file =>
    ['image/jpeg','image/webp','image/png'].includes(file.type));
  if (!files.length) return;
  clearPhotos();
  photos = files.map(file => URL.createObjectURL(file));
  advance(0);
  paintTV(localHome?'home':state.app);
};
function stopLocally() {
  localHome = true;
  hideCode();
  paintTV('home');
  el('display').textContent = '';
  el('offline').hidden = false;
  el('sync').disabled = !navigator.onLine;
  document.body.classList.add('local-home');
}
window.addEventListener('online', () => {if (localHome) refresh().catch(problem);});
window.addEventListener('offline', () => {el('sync').disabled = true;});
bind('sync',async () => {
  await api('home',{expires:Date.now()+750});
  localHome = false;
  document.body.classList.remove('local-home');
  el('offline').hidden = true;
  await refresh();
});
el('full').onclick = () => document.documentElement.requestFullscreen().catch(problem);
document.addEventListener('keydown', e => {
  if (!isTV || !state || lease || e.target.matches('input,select,textarea')) return;
  if (localHome) {
    e.preventDefault();
    if (e.key==='Enter') el('sync').click();
    return;
  }
  if (state.app==='photos' && ['ArrowRight','ArrowLeft',' '].includes(e.key)) {
    e.preventDefault();
    if (e.key===' ') { paused=!paused;paintTV('photos'); }
    else advance(e.key==='ArrowLeft'?-1:1);
    return;
  }
  let action = {Escape:'home',Backspace:'home',Home:'home'}[e.key];
  if (state.app === 'home')
    action ||= {ArrowLeft:'left',ArrowRight:'right',Enter:'select'}[e.key];
  else if (state.app === 'search' && e.key === 'Enter' && !el('show').hidden)
    action = 'show';
  if (!action) return;
  e.preventDefault();
  if (action==='home' && !navigator.onLine) return stopLocally();
  if (!e.repeat) el(action).click();
});

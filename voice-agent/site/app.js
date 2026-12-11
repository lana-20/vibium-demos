import { DRINKS, SIZES, DONE, LINES } from './lines.js';

const RATE = 16000;
const START_RMS = 0.015;
const END_SILENCE_MS = 700;
const MAX_UTTERANCE_MS = 10000;
const CONNECT_MS = 1200;

const bug = new URLSearchParams(location.search).get('bug') || '';
const $ = (id) => document.getElementById(id);
const mark = (ev) => state.marks.push({ ev, t: Math.round(performance.timeOrigin + performance.now()) });

const WRONG_SIZE = { small: 'large', medium: 'small', large: 'small' };

const state = window.juniper = {
  build: 'asr-worker', bug, ready: false, listening: false, speaking: false,
  items: [], orderState: 'open', pending: {}, turns: [], marks: [],
};

if (bug) {
  $('mode').textContent = `planted bug: ${bug}`;
  $('mode').classList.add('bug');
}

// Whisper runs in a worker. On the main thread each transcription stalls
// every ScriptProcessor on the page, including the one Vibium listens through.
const worker = new Worker('asr-worker.js', { type: 'module' });
const waiting = new Map();
let nextId = 0;
worker.onmessage = ({ data }) => {
  if (data.ready) {
    state.ready = true;
    setStatus('Ready. Press Start talking.');
  } else if (data.id === undefined) {
    setStatus(`Could not load the speech model: ${data.error}`);
  } else {
    const { resolve, reject } = waiting.get(data.id);
    waiting.delete(data.id);
    if (data.error) reject(new Error(data.error)); else resolve(data);
  }
};
const asr = (samples) => new Promise((resolve, reject) => {
  const id = nextId++;
  waiting.set(id, { resolve, reject });
  worker.postMessage({ id, samples }, [samples.buffer]);
});

const clipCache = new Map();
let outCtx, outAnalyser;
window.__out = () => outCtx;

async function clip(name) {
  if (!clipCache.has(name)) {
    clipCache.set(name, fetch(`clips/${name}.wav`)
      .then((r) => { if (!r.ok) throw new Error(`clip ${name}: ${r.status}`); return r.arrayBuffer(); })
      .then((b) => outCtx.decodeAudioData(b)));
  }
  return clipCache.get(name);
}

function setStatus(t) { $('status').textContent = t; }
const setMood = (m) => { document.body.dataset.state = m; };

function addLog(who, text, meta) {
  const li = document.createElement('li');
  li.className = who;
  li.dataset.testid = `${who}-line`;
  const t = document.createElement('span');
  t.className = 'text';
  t.textContent = text;
  li.append(t);
  if (meta) {
    const m = document.createElement('span');
    m.className = 'meta';
    m.textContent = meta;
    li.append(m);
  }
  $('log').append(li);
  li.scrollIntoView({ block: 'end', behavior: 'smooth' });
  return li;
}

function renderOrder() {
  const ul = $('items');
  ul.replaceChildren();
  if (!state.items.length) {
    const li = document.createElement('li');
    li.className = 'empty';
    li.textContent = 'Nothing yet';
    ul.append(li);
  }
  for (const it of state.items) {
    const li = document.createElement('li');
    li.textContent = `${it.size} ${it.drink}`;
    ul.append(li);
  }
  $('orderState').textContent = state.orderState;
  $('orderState').className = state.orderState;
}

async function speak(name) {
  const text = LINES[name];
  let played = name;
  if (bug === 'mismatch') {
    const m = name.match(/^confirm_(\w+)_(\w+)$/);
    if (m) played = `confirm_${WRONG_SIZE[m[1]]}_${m[2]}`;
  }
  const muted = bug === 'silent' && name !== 'greet';
  if (bug === 'slow') await new Promise((r) => setTimeout(r, 2500));
  const turn = { reply: name, replyText: text, played: muted ? null : played, at: performance.now() };
  state.turns.push(turn);
  addLog('agent', text);
  state.speaking = true;
  setStatus('Speaking…');
  setMood('speaking');
  try {
    const buf = await clip(played);
    if (outCtx.state !== 'running') await outCtx.resume();
    const src = outCtx.createBufferSource();
    src.buffer = buf;
    const gain = outCtx.createGain();
    gain.gain.value = muted ? 0 : 1;
    src.connect(gain);
    gain.connect(outAnalyser);
    outAnalyser.connect(outCtx.destination);
    mark(`play ${played}`);
    await new Promise((r) => { src.onended = r; src.start(); });
  } finally {
    state.speaking = false;
    setStatus(state.orderState === 'placed' ? 'Order placed.' : 'Listening…');
    setMood(state.orderState === 'placed' ? 'placed' : 'listening');
    if (state.orderState === 'placed') {
      $('talk').classList.replace('on', 'done');
      $('talk').querySelector('span').textContent = 'Order placed';
    }
  }
}

function understand(heard) {
  const t = heard.toLowerCase().replace(/[^a-z' ]/g, ' ');
  const drink = Object.keys(DRINKS).find((d) => DRINKS[d].test(t));
  const size = Object.keys(SIZES).find((s) => SIZES[s].test(t));
  const p = state.pending;
  if (drink) p.drink = drink;
  if (size) p.size = size;
  if (p.drink && p.size) {
    state.items.push({ drink: p.drink, size: p.size });
    const reply = `confirm_${p.size}_${p.drink}`;
    state.pending = {};
    return reply;
  }
  if (p.drink) return 'ask_size';
  if (p.size) return 'ask_drink';
  if (DONE.test(t)) {
    if (!state.items.length) return 'empty_done';
    state.orderState = 'placed';
    return 'done';
  }
  return 'nomatch';
}

function resample(chunks, fromRate) {
  const n = chunks.reduce((a, c) => a + c.length, 0);
  const all = new Float32Array(n);
  let o = 0;
  for (const c of chunks) { all.set(c, o); o += c.length; }
  if (fromRate === RATE) return all;
  const out = new Float32Array(Math.floor(n * RATE / fromRate));
  const step = fromRate / RATE;
  for (let i = 0; i < out.length; i++) {
    const x = i * step, j = Math.floor(x), f = x - j;
    out[i] = all[j] * (1 - f) + (all[j + 1] ?? all[j]) * f;
  }
  return out;
}

async function onUtterance(samples) {
  if (!state.ready) return;
  setStatus('Thinking…');
  mark('asr start');
  const t0 = performance.now();
  const { text } = await asr(samples);
  mark('asr end');
  const asrMs = Math.round(performance.now() - t0);
  const heard = text.trim();
  if (!heard || /^\[.*\]$|^\(.*\)$/.test(heard)) { setStatus('Listening…'); return; }
  addLog('customer', heard, `transcribed in ${asrMs} ms`);
  const reply = understand(heard);
  renderOrder();
  state.turns.push({ heard, asrMs, at: performance.now() });
  await speak(reply);
}

function meter(canvas, analyser, color) {
  const g = canvas.getContext('2d');
  const data = new Float32Array(analyser.fftSize);
  const hist = new Array(canvas.width / 4).fill(0);
  const draw = () => {
    analyser.getFloatTimeDomainData(data);
    let s = 0;
    for (const v of data) s += v * v;
    hist.push(Math.min(1, Math.sqrt(s / data.length) * 6));
    hist.shift();
    g.clearRect(0, 0, canvas.width, canvas.height);
    g.fillStyle = color;
    const h = canvas.height;
    hist.forEach((v, i) => {
      const bh = Math.max(2, v * h);
      g.fillRect(i * 4, (h - bh) / 2, 3, bh);
    });
    requestAnimationFrame(draw);
  };
  draw();
}

async function start() {
  $('talk').disabled = true;
  $('talk').querySelector('span').textContent = 'Listening';
  $('talk').classList.add('on');

  outCtx = new AudioContext();
  outAnalyser = outCtx.createAnalyser();
  outAnalyser.fftSize = 1024;
  meter($('spkMeter'), outAnalyser, '#c8643b');

  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  });
  const inCtx = new AudioContext();
  await inCtx.resume();
  const src = inCtx.createMediaStreamSource(stream);
  const inAnalyser = inCtx.createAnalyser();
  inAnalyser.fftSize = 1024;
  src.connect(inAnalyser);
  meter($('micMeter'), inAnalyser, '#3f7d63');

  // A ScriptProcessor only runs when something pulls it. A stream sink pulls
  // it without reaching the speakers, so this graph plays nothing.
  const proc = inCtx.createScriptProcessor(4096, 1, 1);
  src.connect(proc);
  if (new URLSearchParams(location.search).get('graph') === 'muted') {
    const mute = inCtx.createGain();
    mute.gain.value = 0;
    proc.connect(mute);
    mute.connect(inCtx.destination);
  } else {
    proc.connect(inCtx.createMediaStreamDestination());
  }

  let chunks = [], talking = false, lastLoud = 0, began = 0, busy = false;
  proc.onaudioprocess = (e) => {
    if (state.speaking || busy || state.orderState === 'placed') { chunks = []; talking = false; return; }
    const d = e.inputBuffer.getChannelData(0);
    let s = 0;
    for (const v of d) s += v * v;
    const rms = Math.sqrt(s / d.length);
    const now = performance.now();
    if (rms > START_RMS) {
      if (!talking) { talking = true; began = now; chunks = []; mark('speech start'); setStatus('Hearing you…'); }
      lastLoud = now;
    }
    if (!talking) { chunks = [new Float32Array(d)]; return; }
    chunks.push(new Float32Array(d));
    if (now - lastLoud > END_SILENCE_MS || now - began > MAX_UTTERANCE_MS) {
      talking = false;
      busy = true;
      mark('speech end');
      const samples = resample(chunks, inCtx.sampleRate);
      chunks = [];
      onUtterance(samples).catch((err) => setStatus(`Error: ${err.message}`)).finally(() => { busy = false; });
    }
  };

  state.listening = true;
  // A call connects before anyone speaks. It also gives a test's listen,
  // armed after the click returns, time to start before the greeting.
  setStatus('Connecting…');
  await new Promise((r) => setTimeout(r, CONNECT_MS));
  await speak('greet');
}

$('talk').addEventListener('click', () => {
  start().catch((e) => {
    setStatus(`Microphone unavailable: ${e.message}`);
    $('talk').disabled = false;
  });
});
renderOrder();

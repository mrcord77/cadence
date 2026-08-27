/* Cadence — native voice conversation.
   Orchestrates Cadence's own streaming STT -> conversation brain -> streaming
   TTS into a back-and-forth spoken conversation. No external product. */

const CAPTURE_RATE = 16000;   // mic + STT
const TTS_RATE = 24000;       // Kokoro native; browser resamples on playback

let active = false, ctx = null, micStream = null, worklet = null;
let state = 'idle';           // idle | listening | thinking | speaking
let history = [];
let script = { steps: [], index: 0, answers: {} };
let playSources = [], playAt = 0, bargeArmed = false, sawSpeech = false, silenceMs = 0;
let sttSocket = null, onFrame = null;

const $ = id => document.getElementById(id);
const cfg = () => ({
  voice: $('conv-voice').value,
  mode: document.querySelector('input[name=conv-mode]:checked').value,
  turn: document.querySelector('input[name=conv-turn]:checked').value,
  persona: $('conv-persona').value.trim(),
});

function setState(s, label, detail) {
  state = s;
  $('conv-state').textContent = label;
  $('conv-detail').textContent = detail || '';
  const orb = $('conv-orb');
  orb.style.borderColor = s === 'listening' ? '#5fd2a2' : s === 'speaking' ? '#f97316' : '#4b5563';
  orb.style.boxShadow = s === 'idle' ? 'none' : `0 0 0 10px ${s === 'listening' ? '#5fd2a21a' : '#f973161a'}`;
}
function log(who, text) {
  const row = document.createElement('div');
  const mine = who === 'You';
  row.className = 'fade-in ' + (mine ? 'text-right' : '');
  row.innerHTML = `<span class="text-[11px] uppercase tracking-wide ${mine ? 'text-emerald-400' : 'text-brand-400'}">${who}</span>` +
    `<div class="inline-block ml-2 ${mine ? 'text-gray-300' : 'text-gray-200'}">${text.replace(/</g,'&lt;')}</div>`;
  $('conv-log').appendChild(row);
  $('conv-log').parentElement.scrollTop = 1e9;
}
const err = m => { $('conv-error').textContent = m || ''; };

// ── model status + panel toggles ──
async function refreshStatus() {
  try {
    const d = await (await fetch('/api/conversation/status')).json();
    const el = $('brain-status');
    if (d.available) { el.textContent = 'model ready: ' + d.model; el.className = 'text-[11px] px-2 py-0.5 rounded-full bg-emerald-900/50 text-emerald-300'; }
    else { el.textContent = 'model offline (scripted still works)'; el.className = 'text-[11px] px-2 py-0.5 rounded-full bg-amber-900/50 text-amber-300'; }
  } catch { /* leave as-is */ }
}
document.querySelectorAll('input[name=conv-mode]').forEach(r => r.addEventListener('change', () => {
  const scripted = cfg().mode === 'scripted';
  $('script-panel').classList.toggle('hidden', !scripted);
  $('live-panel').classList.toggle('hidden', scripted);
}));

// ── audio helpers ──
function f32ToPcm16(f32) {
  const out = new DataView(new ArrayBuffer(f32.length * 2));
  for (let i = 0; i < f32.length; i++) { let s = Math.max(-1, Math.min(1, f32[i])); out.setInt16(i * 2, s < 0 ? s * 32768 : s * 32767, true); }
  return out.buffer;
}
function playPcm(buf) {
  const view = new DataView(buf), f = new Float32Array(buf.byteLength / 2);
  for (let i = 0; i < f.length; i++) f[i] = view.getInt16(i * 2, true) / 32768;
  const ab = ctx.createBuffer(1, f.length, TTS_RATE); ab.copyToChannel(f, 0);
  const node = ctx.createBufferSource(); node.buffer = ab; node.connect(ctx.destination);
  playAt = Math.max(playAt, ctx.currentTime + 0.04); node.start(playAt); playAt += ab.duration;
  playSources.push(node); node.onended = () => { const i = playSources.indexOf(node); if (i >= 0) playSources.splice(i, 1); };
}
function stopPlayback() { for (const n of playSources) { try { n.stop(); } catch {} } playSources = []; playAt = ctx ? ctx.currentTime : 0; }

// ── one listening turn -> resolves with transcript ──
function listen() {
  return new Promise((resolve) => {
    const { turn } = cfg();
    setState('listening', 'Listening…', turn === 'ptt' ? 'Hold “Hold to speak”.' : 'Speak now — pause when done.');
    sttSocket = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/api/stream/stt`);
    sttSocket.binaryType = 'arraybuffer';
    let committed = false, started = false;
    sawSpeech = false; silenceMs = 0;
    const commit = () => {
      if (committed || !started) return; committed = true; onFrame = null;
      try { sttSocket.send(JSON.stringify({ type: 'commit', utterance_id: Math.random().toString(36).slice(2) })); } catch {}
    };
    window._pttCommit = commit;   // PTT button release calls this
    sttSocket.onopen = () => sttSocket.send(JSON.stringify({ type: 'start', encoding: 'pcm_s16le', sample_rate: CAPTURE_RATE, model_size: 'base' }));
    sttSocket.onmessage = (ev) => {
      const m = JSON.parse(ev.data);
      if (m.type === 'started') {
        started = true;
        onFrame = (f32, rms) => {
          if (committed) return;
          try { sttSocket.send(f32ToPcm16(f32)); } catch {}
          if (turn === 'vad') {   // client-side end-of-utterance
            const ms = f32.length / CAPTURE_RATE * 1000;
            if (rms >= 0.015) { sawSpeech = true; silenceMs = 0; }
            else if (sawSpeech) { silenceMs += ms; if (silenceMs >= 700) commit(); }
          }
        };
      } else if (m.type === 'transcript') {
        try { sttSocket.close(); } catch {}
        resolve((m.text || '').trim());
      } else if (m.type === 'error') { try { sttSocket.close(); } catch {} resolve(''); }
    };
    sttSocket.onclose = () => { if (!committed) resolve(''); };
  });
}

// ── think: get the assistant's next line ──
async function think(userText) {
  setState('thinking', 'Thinking…', '');
  if (cfg().mode === 'scripted') {
    const d = await (await fetch('/api/conversation/script', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ script, index: script.index, answers: script.answers, user_text: userText }) })).json();
    if (d.error) { err(d.error); return { text: '', done: true }; }
    script.index = d.index; script.answers = d.answers || script.answers;
    return { text: d.reply, done: d.done };
  }
  const d = await (await fetch('/api/conversation/reply', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ transcript: userText, history, persona: cfg().persona }) })).json();
  if (d.error) { err(d.error); return { text: '', done: false }; }
  history.push({ role: 'user', content: userText }, { role: 'assistant', content: d.reply });
  return { text: d.reply, done: false };
}

// ── speak: stream TTS, allow barge-in ──
function speak(text) {
  return new Promise((resolve) => {
    if (!text) return resolve();
    setState('speaking', 'Speaking…', cfg().turn === 'vad' ? 'Talk to interrupt.' : 'Hold to speak to interrupt.');
    const v = cfg().voice, isClone = v.startsWith('clone:');
    const req = isClone
      ? { type: 'start', engine: 'chatterbox', text, ref_file_id: `clone_${v.slice(6)}.wav`, encoding: 'pcm_s16le', sample_rate: TTS_RATE, frame_ms: 20 }
      : { type: 'start', engine: 'kokoro', text, voice: v, encoding: 'pcm_s16le', sample_rate: TTS_RATE, frame_ms: 20 };
    const ttsSocket = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/api/stream/tts`);
    ttsSocket.binaryType = 'arraybuffer';
    bargeArmed = true; sawSpeech = false; silenceMs = 0;
    let done = false;
    const finish = () => { if (done) return; done = true; bargeArmed = false; window._bargeIn = null; onFrame = _monitorForBarge; try { ttsSocket.close(); } catch {} resolve(); };
    window._bargeIn = () => { stopPlayback(); try { ttsSocket.send(JSON.stringify({ type: 'barge_in' })); } catch {} finish(); };
    // while speaking, watch mic for barge-in (VAD) — PTT uses the talk button
    onFrame = (f32, rms) => { if (cfg().turn === 'vad' && rms >= 0.03) window._bargeIn && window._bargeIn(); };
    ttsSocket.onopen = () => ttsSocket.send(JSON.stringify(req));
    ttsSocket.onmessage = (ev) => {
      if (typeof ev.data !== 'string') { playPcm(ev.data); return; }
      const m = JSON.parse(ev.data);
      if (m.type === 'completed' || m.type === 'cancelled') {
        const tail = Math.max(0, (playAt - ctx.currentTime) * 1000) + 120;
        setTimeout(finish, done ? 0 : tail);
      } else if (m.type === 'error') { err(m.message || 'tts error'); finish(); }
    };
    ttsSocket.onclose = () => { if (!done && playSources.length === 0) finish(); };
  });
}
function _monitorForBarge() {}   // no-op frame sink between turns

// ── main loop ──
async function converse() {
  // opening line
  let opening = '';
  if (cfg().mode === 'scripted') {
    const raw = $('conv-script').value.split('\n').map(s => s.trim()).filter(Boolean);
    if (!raw.length) { err('Add at least one script line.'); return stop(); }
    script = { steps: raw.map(say => ({ say })), index: 0, answers: {} };
    const d = await (await fetch('/api/conversation/script', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ script: { steps: script.steps }, start: true }) })).json();
    opening = d.reply || '';
  } else {
    opening = 'Hi! I’m here and listening. What can I help you with?';
  }
  if (opening) { log('Assistant', opening); await speak(opening); }

  while (active) {
    const userText = await listen();
    if (!active) break;
    if (!userText) { setState('listening', 'Didn’t catch that', 'Try again.'); continue; }
    log('You', userText);
    const { text, done } = await think(userText);
    if (!active) break;
    if (text) { log('Assistant', text); await speak(text); }
    if (done) { setState('idle', 'Conversation complete', ''); break; }
  }
  if (active) stop();
}

// ── lifecycle ──
async function start() {
  err(''); $('conv-log').innerHTML = ''; history = [];
  try {
    ctx = new AudioContext({ sampleRate: CAPTURE_RATE }); await ctx.resume();
    micStream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
    const code = `class C extends AudioWorkletProcessor{process(i){const c=i[0]&&i[0][0];if(c){const x=new Float32Array(c);this.port.postMessage(x,[x.buffer])}return true}}registerProcessor('cap',C)`;
    const url = URL.createObjectURL(new Blob([code], { type: 'text/javascript' }));
    await ctx.audioWorklet.addModule(url); URL.revokeObjectURL(url);
    const src = ctx.createMediaStreamSource(micStream);
    worklet = new AudioWorkletNode(ctx, 'cap');
    const mute = ctx.createGain(); mute.gain.value = 0; src.connect(worklet); worklet.connect(mute); mute.connect(ctx.destination);
    worklet.port.onmessage = (e) => { const f = e.data; let s = 0; for (let i = 0; i < f.length; i++) s += f[i] * f[i]; const rms = Math.sqrt(s / f.length); if (onFrame) onFrame(f, rms); };
  } catch (e) { err('Microphone unavailable: ' + e.message); return; }
  active = true;
  $('conv-start').classList.add('hidden'); $('conv-stop').classList.remove('hidden');
  if (cfg().turn === 'ptt') $('conv-talk').classList.remove('hidden');
  fetch('/api/conversation/warmup', { method: 'POST' }).catch(() => {});
  converse();
}
function stop() {
  active = false; onFrame = null; stopPlayback();
  try { sttSocket && sttSocket.close(); } catch {}
  try { micStream && micStream.getTracks().forEach(t => t.stop()); } catch {}
  try { ctx && ctx.close(); } catch {}
  ctx = null;
  setState('idle', 'Ready', '');
  $('conv-start').classList.remove('hidden'); $('conv-stop').classList.add('hidden'); $('conv-talk').classList.add('hidden');
}

// PTT button — hold to speak / release to commit; also barge-in while speaking
function pttDown(e) { e.preventDefault(); if (state === 'speaking' && window._bargeIn) window._bargeIn(); $('conv-talk').classList.add('bg-emerald-600','text-white'); }
function pttUp(e) { e.preventDefault(); $('conv-talk').classList.remove('bg-emerald-600','text-white'); if (window._pttCommit) window._pttCommit(); }

document.addEventListener('DOMContentLoaded', () => {
  if (!document.getElementById('conv-start')) return;   // only on the conversation page
  refreshStatus();
  $('conv-start').addEventListener('click', start);
  $('conv-stop').addEventListener('click', stop);
  const t = $('conv-talk');
  t.addEventListener('pointerdown', pttDown); t.addEventListener('pointerup', pttUp); t.addEventListener('pointerleave', pttUp);
});

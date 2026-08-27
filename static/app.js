/* Cadence v2 — Voice production studio */

let currentUploadId = null;
let currentAudioUrl = null;
let currentSeed = null;
let currentVoice = 'af_heart';
let currentEngine = 'kokoro';
let wordTimings = [];

// ── Tab State Persistence ──
// Saves form state to sessionStorage so switching tabs doesn't lose work
const PAGE_KEY = 'cadence_page_' + location.pathname;

function savePageState() {
  const state = {};
  // All inputs, textareas, selects by ID
  document.querySelectorAll('input[id], textarea[id], select[id]').forEach(el => {
    if (el.type === 'checkbox') state[el.id] = el.checked;
    else if (el.type !== 'file') state[el.id] = el.value;
  });
  // App globals that aren't in the DOM
  state._currentUploadId = currentUploadId;
  state._currentAudioUrl = currentAudioUrl;
  state._currentSeed = currentSeed;
  state._currentVoice = currentVoice;
  state._currentEngine = currentEngine;
  // Upload display state
  const uStatus = document.getElementById('upload-status');
  if (uStatus && !uStatus.classList.contains('hidden')) {
    state._uploadVisible = true;
    state._uploadName = document.getElementById('upload-name')?.textContent || '';
    state._uploadDur = document.getElementById('upload-dur')?.textContent || '';
  }
  // Voice selector display
  const vsName = document.querySelector('.vs-selected-name');
  const vsType = document.querySelector('.vs-selected-type');
  if (vsName) state._vsName = vsName.textContent;
  if (vsType) state._vsType = vsType.textContent;
  // Player section visibility + audio URL
  const player = document.getElementById('player-section');
  if (player && !player.classList.contains('hidden')) {
    state._playerVisible = true;
  }
  // Instruct row visibility
  const instrRow = document.getElementById('instruct-row');
  if (instrRow && !instrRow.classList.contains('hidden')) {
    state._instructVisible = true;
  }
  sessionStorage.setItem(PAGE_KEY, JSON.stringify(state));
}

function restorePageState() {
  const raw = sessionStorage.getItem(PAGE_KEY);
  if (!raw) return;
  try {
    const state = JSON.parse(raw);
    // Restore form elements
    Object.entries(state).forEach(([key, val]) => {
      if (key.startsWith('_')) return;
      const el = document.getElementById(key);
      if (!el) return;
      if (el.type === 'checkbox') el.checked = val;
      else el.value = val;
    });
    // Restore globals
    if (state._currentUploadId) currentUploadId = state._currentUploadId;
    if (state._currentAudioUrl) currentAudioUrl = state._currentAudioUrl;
    if (state._currentSeed) currentSeed = state._currentSeed;
    if (state._currentVoice) currentVoice = state._currentVoice;
    if (state._currentEngine) currentEngine = state._currentEngine;
    // Upload display
    if (state._uploadVisible) {
      const uStatus = document.getElementById('upload-status');
      if (uStatus) uStatus.classList.remove('hidden');
      const uName = document.getElementById('upload-name');
      if (uName) uName.textContent = state._uploadName || '';
      const uDur = document.getElementById('upload-dur');
      if (uDur) uDur.textContent = state._uploadDur || '';
      const btn = document.getElementById('btn-transcribe');
      if (btn) btn.disabled = false;
    }
    // Voice selector display
    const vsName = document.querySelector('.vs-selected-name');
    const vsType = document.querySelector('.vs-selected-type');
    if (vsName && state._vsName) vsName.textContent = state._vsName;
    if (vsType && state._vsType) vsType.textContent = state._vsType;
    // Player section
    if (state._playerVisible && currentAudioUrl) {
      const player = document.getElementById('player-section');
      if (player) player.classList.remove('hidden');
      const el = audioEl();
      if (el) el.src = currentAudioUrl + '?t=' + Date.now();
      const btnSave = document.getElementById('btn-save');
      if (btnSave) btnSave.disabled = false;
      if (typeof window.initWaveform === 'function') {
        window.initWaveform(currentAudioUrl + '?t=' + Date.now());
      }
    }
    // Instruct row
    if (state._instructVisible) {
      const instrRow = document.getElementById('instruct-row');
      if (instrRow) instrRow.classList.remove('hidden');
    }
    // Re-apply audio knobs after restoring slider values
    setTimeout(() => { if (typeof applyAllKnobs === 'function') applyAllKnobs(); }, 100);
  } catch(e) {}
}

window.addEventListener('beforeunload', savePageState);
document.addEventListener('DOMContentLoaded', () => {
  const navEntry = performance.getEntriesByType('navigation')[0];
  const isReload = navEntry && navEntry.type === 'reload';
  if (isReload) {
    sessionStorage.removeItem(PAGE_KEY);
  } else {
    restorePageState();
  }
});

// ── Compact Voice Selector ──
let voiceSelectorData = null;

async function loadVoiceSelectorData() {
  if (voiceSelectorData) return voiceSelectorData;
  const r = await fetch('/api/voices');
  voiceSelectorData = await r.json();
  return voiceSelectorData;
}

async function initVoiceSelectors() {
  const data = await loadVoiceSelectorData();
  document.querySelectorAll('.voice-selector').forEach(sel => {
    populateVoiceSelector(sel.id, data);
  });
}

function populateVoiceSelector(selectorId, data) {
  const sel = document.getElementById(selectorId);
  if (!sel) return;
  const list = sel.querySelector('.vs-list');
  if (!list) return;

  let html = '';

  // Recent / selected
  html += `<div class="text-xs text-gray-500 uppercase tracking-wider px-2 py-1">Presets</div>`;
  for (const [group, voices] of Object.entries(data.kokoro || {})) {
    html += `<div class="text-xs text-gray-600 px-2 py-0.5 mt-1">${group}</div>`;
    for (const v of voices) {
      html += `<div class="vs-item flex items-center justify-between px-2 py-1 rounded hover:bg-surface-raised transition cursor-pointer" data-voice="${v}" data-engine="kokoro" onclick="selectFromVoiceSelector('${selectorId}','${v}','kokoro','preset')">
        <span class="text-sm text-gray-300">${v}</span>
        <button onclick="event.stopPropagation();previewVoice('${v}')" class="text-xs text-gray-500 hover:text-brand-400">&#9654;</button>
      </div>`;
    }
  }

  if (data.qwen3 && data.qwen3.length) {
    html += `<div class="text-xs text-gray-500 uppercase tracking-wider px-2 py-1 mt-2">Qwen3-TTS</div>`;
    for (const v of data.qwen3) {
      html += `<div class="vs-item flex items-center justify-between px-2 py-1 rounded hover:bg-surface-raised transition cursor-pointer" data-voice="${v}" data-engine="qwen3" onclick="selectFromVoiceSelector('${selectorId}','${v}','qwen3','qwen3')">
        <span class="text-sm text-gray-300">${v}</span>
        <span class="text-xs text-cyan-600">qwen3</span>
      </div>`;
    }
  }

  if (data.cloned && data.cloned.length) {
    html += `<div class="text-xs text-gray-500 uppercase tracking-wider px-2 py-1 mt-2">Cloned</div>`;
    for (const v of data.cloned) {
      const score = v.similarity_score ? `<span class="text-xs font-mono px-1 rounded" style="background:${v.similarity_score > 70 ? '#22c55e22' : '#f9731622'};color:${v.similarity_score > 70 ? '#22c55e' : '#fb923c'}">${Math.round(v.similarity_score)}%</span>` : '<span class="text-xs text-gray-600">cloned</span>';
      html += `<div class="vs-item flex items-center justify-between px-2 py-1 rounded hover:bg-surface-raised transition cursor-pointer" data-voice="${v.id}" data-engine="chatterbox" onclick="selectFromVoiceSelector('${selectorId}','${v.id}','chatterbox','cloned')">
        <span class="text-sm text-gray-300">${v.name}</span>
        ${score}
      </div>`;
    }
  }

  list.innerHTML = html;
}

function toggleVoiceSelector(selectorId) {
  const sel = document.getElementById(selectorId);
  if (!sel) return;
  const dd = sel.querySelector('.vs-dropdown');
  dd.classList.toggle('hidden');
  if (!dd.classList.contains('hidden')) {
    sel.querySelector('.vs-search').focus();
    setTimeout(() => document.addEventListener('click', function close(e) {
      if (!sel.contains(e.target)) { dd.classList.add('hidden'); document.removeEventListener('click', close); }
    }), 10);
  }
}

function filterVoiceSelector(input) {
  const query = input.value.toLowerCase();
  const list = input.closest('.vs-dropdown').querySelector('.vs-list');
  list.querySelectorAll('.vs-item').forEach(item => {
    const name = item.dataset.voice.toLowerCase();
    item.style.display = name.includes(query) ? '' : 'none';
  });
}

function selectFromVoiceSelector(selectorId, voice, engine, source) {
  const sel = document.getElementById(selectorId);
  if (!sel) return;
  sel.querySelector('.vs-selected-name').textContent = voice;
  sel.querySelector('.vs-selected-type').textContent = source;
  sel.querySelector('.vs-dropdown').classList.add('hidden');

  currentVoice = voice;
  currentEngine = engine;

  // Show/hide Qwen3 instruct field
  const instructRow = document.getElementById('instruct-row');
  if (instructRow) instructRow.classList.toggle('hidden', engine !== 'qwen3');

  // Update hidden select if exists (for backward compat)
  const kokoroSel = document.getElementById('kokoro-voice');
  if (kokoroSel) kokoroSel.value = voice;

  // If cloned voice, load its ref audio
  if (engine === 'chatterbox' && source === 'cloned') {
    fetch('/api/voices/' + voice + '/use').then(r => r.json()).then(d => {
      if (d.ref_file_id) currentUploadId = d.ref_file_id;
      if (d.settings?.ref_text) {
        const rt = document.getElementById('ref-text');
        if (rt) rt.value = d.settings.ref_text;
      }
    });
  }

  // Update engine radio if exists
  const engineRadio = document.querySelector(`input[name="engine"][value="${engine === 'chatterbox' ? 'f5' : 'kokoro'}"]`);
  if (engineRadio) engineRadio.checked = true;
}

// Init selectors on page load
document.addEventListener('DOMContentLoaded', () => initVoiceSelectors());

// ── Keyboard shortcuts ──
document.addEventListener('keydown', e => {
  const tag = document.activeElement?.tagName;
  const isInput = tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT';

  // Ctrl+Enter: Generate (works even in textarea)
  if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
    e.preventDefault();
    const btn = document.getElementById('btn-generate');
    if (btn && !btn.disabled) btn.click();
    return;
  }

  // Space: Play/Stop (only when not in an input)
  if (e.key === ' ' && !isInput) {
    e.preventDefault();
    if (typeof toggleWavePlay === 'function') toggleWavePlay();
    return;
  }

  // Ctrl+Shift+R: Re-roll region (when not in input)
  if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key === 'R' && !isInput) {
    e.preventDefault();
    if (typeof retryRegion === 'function') retryRegion();
    return;
  }
});

// ── Web Audio EQ chain (connected to the native <audio> element) ──
let audioCtx = null;
let mediaSource = null;
let bassFilter, midFilter, trebleFilter, warmthFilter, brightnessFilter;
let compressorNode, masterGain;

function audioEl() { return document.getElementById('audio-el'); }

function ensureAudioChain() {
  if (audioCtx) return;
  const el = audioEl();
  if (!el) return;

  audioCtx = new (window.AudioContext || window.webkitAudioContext)();
  mediaSource = audioCtx.createMediaElementSource(el);

  bassFilter = audioCtx.createBiquadFilter();
  bassFilter.type = 'lowshelf'; bassFilter.frequency.value = 200; bassFilter.gain.value = 0;

  midFilter = audioCtx.createBiquadFilter();
  midFilter.type = 'peaking'; midFilter.frequency.value = 1000; midFilter.Q.value = 2.5; midFilter.gain.value = 0;

  trebleFilter = audioCtx.createBiquadFilter();
  trebleFilter.type = 'highshelf'; trebleFilter.frequency.value = 3500; trebleFilter.gain.value = 0;

  warmthFilter = audioCtx.createBiquadFilter();
  warmthFilter.type = 'peaking'; warmthFilter.frequency.value = 300; warmthFilter.Q.value = 3.0; warmthFilter.gain.value = 0;

  brightnessFilter = audioCtx.createBiquadFilter();
  brightnessFilter.type = 'peaking'; brightnessFilter.frequency.value = 5500; brightnessFilter.Q.value = 2.5; brightnessFilter.gain.value = 0;

  compressorNode = audioCtx.createDynamicsCompressor();
  compressorNode.threshold.value = -24; compressorNode.ratio.value = 4;
  compressorNode.attack.value = 0.003; compressorNode.release.value = 0.08;

  masterGain = audioCtx.createGain();
  masterGain.gain.value = 1.0;

  mediaSource.connect(bassFilter);
  bassFilter.connect(midFilter);
  midFilter.connect(trebleFilter);
  trebleFilter.connect(warmthFilter);
  warmthFilter.connect(brightnessFilter);
  brightnessFilter.connect(compressorNode);
  compressorNode.connect(masterGain);
  masterGain.connect(audioCtx.destination);

  applyAllKnobs();
}

// ── Karaoke (uses real Whisper word timestamps + voice labels) ──
const VOICE_COLORS = {
  af_heart:'#f97316', af_alloy:'#fb923c', af_aoede:'#f59e0b', af_bella:'#eab308',
  af_jessica:'#84cc16', af_kore:'#22c55e', af_nicole:'#14b8a6', af_nova:'#06b6d4',
  af_river:'#0ea5e9', af_sarah:'#6366f1', af_sky:'#a855f7',
  am_adam:'#3b82f6', am_echo:'#6366f1', am_eric:'#8b5cf6', am_fenrir:'#a855f7',
  am_liam:'#d946ef', am_michael:'#ec4899', am_onyx:'#f43f5e', am_puck:'#ef4444', am_santa:'#f97316',
  bf_alice:'#14b8a6', bf_emma:'#06b6d4', bf_isabella:'#0ea5e9', bf_lily:'#6366f1',
  bm_daniel:'#3b82f6', bm_fable:'#8b5cf6', bm_george:'#a855f7', bm_lewis:'#d946ef',
};
function voiceColor(name) { return VOICE_COLORS[name] || '#9ca3af'; }

function showKaraokeFromTimestamps(words) {
  if (!words || !words.length) return;
  wordTimings = words.map((w, i) => ({ word: w.word, start: w.start, end: w.end, index: i, voice: w.voice }));

  let lastVoice = null;
  let html = '';
  for (let i = 0; i < wordTimings.length; i++) {
    const wt = wordTimings[i];
    const voice = wt.voice;
    if (voice && voice !== lastVoice) {
      const color = voiceColor(voice);
      html += `<div class="mt-2 mb-1"><span class="text-xs font-bold px-2 py-0.5 rounded-full" style="background:${color}22;color:${color};border:1px solid ${color}44;">${voice}</span></div>`;
      lastVoice = voice;
    }
    html += `<span id="kw-${i}" class="inline-block mr-1 mb-0.5 px-0.5 rounded transition-colors duration-100 text-gray-500 cursor-pointer hover:text-gray-300" onclick="seekToWord(${i})">${wt.word}</span>`;
  }

  const container = document.getElementById('karaoke-display');
  container.innerHTML = html;
  document.getElementById('gen-text').classList.add('hidden');
  container.classList.remove('hidden');
}

function seekToWord(idx) {
  if (!wordTimings[idx]) return;
  const el = audioEl();
  if (!el) return;
  ensureAudioChain();
  if (audioCtx && audioCtx.state === 'suspended') audioCtx.resume();
  el.currentTime = wordTimings[idx].start;
  el.play();
}

function showEditor() {
  const el = audioEl();
  if (el && !el.paused) return;
  document.getElementById('gen-text').classList.remove('hidden');
  document.getElementById('karaoke-display').classList.add('hidden');
}

let lastHL = -1;
function highlightWordAtTime(t) {
  if (!wordTimings.length) return;
  let idx = -1;
  for (let i = 0; i < wordTimings.length; i++) {
    if (t >= wordTimings[i].start && t < wordTimings[i].end) { idx = i; break; }
  }
  if (idx === lastHL) return;
  if (lastHL >= 0) {
    const prev = document.getElementById('kw-' + lastHL);
    if (prev) { prev.className = 'inline-block mr-1 mb-0.5 px-0.5 rounded transition-colors duration-100 text-gray-500'; prev.style.background = ''; }
  }
  if (idx >= 0) {
    const el = document.getElementById('kw-' + idx);
    if (el) {
      const voice = wordTimings[idx]?.voice;
      const color = voice ? voiceColor(voice) : '#f97316';
      el.className = 'inline-block mr-1 mb-0.5 px-1 rounded transition-colors duration-100 text-white font-medium';
      el.style.background = color + '66';
      const container = document.getElementById('karaoke-display');
      const elTop = el.offsetTop - container.offsetTop;
      if (elTop < container.scrollTop || elTop > container.scrollTop + container.clientHeight - 40)
        container.scrollTo({ top: elTop - 40, behavior: 'smooth' });
    }
  }
  lastHL = idx;
}

function tickKaraoke() {
  const el = audioEl();
  if (!el || el.paused) return;
  highlightWordAtTime(el.currentTime);
  requestAnimationFrame(tickKaraoke);
}

// Wire audio element events for karaoke
document.addEventListener('DOMContentLoaded', () => {
  const el = audioEl();
  if (!el) return;
  el.addEventListener('play', () => {
    if (audioCtx && audioCtx.state === 'suspended') audioCtx.resume();
    requestAnimationFrame(tickKaraoke);
  });
  el.addEventListener('ended', () => { highlightWordAtTime(-1); });
});

// ── Pace control (pitch-preserving) ──
document.addEventListener('DOMContentLoaded', () => {
  const slider = document.getElementById('s-pace-live');
  const num = document.getElementById('s-pace-live-num');
  if (!slider || !num) return;
  function applyPace(v) {
    const el = audioEl();
    if (el) { el.playbackRate = v; el.preservesPitch = true; }
  }
  slider.addEventListener('input', () => { num.value = slider.value; applyPace(parseFloat(slider.value)); });
  num.addEventListener('input', () => {
    let v = parseFloat(num.value);
    if (isNaN(v)) return;
    v = Math.max(0.7, Math.min(1.5, v));
    slider.value = v;
    applyPace(v);
  });
});

// ── Knob bindings ──
const EQ_MULT = 2.5;
const KNOBS = {
  's-bass':   { apply: v => { if (bassFilter) bassFilter.gain.value = parseFloat(v) * EQ_MULT; } },
  's-mid':    { apply: v => { if (midFilter) midFilter.gain.value = parseFloat(v) * EQ_MULT; } },
  's-treble': { apply: v => { if (trebleFilter) trebleFilter.gain.value = parseFloat(v) * EQ_MULT; } },
  's-warmth': { apply: v => { if (warmthFilter) warmthFilter.gain.value = parseFloat(v) * EQ_MULT; } },
  's-bright': { apply: v => { if (brightnessFilter) brightnessFilter.gain.value = parseFloat(v) * EQ_MULT; } },
  's-comp':   { apply: v => { if (compressorNode) compressorNode.ratio.value = parseFloat(v); } },
  's-volume': { apply: v => { if (masterGain) masterGain.gain.value = parseFloat(v); } },
  's-pace':   { apply: () => {} },
  's-reverb': { apply: () => {} },
  's-delay':  { apply: () => {} },
  's-chorus': { apply: () => {} },
};

const DEFAULTS = {};

function applyAllKnobs() {
  Object.keys(KNOBS).forEach(id => {
    const el = document.getElementById(id);
    if (el) KNOBS[id].apply(el.value);
  });
}

function initKnobs() {
  Object.keys(KNOBS).forEach(sid => {
    const slider = document.getElementById(sid);
    const num = document.getElementById(sid + '-num');
    if (!slider) return;
    DEFAULTS[sid] = slider.value;
    slider.addEventListener('input', () => {
      if (num) num.value = slider.value;
      KNOBS[sid].apply(slider.value);
    });
    if (num) {
      num.addEventListener('input', () => {
        let v = parseFloat(num.value);
        if (isNaN(v)) return;
        v = Math.max(parseFloat(slider.min), Math.min(parseFloat(slider.max), v));
        slider.value = v;
        KNOBS[sid].apply(v);
      });
    }
  });
  ['s-exag', 's-cfg', 's-temp'].forEach(id => {
    const num = document.getElementById(id + '-num');
    if (num) DEFAULTS[id] = num.value;
  });
}

function resetKnobs() {
  Object.keys(DEFAULTS).forEach(id => {
    const s = document.getElementById(id);
    const n = document.getElementById(id + '-num');
    if (s) { s.value = DEFAULTS[id]; KNOBS[id]?.apply(DEFAULTS[id]); }
    if (n) n.value = DEFAULTS[id];
  });
  const pl = document.getElementById('s-pace-live');
  const pn = document.getElementById('s-pace-live-num');
  if (pl) { pl.value = '1.0'; if (pn) pn.value = '1.0'; const el = audioEl(); if (el) { el.playbackRate = 1.0; el.preservesPitch = true; } }
  const cs = document.getElementById('c-silence');
  if (cs) cs.checked = false;
}

initKnobs();

// ── Health ──
fetch('/health').then(r => r.json()).then(d => {
  const dot = document.getElementById('health-dot');
  dot.className = 'w-3 h-3 rounded-full ' + (d.status === 'ok' ? 'bg-green-500' : 'bg-red-500');
}).catch(() => {});

// ── Load project dropdown ──
function refreshProjectDropdown() {
  fetch('/api/projects').then(r => r.json()).then(d => {
    const menu = document.getElementById('project-dropdown-menu');
    if (!menu || !d.projects) return;
    if (!d.projects.length) {
      menu.innerHTML = '<div class="px-3 py-2 text-xs text-gray-500">No saved projects</div>';
      return;
    }
    menu.innerHTML = d.projects.map(p =>
      `<div class="flex items-center justify-between px-3 py-1.5 hover:bg-surface-raised transition cursor-pointer" onclick="loadProject('${p.id}');toggleProjectDropdown()">
        <span class="text-sm text-gray-300">${p.name}</span>
        <button onclick="event.stopPropagation();deleteProject('${p.id}')" class="text-xs text-red-500/50 hover:text-red-400 ml-2">del</button>
      </div>`
    ).join('');
  }).catch(() => {});
}
refreshProjectDropdown();

function toggleProjectDropdown() {
  const menu = document.getElementById('project-dropdown-menu');
  menu.classList.toggle('hidden');
  if (!menu.classList.contains('hidden')) {
    refreshProjectDropdown();
    setTimeout(() => document.addEventListener('click', closeProjectDropdown, { once: true }), 10);
  }
}
function closeProjectDropdown(e) {
  const menu = document.getElementById('project-dropdown-menu');
  if (menu && !menu.contains(e.target)) menu.classList.add('hidden');
}

// ── Engine toggle ──
document.querySelectorAll('input[name="engine"]').forEach(r => {
  r.addEventListener('change', () => {
    const sel = document.querySelector('input[name="engine"]:checked').value;
    document.getElementById('kokoro-selected').style.display = sel === 'kokoro' ? 'flex' : 'none';
  });
});

// ── Recording Modal ──
let rmRecorder = null;
let rmChunks = [];
let rmStream = null;
let rmStartTime = 0;
let rmTimerInt = null;
let rmAnalyser = null;
let rmAnimFrame = null;
let rmAudioCtx = null;
let rmBlob = null;
let captureMode = 'mic';
let rmOriginalStream = null;
let rmAutoStopTimer = null;

function toggleRecording() {
  captureMode = 'mic';
  document.getElementById('rec-modal').style.display = 'flex';
  const modal = document.getElementById('rec-modal');
  modal.querySelector('h3').textContent = 'Microphone Recording';
  modal.querySelector('.rec-modal-desc').innerHTML = 'Speak into your <b>microphone</b> to record a voice sample for cloning. ~30s max.';
  const inner = modal.querySelector('.rec-modal-inner');
  if (inner) { inner.style.background = '#f97316'; inner.style.borderColor = '#fb923c'; }
  rmReset();
}

function toggleTabCapture() {
  captureMode = 'tab';
  document.getElementById('rec-modal').style.display = 'flex';
  const modal = document.getElementById('rec-modal');
  modal.querySelector('h3').textContent = 'Capture Tab Audio';
  modal.querySelector('.rec-modal-desc').innerHTML = 'Capture audio <b>playing in another tab</b> (YouTube, podcast, etc). Your browser will ask which tab to share — check <b>"Share tab audio"</b>.';
  const inner = modal.querySelector('.rec-modal-inner');
  if (inner) { inner.style.background = '#0ea5e9'; inner.style.borderColor = '#38bdf8'; }
  rmReset();
}

function rmStopAllAudio() {
  const a = document.getElementById('rm-audio');
  if (a) { a.pause(); a.currentTime = 0; }
}

function rmReset() {
  rmStopAllAudio();
  document.getElementById('rec-modal-timer').textContent = '0:00';
  document.getElementById('rm-record').disabled = false;
  document.getElementById('rm-stop').disabled = true;
  document.getElementById('rm-play').disabled = true;
  document.getElementById('rm-stop-play').disabled = true;
  document.getElementById('rm-use').disabled = true;
  rmBlob = null;
  const canvas = document.getElementById('rec-canvas');
  if (canvas) {
    const ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, 220, 220);
    drawIdleCircles(ctx);
  }
}

function drawIdleCircles(ctx) {
  const cx = 110, cy = 110;
  for (let i = 0; i < 4; i++) {
    const r = 35 + i * 18;
    ctx.beginPath();
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.strokeStyle = `rgba(255,255,255,${0.15 - i * 0.03})`;
    ctx.lineWidth = 1.5;
    ctx.stroke();
  }
}

async function rmRecord() {
  try {
    if (captureMode === 'tab') {
      rmOriginalStream = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: true });
      const audioTracks = rmOriginalStream.getAudioTracks();
      if (!audioTracks.length) {
        rmOriginalStream.getTracks().forEach(t => t.stop());
        rmOriginalStream = null;
        alert('No audio track found. Make sure to check "Share tab audio" or "Share system audio" in the browser dialog.');
        return;
      }
      rmStream = new MediaStream(audioTracks);
      audioTracks[0].addEventListener('ended', () => {
        if (rmRecorder && rmRecorder.state === 'recording') rmStop();
      });
    } else {
      rmStream = await navigator.mediaDevices.getUserMedia({ audio: true });
      rmOriginalStream = null;
    }
  } catch (e) {
    if (captureMode === 'tab') {
      alert('Tab capture cancelled or not supported in this browser.');
    } else {
      alert('Microphone access denied. Please allow microphone in your browser settings.');
    }
    return;
  }

  rmChunks = [];
  rmRecorder = new MediaRecorder(rmStream, { mimeType: 'audio/webm' });
  rmRecorder.ondataavailable = e => { if (e.data.size > 0) rmChunks.push(e.data); };
  rmRecorder.onstop = () => {
    rmStream.getTracks().forEach(t => t.stop());
    if (rmOriginalStream) {
      rmOriginalStream.getTracks().forEach(t => t.stop());
      rmOriginalStream = null;
    }
    clearInterval(rmTimerInt);
    if (rmAutoStopTimer) { clearTimeout(rmAutoStopTimer); rmAutoStopTimer = null; }
    cancelAnimationFrame(rmAnimFrame);
    rmBlob = new Blob(rmChunks, { type: 'audio/webm' });
    const url = URL.createObjectURL(rmBlob);
    document.getElementById('rm-audio').src = url;
    document.getElementById('rm-play').disabled = false;
    document.getElementById('rm-stop-play').disabled = false;
    document.getElementById('rm-use').disabled = false;
  };

  // Audio analyser for visualization
  rmAudioCtx = new (window.AudioContext || window.webkitAudioContext)();
  const source = rmAudioCtx.createMediaStreamSource(rmStream);
  rmAnalyser = rmAudioCtx.createAnalyser();
  rmAnalyser.fftSize = 256;
  source.connect(rmAnalyser);

  rmRecorder.start();
  rmStartTime = Date.now();

  if (captureMode === 'mic') {
    rmAutoStopTimer = setTimeout(() => {
      if (rmRecorder && rmRecorder.state === 'recording') rmStop();
    }, 30000);
  }

  document.getElementById('rm-record').disabled = true;
  document.getElementById('rm-stop').disabled = false;
  document.getElementById('rm-play').disabled = true;
  document.getElementById('rm-use').disabled = true;

  // Timer
  rmTimerInt = setInterval(() => {
    const s = Math.floor((Date.now() - rmStartTime) / 1000);
    document.getElementById('rec-modal-timer').textContent =
      Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0');
  }, 200);

  // Visualizer — dramatic radiating rings
  const canvas = document.getElementById('rec-canvas');
  const ctx = canvas.getContext('2d');
  const dataArray = new Uint8Array(rmAnalyser.frequencyBinCount);
  let smoothLevel = 0;

  function drawViz() {
    rmAnimFrame = requestAnimationFrame(drawViz);
    rmAnalyser.getByteTimeDomainData(dataArray);

    // Get RMS level (more responsive than frequency average)
    let sum = 0;
    for (let i = 0; i < dataArray.length; i++) {
      const v = (dataArray[i] - 128) / 128;
      sum += v * v;
    }
    const rms = Math.sqrt(sum / dataArray.length);
    const level = Math.min(1, rms * 4);
    smoothLevel += (level - smoothLevel) * 0.3;

    ctx.clearRect(0, 0, 220, 220);
    const cx = 110, cy = 110;
    const time = Date.now() / 1000;

    // Outer radiating waves (expand dramatically with voice)
    for (let i = 0; i < 8; i++) {
      const baseR = 25 + i * 12;
      const expand = smoothLevel * 35 * Math.max(0, 1 - i * 0.1);
      const ripple = Math.sin(time * 3 - i * 0.5) * (3 + smoothLevel * 8);
      const r = baseR + expand + ripple;
      const alpha = Math.max(0.03, (0.4 - i * 0.045) * (0.3 + smoothLevel * 1.5));

      ctx.beginPath();
      ctx.arc(cx, cy, r, 0, Math.PI * 2);
      ctx.strokeStyle = `rgba(255,255,255,${alpha})`;
      ctx.lineWidth = 2.5 - i * 0.2;
      ctx.stroke();
    }

    // Waveform ring around center
    const waveR = 30 + smoothLevel * 10;
    ctx.beginPath();
    for (let i = 0; i < dataArray.length; i++) {
      const angle = (i / dataArray.length) * Math.PI * 2;
      const v = (dataArray[i] - 128) / 128;
      const r = waveR + v * 25;
      const x = cx + Math.cos(angle) * r;
      const y = cy + Math.sin(angle) * r;
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.closePath();
    ctx.strokeStyle = `rgba(255,255,255,${0.3 + smoothLevel * 0.5})`;
    ctx.lineWidth = 2;
    ctx.stroke();
    ctx.fillStyle = `rgba(255,255,255,${0.05 + smoothLevel * 0.1})`;
    ctx.fill();

    // Center pulse
    const pulseR = 22 + smoothLevel * 12;
    const grad = ctx.createRadialGradient(cx, cy, 0, cx, cy, pulseR);
    grad.addColorStop(0, `rgba(255,255,255,${0.2 + smoothLevel * 0.3})`);
    grad.addColorStop(1, 'rgba(255,255,255,0)');
    ctx.beginPath();
    ctx.arc(cx, cy, pulseR, 0, Math.PI * 2);
    ctx.fillStyle = grad;
    ctx.fill();
  }
  drawViz();
}

function rmStop() {
  if (rmRecorder && rmRecorder.state === 'recording') {
    rmRecorder.stop();
  }
  if (rmAutoStopTimer) { clearTimeout(rmAutoStopTimer); rmAutoStopTimer = null; }
  document.getElementById('rm-record').disabled = false;
  document.getElementById('rm-stop').disabled = true;

  const canvas = document.getElementById('rec-canvas');
  const ctx = canvas.getContext('2d');
  ctx.clearRect(0, 0, 220, 220);
  drawIdleCircles(ctx);
}

function rmPlay() {
  const audio = document.getElementById('rm-audio');
  if (audio.paused) { audio.play(); }
  else { audio.pause(); audio.currentTime = 0; }
}

function rmStopPlay() {
  rmStopAllAudio();
}

function rmCloseModal() {
  rmStopAllAudio();
  if (rmRecorder && rmRecorder.state === 'recording') {
    rmRecorder.stop();
  }
  if (rmOriginalStream) {
    rmOriginalStream.getTracks().forEach(t => t.stop());
    rmOriginalStream = null;
  }
  if (rmAutoStopTimer) { clearTimeout(rmAutoStopTimer); rmAutoStopTimer = null; }
  if (rmAudioCtx) { rmAudioCtx.close(); rmAudioCtx = null; }
  clearInterval(rmTimerInt);
  cancelAnimationFrame(rmAnimFrame);
  document.getElementById('rec-modal').style.display = 'none';
}

function rmCancel() {
  rmCloseModal();
}

async function rmUse() {
  if (!rmBlob) return;
  rmStopAllAudio();
  const file = new File([rmBlob], 'recording.webm', { type: 'audio/webm' });
  rmCloseModal();
  await uploadFile(file);
}

// ── Clear upload ──
function clearUpload() {
  currentUploadId = null;
  currentEngine = 'kokoro';
  document.getElementById('upload-status').classList.add('hidden');
  document.getElementById('upload-name').textContent = '';
  document.getElementById('upload-dur').textContent = '';
  document.getElementById('ref-text').value = '';
  document.getElementById('btn-transcribe').disabled = true;
  const selName = document.querySelector('.vs-selected-name');
  const selType = document.querySelector('.vs-selected-type');
  if (selName) selName.textContent = 'af_heart';
  if (selType) selType.textContent = 'preset';
}

// ── Emotion & Voice Tag Insertion ──
function insertTag(tag) {
  const ta = document.getElementById('gen-text');
  if (!ta) return;
  const pos = ta.selectionStart;
  const text = ta.value;
  const insert = `[${tag}] `;
  ta.value = text.slice(0, pos) + insert + text.slice(pos);
  ta.selectionStart = ta.selectionEnd = pos + insert.length;
  ta.focus();
}

function insertVoiceTag(voice) {
  const ta = document.getElementById('gen-text');
  if (!ta) return;
  const pos = ta.selectionStart;
  const text = ta.value;
  const insert = `\n[${voice}] `;
  ta.value = text.slice(0, pos) + insert + text.slice(pos);
  ta.selectionStart = ta.selectionEnd = pos + insert.length;
  ta.focus();
}

// ── Clear Script ──
function clearScript() {
  document.getElementById('gen-text').value = '';
  document.getElementById('gen-text').classList.remove('hidden');
  document.getElementById('karaoke-display').classList.add('hidden');
  document.getElementById('karaoke-display').innerHTML = '';
  wordTimings = [];
  document.getElementById('voice-tabs').innerHTML = '';
  // Reset player and waveform
  const player = document.getElementById('player-section');
  if (player) player.classList.add('hidden');
  const audioElm = document.getElementById('audio-el');
  if (audioElm) { audioElm.pause(); audioElm.removeAttribute('src'); }
  if (typeof ws !== 'undefined' && ws) { ws.destroy(); ws = null; }
  const waveform = document.getElementById('waveform');
  if (waveform) waveform.innerHTML = '';
  currentAudioUrl = null;
  currentSeed = null;
  // Reset audio controls to defaults
  resetKnobs();
}

// ── Upload ──
const dropZone = document.getElementById('drop-zone');
const fileInput = document.getElementById('file-input');
dropZone.addEventListener('click', () => fileInput.click());
dropZone.addEventListener('dragover', e => { e.preventDefault(); dropZone.classList.add('dragover'); });
dropZone.addEventListener('dragleave', () => dropZone.classList.remove('dragover'));
dropZone.addEventListener('drop', e => { e.preventDefault(); dropZone.classList.remove('dragover'); if (e.dataTransfer.files.length) uploadFile(e.dataTransfer.files[0]); });
fileInput.addEventListener('change', () => { if (fileInput.files.length) uploadFile(fileInput.files[0]); });

async function uploadFile(file) {
  const fd = new FormData(); fd.append('file', file);
  dropZone.querySelector('.drop-label').textContent = 'Uploading...';
  try {
    const r = await fetch('/api/upload', { method: 'POST', body: fd });
    const d = await r.json();
    currentUploadId = d.id;
    currentEngine = 'chatterbox';
    document.getElementById('upload-name').textContent = d.filename;
    document.getElementById('upload-dur').textContent = d.duration + 's';
    document.getElementById('upload-status').classList.remove('hidden');
    // Update voice selector to show cloned mode
    const selName = document.querySelector('.vs-selected-name');
    const selType = document.querySelector('.vs-selected-type');
    if (selName) selName.textContent = d.filename;
    if (selType) selType.textContent = 'clone';
    document.getElementById('btn-transcribe').disabled = false;
    dropZone.querySelector('.drop-label').textContent = 'Drop audio file';
  } catch (e) { dropZone.querySelector('.drop-label').textContent = 'Upload failed'; }
}

// ── Transcribe ──
document.getElementById('btn-transcribe').addEventListener('click', async () => {
  if (!currentUploadId) return;
  const btn = document.getElementById('btn-transcribe');
  const sizeSelect = document.getElementById('whisper-size');
  const modelSize = sizeSelect ? sizeSelect.value : 'base';
  btn.textContent = 'Transcribing...'; btn.disabled = true;
  try {
    const r = await fetch('/api/transcribe', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ file_id: currentUploadId, model_size: modelSize, verbatim: true }),
    });
    const d = await r.json();
    document.getElementById('ref-text').value = d.text;
  } catch (e) { alert('Transcription failed'); }
  btn.textContent = 'Auto-Transcribe'; btn.disabled = false;
});

// ── Generate ──
document.getElementById('btn-generate').addEventListener('click', generate);
async function generate() {
  const genText = document.getElementById('gen-text').value.trim();
  if (!genText) return alert('Enter text to speak');

  const spinner = document.getElementById('gen-spinner');
  const btn = document.getElementById('btn-generate');
  spinner.classList.remove('hidden');
  btn.querySelector('.btn-label').textContent = 'Generating...';
  btn.disabled = true;

  try {
    let url, body;
    const hasMultiVoice = /\[[^\]]+\]/.test(genText);

    if (hasMultiVoice) {
      url = '/api/generate/multi';
      body = {
        gen_text: genText,
        default_voice: currentVoice,
        ref_file_id: currentUploadId,
        speed: parseFloat(document.getElementById('s-pace').value),
      };
    } else if (currentEngine === 'qwen3') {
      url = '/api/generate/qwen3';
      const instructEl = document.getElementById('instruct-text');
      body = {
        gen_text: genText,
        voice_name: currentVoice,
        instruct: instructEl ? instructEl.value.trim() : '',
        speed: parseFloat(document.getElementById('s-pace').value),
      };
    } else if (currentEngine === 'chatterbox') {
      if (!currentUploadId) { alert('Upload a reference audio first'); return; }
      url = '/api/generate/clone';
      body = {
        ref_file_id: currentUploadId, gen_text: genText,
        exaggeration: parseFloat(document.getElementById('s-exag-num').value),
        cfg_weight: parseFloat(document.getElementById('s-cfg-num').value),
        temperature: parseFloat(document.getElementById('s-temp-num').value),
      };
    } else {
      url = '/api/generate/kokoro';
      body = {
        gen_text: genText,
        voice_name: currentVoice,
        speed: parseFloat(document.getElementById('s-pace').value),
      };
    }

    const r = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    const d = await r.json();
    if (d.error) { alert('Generation error: ' + d.error); return; }

    currentAudioUrl = d.audio_url;
    currentSeed = d.seed || null;

    if (d.words && d.words.length) {
      showKaraokeFromTimestamps(d.words);
    }
    if (d.segments && d.segments.length > 1) {
      buildVoiceTabs(d.segments);
    } else {
      document.getElementById('voice-tabs').innerHTML = '';
    }

    document.getElementById('player-section').classList.remove('hidden');
    document.getElementById('btn-save').disabled = false;

    // Initialize waveform if available, otherwise fall back to audio element
    if (typeof window.initWaveform === 'function') {
      await window.initWaveform(d.audio_url + '?t=' + Date.now());
    } else {
      const el = audioEl();
      el.src = d.audio_url + '?t=' + Date.now();
      el.oncanplaythrough = () => {
        el.oncanplaythrough = null;
        ensureAudioChain();
        el.play();
      };
    }
  } catch (e) {
    alert('Generation failed: ' + e.message);
  } finally {
    spinner.classList.add('hidden');
    btn.querySelector('.btn-label').textContent = 'Generate';
    btn.disabled = false;
  }
}

// ── Voice Tabs (per-voice controls in multi-voice mode) ──
let activeVoices = [];
let perVoiceSettings = {};

function buildVoiceTabs(segments) {
  const tabsEl = document.getElementById('voice-tabs');
  if (!tabsEl) return;
  const voices = [...new Set(segments.map(s => s.voice).filter(Boolean))];
  activeVoices = voices;

  if (voices.length <= 1) {
    tabsEl.innerHTML = '';
    return;
  }

  voices.forEach(v => {
    if (!perVoiceSettings[v]) perVoiceSettings[v] = {};
  });

  tabsEl.innerHTML = voices.map(v => {
    const color = voiceColor(v);
    return `<button onclick="selectVoiceTab('${v}')" class="voice-tab text-xs px-2 py-0.5 rounded-full transition" style="border:1px solid ${color}44;color:${color};" data-voice="${v}">${v}</button>`;
  }).join('');
}

function selectVoiceTab(voice) {
  document.querySelectorAll('.voice-tab').forEach(t => {
    const v = t.dataset.voice;
    const color = voiceColor(v);
    if (v === voice) {
      t.style.background = color + '33';
      t.style.borderColor = color;
    } else {
      t.style.background = 'transparent';
      t.style.borderColor = color + '44';
    }
  });
}

// ── Gather current knob values for baking ──
function gatherKnobs() {
  return {
    bass: parseFloat(document.getElementById('s-bass')?.value || '0'),
    mid: parseFloat(document.getElementById('s-mid')?.value || '0'),
    treble: parseFloat(document.getElementById('s-treble')?.value || '0'),
    warmth: parseFloat(document.getElementById('s-warmth')?.value || '0'),
    brightness: parseFloat(document.getElementById('s-bright')?.value || '0'),
    compression: parseFloat(document.getElementById('s-comp')?.value || '4'),
    volume: parseFloat(document.getElementById('s-volume')?.value || '1.0'),
    pace: parseFloat(document.getElementById('s-pace-live')?.value || '1.0'),
    remove_silence: document.getElementById('c-silence')?.checked || false,
    reverb: parseFloat(document.getElementById('s-reverb')?.value || '0'),
    delay: parseFloat(document.getElementById('s-delay')?.value || '0'),
    chorus: parseFloat(document.getElementById('s-chorus')?.value || '0'),
  };
}

async function bakeAudio(audioUrl) {
  const knobs = gatherKnobs();
  knobs.audio_url = audioUrl;
  const r = await fetch('/api/bake', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(knobs),
  });
  const d = await r.json();
  return d.audio_url;
}

// ── Download ──
async function downloadAudio(format) {
  if (!currentAudioUrl) return alert('No audio to download');
  const bakedUrl = await bakeAudio(currentAudioUrl);
  const url = `/api/download/${format}?audio_url=${encodeURIComponent(bakedUrl)}`;
  const a = document.createElement('a');
  a.href = url;
  a.download = '';
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
}

// ── Voice Previews ──
let previewAudioEl = null;
async function previewVoice(name) {
  if (!previewAudioEl) {
    previewAudioEl = document.getElementById('preview-audio');
    previewAudioEl.loop = true;
  }
  previewAudioEl.pause();
  previewAudioEl.currentTime = 0;

  try {
    const r = await fetch('/api/preview/' + name);
    const d = await r.json();
    if (d.error) { alert('Preview error: ' + d.error); return; }
    previewAudioEl.src = d.audio_url + '?t=' + Date.now();
    previewAudioEl.play();
  } catch(e) { alert('Preview failed'); }
}

function stopPreview() {
  if (previewAudioEl) { previewAudioEl.pause(); previewAudioEl.currentTime = 0; }
}

// ── Projects ──
async function saveProject() {
  const name = document.getElementById('project-name').value.trim();
  if (!name) return alert('Enter a project name');

  const engine = document.querySelector('input[name="engine"]:checked').value;
  const resp = await fetch('/api/projects', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({
      name,
      script: document.getElementById('gen-text').value,
      engine,
      voice: document.getElementById('kokoro-voice').value,
      ref_file_id: currentUploadId,
      ref_text: document.getElementById('ref-text').value,
      audio_url: currentAudioUrl,
      tuning: {
        pace: parseFloat(document.getElementById('s-pace')?.value || '1.0'),
        playback_pace: parseFloat(document.getElementById('s-pace-live')?.value || '1.0'),
        exaggeration: parseFloat(document.getElementById('s-exag-num')?.value || '0.5'),
        cfg_weight: parseFloat(document.getElementById('s-cfg-num')?.value || '0.5'),
        temperature: parseFloat(document.getElementById('s-temp-num')?.value || '0.8'),
      },
      post_processing: {
        bass: parseFloat(document.getElementById('s-bass')?.value || '0'),
        mid: parseFloat(document.getElementById('s-mid')?.value || '0'),
        treble: parseFloat(document.getElementById('s-treble')?.value || '0'),
        warmth: parseFloat(document.getElementById('s-warmth')?.value || '0'),
        brightness: parseFloat(document.getElementById('s-bright')?.value || '0'),
        compression: parseFloat(document.getElementById('s-comp')?.value || '4'),
        volume: parseFloat(document.getElementById('s-volume')?.value || '1.0'),
      },
    })
  });
  refreshProjectDropdown();
}

async function loadProject(id) {
  const r = await fetch('/api/projects/' + id);
  const p = await r.json();
  if (p.error) return alert(p.error);

  document.getElementById('gen-text').value = p.script || '';
  document.getElementById('gen-text').classList.remove('hidden');
  document.getElementById('karaoke-display').classList.add('hidden');

  if (p.engine === 'kokoro') {
    document.querySelector('input[name="engine"][value="kokoro"]').checked = true;
    document.getElementById('kokoro-voice').value = p.voice || 'af_heart';
    document.getElementById('kokoro-selected').style.display = 'flex';
    document.getElementById('kokoro-selected-name').textContent = p.voice || 'af_heart';
  } else {
    document.querySelector('input[name="engine"][value="f5"]').checked = true;
    document.getElementById('kokoro-selected').style.display = 'none';
    if (p.ref_text) document.getElementById('ref-text').value = p.ref_text;
    if (p.ref_file_id) currentUploadId = p.ref_file_id;
  }

  if (p.tuning) {
    const map = {pace:'s-pace', exaggeration:'s-exag-num', cfg_weight:'s-cfg-num', temperature:'s-temp-num'};
    Object.entries(p.tuning).forEach(([k, v]) => {
      const el = document.getElementById(map[k]);
      if (el) { el.value = v; el.dispatchEvent(new Event('input')); }
    });
    if (p.tuning.playback_pace) {
      const pl = document.getElementById('s-pace-live');
      const pn = document.getElementById('s-pace-live-num');
      if (pl) pl.value = p.tuning.playback_pace;
      if (pn) pn.value = p.tuning.playback_pace;
    }
  }
  if (p.post_processing) {
    const map = {bass:'s-bass', mid:'s-mid', treble:'s-treble', warmth:'s-warmth',
                 brightness:'s-bright', compression:'s-comp', volume:'s-volume'};
    Object.entries(p.post_processing).forEach(([k, v]) => {
      const el = document.getElementById(map[k]);
      if (el) { el.value = v; el.dispatchEvent(new Event('input')); }
    });
  }

  if (p.audio_url) {
    currentAudioUrl = p.audio_url;
    const el = audioEl();
    el.src = p.audio_url + '?t=' + Date.now();
    document.getElementById('player-section').classList.remove('hidden');
    document.getElementById('btn-save').disabled = false;
  }

  document.getElementById('project-name').value = p.name || '';
}

async function deleteProject(id) {
  if (!confirm('Delete this project?')) return;
  await fetch('/api/projects/' + id, {method: 'DELETE'});
  const el = document.querySelector(`[data-project-id="${id}"]`);
  if (el) el.remove();
}

// ── Library ──
function useKokoroVoice(name) {
  document.querySelector('input[name="engine"][value="kokoro"]').checked = true;
  document.getElementById('kokoro-voice').value = name;
  document.getElementById('kokoro-selected').style.display = 'flex';
  document.getElementById('kokoro-selected-name').textContent = name;
}
async function useClonedVoice(id) {
  document.querySelector('input[name="engine"][value="f5"]').checked = true;
  document.getElementById('kokoro-voice').classList.add('hidden');
  document.getElementById('upload-section').classList.remove('hidden');

  const r = await fetch('/api/voices/' + id + '/use');
  const d = await r.json();
  if (d.error) { alert(d.error); return; }

  currentUploadId = d.ref_file_id;
  document.getElementById('upload-name').textContent = d.settings.name || id;
  document.getElementById('upload-dur').textContent = 'saved voice';
  document.getElementById('upload-status').classList.remove('hidden');
  document.getElementById('btn-transcribe').disabled = false;

  if (d.settings.ref_text) document.getElementById('ref-text').value = d.settings.ref_text;

  // Restore tuning knobs
  if (d.settings.tuning) {
    const map = {
      exaggeration: 's-exag-num', cfg_weight: 's-cfg-num', temperature: 's-temp-num',
      generation_pace: 's-pace', playback_pace: 's-pace-live',
    };
    Object.entries(d.settings.tuning).forEach(([k, v]) => {
      const el = document.getElementById(map[k]);
      if (el) { el.value = v; el.dispatchEvent(new Event('input')); }
    });
    if (d.settings.tuning.playback_pace) {
      const pn = document.getElementById('s-pace-live-num');
      if (pn) pn.value = d.settings.tuning.playback_pace;
    }
  }
  if (d.settings.post_processing) {
    const map = {
      bass: 's-bass', mid: 's-mid', treble: 's-treble',
      warmth: 's-warmth', brightness: 's-bright',
      compression: 's-comp', volume: 's-volume',
      reverb: 's-reverb', delay: 's-delay', chorus: 's-chorus',
    };
    Object.entries(d.settings.post_processing).forEach(([k, v]) => {
      const el = document.getElementById(map[k]);
      if (el) { el.value = v; el.dispatchEvent(new Event('input')); }
    });
    if (d.settings.post_processing.default_preset && presetsCache) {
      applyPreset(d.settings.post_processing.default_preset);
    }
  }
}
async function deleteVoice(id) {
  if (!confirm('Delete this cloned voice?')) return;
  await fetch('/api/voices/' + id, { method: 'DELETE' });
  const el = document.querySelector(`[data-voice-id="${id}"]`);
  if (el) el.remove();
}

// ── Effects Presets ──
let currentPreset = null;
let presetsCache = null;

async function loadPresets() {
  try {
    const r = await fetch('/api/presets');
    const d = await r.json();
    presetsCache = d.presets;
    renderPresetChips(d.presets);
  } catch (e) {}
}

function renderPresetChips(presets) {
  const container = document.getElementById('preset-chips');
  if (!container) return;
  let html = '';
  for (const [id, p] of Object.entries(presets)) {
    if (p.builtin) continue;
    const active = currentPreset === id;
    const cls = active
      ? 'bg-brand-600 text-white border border-brand-500'
      : 'bg-surface text-gray-400 border border-gray-600 hover:border-brand-500 hover:text-brand-400';
    const label = p.label || id;
    html += '<button class="preset-chip text-xs px-2 py-0.5 rounded-full transition ' + cls + '" data-preset="' + id + '">' + label + ' <span class="ml-1 text-red-500/50 hover:text-red-400 cursor-pointer" data-del="' + id + '">&times;</span></button>';
  }
  container.innerHTML = html;
  container.querySelectorAll('[data-preset]').forEach(btn => {
    btn.addEventListener('click', () => applyPreset(btn.dataset.preset));
  });
  container.querySelectorAll('[data-del]').forEach(span => {
    span.addEventListener('click', e => { e.stopPropagation(); deletePreset(span.dataset.del); });
  });
}

function applyPreset(presetId) {
  if (!presetsCache || !presetsCache[presetId]) return;
  const p = presetsCache[presetId];
  currentPreset = presetId;

  const paramMap = {
    warmth_db: 's-warmth',
    brightness_db: 's-bright',
    compression_ratio: 's-comp',
  };

  Object.entries(paramMap).forEach(([key, sliderId]) => {
    if (p[key] !== undefined) {
      const slider = document.getElementById(sliderId);
      const num = document.getElementById(sliderId + '-num');
      if (slider) { slider.value = p[key]; if (KNOBS[sliderId]) KNOBS[sliderId].apply(p[key]); }
      if (num) num.value = p[key];
    }
  });

  if (p.remove_silence !== undefined) {
    const cs = document.getElementById('c-silence');
    if (cs) cs.checked = p.remove_silence;
  }

  renderPresetChips(presetsCache);
}

async function saveCurrentAsPreset() {
  const name = prompt('Preset name:');
  if (!name || !name.trim()) return;
  const params = {
    name: name.trim(),
    warmth_db: parseFloat(document.getElementById('s-warmth')?.value || '0'),
    brightness_db: parseFloat(document.getElementById('s-bright')?.value || '0'),
    compression_ratio: parseFloat(document.getElementById('s-comp')?.value || '4'),
    pitch_semitones: 0,
    remove_silence: document.getElementById('c-silence')?.checked || false,
    reverb_mix: parseFloat(document.getElementById('s-reverb')?.value || '0'),
    reverb_decay: 0.3,
    delay_ms: parseFloat(document.getElementById('s-delay')?.value || '0'),
    delay_feedback: 0.3,
    chorus_depth: parseFloat(document.getElementById('s-chorus')?.value || '0'),
    chorus_rate: 1.5,
  };
  try {
    const r = await fetch('/api/presets', {
      method: 'POST', headers: {'Content-Type':'application/json'},
      body: JSON.stringify(params),
    });
    const d = await r.json();
    if (d.error) { alert(d.error); return; }
    await loadPresets();
    currentPreset = d.id;
    renderPresetChips(presetsCache);
  } catch (e) { alert('Save failed'); }
}

async function deletePreset(id) {
  if (!confirm('Delete preset "' + id + '"?')) return;
  await fetch('/api/presets/' + id, { method: 'DELETE' });
  if (currentPreset === id) currentPreset = null;
  await loadPresets();
}

document.addEventListener('DOMContentLoaded', () => {
  loadPresets();
  const btnRewrite = document.getElementById('btn-rewrite');
  const btnCompose = document.getElementById('btn-compose');
  if (btnRewrite) btnRewrite.addEventListener('click', rewriteScript);
  if (btnCompose) btnCompose.addEventListener('click', composeScript);
});

// ── LLM Features: Refine, Rewrite, Compose ──
async function refineText(text) {
  const r = await fetch('/api/llm/refine', {
    method: 'POST', headers: {'Content-Type':'application/json'},
    body: JSON.stringify({ text }),
  });
  const d = await r.json();
  if (d.error) throw new Error(d.error);
  return d.refined;
}

async function rewriteScript() {
  const personality = document.getElementById('personality-text')?.value?.trim();
  if (!personality) return alert('Enter a personality description first');
  const genText = document.getElementById('gen-text').value.trim();
  if (!genText) return alert('Enter script text to rewrite');
  const status = document.getElementById('llm-status');
  status.textContent = 'Loading LLM & rewriting (first time may download model)...';
  status.className = 'mt-1.5 text-xs text-brand-400';
  status.classList.remove('hidden');
  try {
    const r = await fetch('/api/llm/rewrite', {
      method: 'POST', headers: {'Content-Type':'application/json'},
      body: JSON.stringify({ text: genText, personality }),
    });
    const d = await r.json();
    if (d.error) {
      status.textContent = 'LLM error: ' + d.error;
      status.className = 'mt-1.5 text-xs text-red-400';
      return;
    }
    document.getElementById('gen-text').value = d.rewritten;
    status.textContent = 'Script rewritten in character';
    status.className = 'mt-1.5 text-xs text-green-400';
    setTimeout(() => status.classList.add('hidden'), 5000);
  } catch (e) {
    status.textContent = 'Rewrite failed: ' + e.message;
    status.className = 'mt-1.5 text-xs text-red-400';
  }
}

async function composeScript() {
  const personality = document.getElementById('personality-text')?.value?.trim();
  if (!personality) return alert('Enter a personality description first');
  const status = document.getElementById('llm-status');
  status.textContent = 'Loading LLM & composing (first time may download model)...';
  status.className = 'mt-1.5 text-xs text-brand-400';
  status.classList.remove('hidden');
  try {
    const context = document.getElementById('gen-text').value.trim();
    const r = await fetch('/api/llm/compose', {
      method: 'POST', headers: {'Content-Type':'application/json'},
      body: JSON.stringify({ personality, context }),
    });
    const d = await r.json();
    if (d.error) {
      status.textContent = 'LLM error: ' + d.error;
      status.className = 'mt-1.5 text-xs text-red-400';
      return;
    }
    const ta = document.getElementById('gen-text');
    ta.value = ta.value ? ta.value + '\n' + d.composed : d.composed;
    status.textContent = 'Composed in character';
    status.className = 'mt-1.5 text-xs text-green-400';
    setTimeout(() => status.classList.add('hidden'), 5000);
  } catch (e) {
    status.textContent = 'Compose failed: ' + e.message;
    status.className = 'mt-1.5 text-xs text-red-400';
  }
}

// ── Save ──
document.getElementById('btn-save').addEventListener('click', async () => {
  const name = document.getElementById('save-name').value.trim();
  if (!name) return alert('Enter a voice name');
  const btn = document.getElementById('btn-save');
  btn.disabled = true; btn.textContent = 'Baking effects...';
  const livePace = parseFloat(document.getElementById('s-pace-live').value);
  try {
    const bakedUrl = currentAudioUrl ? await bakeAudio(currentAudioUrl) : currentAudioUrl;
    btn.textContent = 'Saving...';
    await fetch('/api/save-to-library', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        name, ref_file_id: currentUploadId,
        ref_text: document.getElementById('ref-text').value,
        audio_url: bakedUrl, seed: currentSeed,
        tuning: {
          speed: livePace,
          generation_pace: parseFloat(document.getElementById('s-pace').value),
          playback_pace: livePace,
          exaggeration: parseFloat(document.getElementById('s-exag-num').value),
          cfg_weight: parseFloat(document.getElementById('s-cfg-num').value),
          temperature: parseFloat(document.getElementById('s-temp-num').value),
          remove_silence: document.getElementById('c-silence').checked,
        },
        post_processing: {
          bass: parseFloat(document.getElementById('s-bass').value),
          mid: parseFloat(document.getElementById('s-mid').value),
          treble: parseFloat(document.getElementById('s-treble').value),
          warmth: parseFloat(document.getElementById('s-warmth').value),
          brightness: parseFloat(document.getElementById('s-bright').value),
          compression: parseFloat(document.getElementById('s-comp').value),
          volume: parseFloat(document.getElementById('s-volume').value),
          reverb: parseFloat(document.getElementById('s-reverb')?.value || '0'),
          delay: parseFloat(document.getElementById('s-delay')?.value || '0'),
          chorus: parseFloat(document.getElementById('s-chorus')?.value || '0'),
          default_preset: currentPreset || null,
        },
      })
    });
    const status = document.getElementById('save-status');
    status.textContent = 'Saved (effects baked in)'; status.classList.remove('hidden'); status.className = 'mt-1 text-xs text-green-400';
    setTimeout(() => { status.classList.add('hidden'); location.reload(); }, 2000);
  } catch (e) { alert('Save failed'); }
  btn.textContent = 'Save'; btn.disabled = false;
});

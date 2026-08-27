/* Cadence Waveform Editor — wavesurfer.js integration with per-region controls */

let ws = null;
let regionPlugin = null;
let activeRegion = null;
let regionSettings = []; // {id, start, end, text, voice, settings}

async function initWaveform(audioUrl) {
  const WaveSurfer = (await import('https://unpkg.com/wavesurfer.js@7/dist/wavesurfer.esm.js')).default;
  const RegionsModule = (await import('https://unpkg.com/wavesurfer.js@7/dist/plugins/regions.esm.js')).default;

  const container = document.getElementById('waveform');
  container.innerHTML = '';

  if (ws) { ws.destroy(); ws = null; }

  regionPlugin = RegionsModule.create();

  const existingEl = document.getElementById('audio-el');
  existingEl.src = audioUrl;

  ws = WaveSurfer.create({
    container: '#waveform',
    waveColor: '#4b5563',
    progressColor: '#f97316',
    cursorColor: '#fb923c',
    cursorWidth: 2,
    height: 60,
    barWidth: 2,
    barGap: 1,
    barRadius: 2,
    normalize: true,
    media: existingEl,
    plugins: [regionPlugin],
    mediaControls: false,
  });

  ws.on('ready', () => {
    if (typeof ensureAudioChain === 'function') ensureAudioChain();
    updateWaveTime();
  });

  ws.on('timeupdate', (t) => {
    updateWaveTime();
    updateKnobsForTime(t);
    if (typeof highlightWordAtTime === 'function') highlightWordAtTime(t);
  });

  ws.on('play', () => {
    document.getElementById('wave-play-icon').innerHTML = '<rect x="6" y="5" width="4" height="14" rx="1"/><rect x="14" y="5" width="4" height="14" rx="1"/>';
  });

  ws.on('pause', () => {
    document.getElementById('wave-play-icon').innerHTML = '<polygon points="7,4 20,12 7,20"/>';
  });

  ws.on('finish', () => {
    document.getElementById('wave-play-icon').innerHTML = '<polygon points="7,4 20,12 7,20"/>';
  });

  // Region selection — drag on waveform to select
  regionPlugin.enableDragSelection({
    color: 'rgba(249, 115, 22, 0.15)',
  });

  regionPlugin.on('region-created', (region) => {
    // Remove previous selection regions (keep only one)
    regionPlugin.getRegions().forEach(r => {
      if (r.id !== region.id) r.remove();
    });
    selectRegion(region);
  });

  regionPlugin.on('region-clicked', (region, e) => {
    e.stopPropagation();
    selectRegion(region);
  });

  // Add segment regions from word timestamps if available
  if (typeof wordTimings !== 'undefined' && wordTimings.length) {
    addSegmentMarkers();
  }
}

function selectRegion(region) {
  activeRegion = region;
  region.setOptions({ color: 'rgba(249, 115, 22, 0.2)' });

  // Activate region buttons
  document.getElementById('btn-region-edit').disabled = false;
  document.getElementById('btn-region-edit').className = 'text-xs text-brand-400 px-2 py-0.5 rounded border border-brand-500/50 hover:bg-brand-500/10 transition';
  document.getElementById('btn-region-voice').disabled = false;
  document.getElementById('btn-region-voice').className = 'text-xs text-brand-400 px-2 py-0.5 rounded border border-brand-500/50 hover:bg-brand-500/10 transition';
  document.getElementById('btn-region-retry').disabled = false;
  document.getElementById('btn-region-retry').className = 'text-xs text-brand-400 px-2 py-0.5 rounded border border-brand-500/50 hover:bg-brand-500/10 transition';
  document.getElementById('region-label').classList.remove('hidden');
  document.getElementById('region-label').textContent =
    `${formatTime(region.start)} — ${formatTime(region.end)}`;

  // Lock audio controls to this region
  lockControlsToRegion(region);
}

function deselectRegion() {
  if (activeRegion) {
    activeRegion.remove();
    activeRegion = null;
  }
  // Gray out buttons
  ['btn-region-edit', 'btn-region-voice', 'btn-region-retry'].forEach(id => {
    const el = document.getElementById(id);
    el.disabled = true;
    el.className = 'text-xs text-gray-600 px-2 py-0.5 rounded border border-gray-700 transition disabled:opacity-30';
  });
  document.getElementById('region-label').classList.add('hidden');
  document.getElementById('region-edit-panel').classList.add('hidden');
  unlockControls();
}

function lockControlsToRegion(region) {
  // Find existing settings for this region or create defaults
  const existing = regionSettings.find(s =>
    Math.abs(s.start - region.start) < 0.1 && Math.abs(s.end - region.end) < 0.1
  );

  if (existing) {
    // Apply saved settings to knobs
    applySettingsToKnobs(existing.settings);
  }

  // Mark controls as region-locked
  const header = document.querySelector('[class*="AUDIO CONTROLS"]') ||
    document.querySelector('h2');
}

function unlockControls() {
  // Reset knobs to global defaults
  if (typeof resetKnobs === 'function') resetKnobs();
}

function updateKnobsForTime(currentTime) {
  // Find if we're in a modified region
  const region = regionSettings.find(s => currentTime >= s.start && currentTime < s.end);
  if (region && region.settings) {
    applySettingsToKnobs(region.settings, true); // true = visual only, don't trigger events
  }
}

function applySettingsToKnobs(settings, visualOnly) {
  if (!settings) return;
  const map = {
    bass: 's-bass', mid: 's-mid', treble: 's-treble',
    warmth: 's-warmth', brightness: 's-bright',
    compression: 's-comp', volume: 's-volume',
  };
  Object.entries(settings).forEach(([key, val]) => {
    const sliderId = map[key];
    if (!sliderId) return;
    const slider = document.getElementById(sliderId);
    const num = document.getElementById(sliderId + '-num');
    if (slider) slider.value = val;
    if (num) num.value = val;
    if (!visualOnly && typeof KNOBS !== 'undefined' && KNOBS[sliderId]) {
      KNOBS[sliderId](val);
    }
  });
}

function saveRegionSettings() {
  if (!activeRegion) return;
  const settings = {
    bass: parseFloat(document.getElementById('s-bass')?.value || '0'),
    mid: parseFloat(document.getElementById('s-mid')?.value || '0'),
    treble: parseFloat(document.getElementById('s-treble')?.value || '0'),
    warmth: parseFloat(document.getElementById('s-warmth')?.value || '0'),
    brightness: parseFloat(document.getElementById('s-bright')?.value || '0'),
    compression: parseFloat(document.getElementById('s-comp')?.value || '4'),
    volume: parseFloat(document.getElementById('s-volume')?.value || '1'),
  };

  const existing = regionSettings.findIndex(s =>
    Math.abs(s.start - activeRegion.start) < 0.1 && Math.abs(s.end - activeRegion.end) < 0.1
  );

  const entry = {
    start: activeRegion.start,
    end: activeRegion.end,
    settings,
  };

  if (existing >= 0) {
    regionSettings[existing] = { ...regionSettings[existing], ...entry };
  } else {
    regionSettings.push(entry);
  }

  // Mark the region visually as modified
  activeRegion.setOptions({ color: 'rgba(249, 115, 22, 0.3)' });
}

function addSegmentMarkers() {
  if (!regionPlugin || !wordTimings || !wordTimings.length) return;

  // Find voice change boundaries
  let lastVoice = null;
  for (const w of wordTimings) {
    if (w.voice && w.voice !== lastVoice) {
      if (lastVoice !== null) {
        regionPlugin.addRegion({
          start: w.start,
          end: w.start + 0.01,
          color: 'rgba(249, 115, 22, 0.5)',
          drag: false,
          resize: false,
        });
      }
      lastVoice = w.voice;
    }
  }
}

// ── Player controls ──
function toggleWavePlay() {
  if (!ws) return;
  ws.playPause();
}

function updateWaveTime() {
  if (!ws) return;
  const cur = ws.getCurrentTime();
  const dur = ws.getDuration();
  document.getElementById('wave-time').textContent =
    `${formatTime(cur)} / ${formatTime(dur)}`;
}

function formatTime(s) {
  if (!s || isNaN(s)) return '0:00';
  return Math.floor(s / 60) + ':' + String(Math.floor(s % 60)).padStart(2, '0');
}

// ── Region editing ──
function editRegionText() {
  if (!activeRegion) return;
  const panel = document.getElementById('region-edit-panel');
  panel.classList.remove('hidden');

  // Find the text for this region from word timings
  let regionText = '';
  if (typeof wordTimings !== 'undefined') {
    regionText = wordTimings
      .filter(w => w.start >= activeRegion.start - 0.05 && w.end <= activeRegion.end + 0.15)
      .map(w => w.word)
      .join(' ');
  }
  document.getElementById('region-text').value = regionText;

  // Populate voice selector if not already done
  const voiceSel = document.getElementById('region-voice-select');
  if (voiceSel && voiceSel.options.length <= 1) {
    fetch('/api/voices').then(r => r.json()).then(data => {
      let html = '<option value="">Same voice</option>';
      for (const [group, voices] of Object.entries(data.kokoro || {})) {
        html += `<optgroup label="${group}">`;
        for (const v of voices) html += `<option value="${v}">${v}</option>`;
        html += '</optgroup>';
      }
      if (data.cloned && data.cloned.length) {
        html += '<optgroup label="Cloned">';
        for (const v of data.cloned) html += `<option value="${v.id}">${v.name}</option>`;
        html += '</optgroup>';
      }
      voiceSel.innerHTML = html;
    });
  }
}

function closeRegionEdit() {
  document.getElementById('region-edit-panel').classList.add('hidden');
}

async function changeRegionVoice() {
  editRegionText(); // Opens the panel which has the voice selector
}

async function retryRegion() {
  if (!activeRegion) return;
  let regionText = '';
  if (typeof wordTimings !== 'undefined') {
    regionText = wordTimings
      .filter(w => w.start >= activeRegion.start - 0.05 && w.end <= activeRegion.end + 0.15)
      .map(w => w.word)
      .join(' ');
  }
  if (!regionText) {
    // Fall back to showing edit panel
    editRegionText();
    return;
  }

  // Directly regenerate with same text
  document.getElementById('region-text').value = regionText;
  await applyRegionEdit();
}

async function applyRegionEdit() {
  if (!activeRegion) return alert('No region selected');
  const text = document.getElementById('region-text').value.trim();
  if (!text) return alert('Enter text for this section');

  const voiceSelect = document.getElementById('region-voice-select');
  const selectedVoice = voiceSelect ? voiceSelect.value : '';

  const btn = document.querySelector('[onclick="applyRegionEdit()"]');
  btn.textContent = 'Regenerating...'; btn.disabled = true;

  try {
    const body = {
      audio_url: typeof currentAudioUrl !== 'undefined' ? currentAudioUrl : '',
      start: activeRegion.start,
      end: activeRegion.end,
      text: text,
      voice: selectedVoice || (typeof currentVoice !== 'undefined' ? currentVoice : 'af_heart'),
      engine: typeof currentEngine !== 'undefined' ? currentEngine : 'kokoro',
      ref_file_id: typeof currentUploadId !== 'undefined' ? currentUploadId : null,
    };

    const r = await fetch('/api/generate/region', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    const d = await r.json();
    if (d.error) { alert('Region edit error: ' + d.error); return; }

    // Update the audio URL and reload waveform
    if (typeof currentAudioUrl !== 'undefined') currentAudioUrl = d.audio_url;

    // Update word timings if returned
    if (d.words && d.words.length && typeof showKaraokeFromTimestamps === 'function') {
      showKaraokeFromTimestamps(d.words);
    }

    // Reload waveform with new audio
    await initWaveform(d.audio_url + '?t=' + Date.now());
    closeRegionEdit();
    deselectRegion();

  } catch (e) {
    alert('Region edit failed: ' + e.message);
  }
  btn.textContent = 'Regenerate Section'; btn.disabled = false;
}

// Export for use by other scripts
window.initWaveform = initWaveform;
window.toggleWavePlay = toggleWavePlay;
window.editRegionText = editRegionText;
window.changeRegionVoice = changeRegionVoice;
window.retryRegion = retryRegion;
window.applyRegionEdit = applyRegionEdit;
window.closeRegionEdit = closeRegionEdit;
window.deselectRegion = deselectRegion;
window.saveRegionSettings = saveRegionSettings;

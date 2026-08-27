/* Cadence — Settings page. Reads/writes owner config via /api/settings so a
   non-technical owner can configure the app without editing any files. */

const DEVICE_OPTS = [
  ['auto', 'Automatic (GPU if available)'],
  ['cpu', 'CPU only'],
  ['cuda', 'GPU'],
  ['cuda:0', 'GPU 0'],
  ['cuda:1', 'GPU 1'],
];
let FIELDS = [];

const el = (t, c, h) => { const e = document.createElement(t); if (c) e.className = c; if (h != null) e.innerHTML = h; return e; };
const val = k => { const n = document.querySelector(`[data-key="${k}"]`); if (!n) return undefined; return n.type === 'checkbox' ? (n.checked ? 'true' : 'false') : n.value; };

function control(f) {
  const base = 'bg-surface border border-gray-700 rounded-lg px-3 py-1.5 text-sm text-gray-200 focus:border-brand-500 focus:outline-none';
  if (f.kind === 'bool') {
    const l = el('label', 'flex items-center gap-2 cursor-pointer');
    const cb = el('input'); cb.type = 'checkbox'; cb.dataset.key = f.key; cb.className = 'accent-brand-600'; cb.checked = String(f.value).toLowerCase() === 'true';
    l.append(cb, el('span', 'text-sm text-gray-300', f.label)); return l;
  }
  const wrap = el('div', 'flex flex-col gap-1');
  wrap.append(el('label', 'text-xs text-gray-400', f.label + (f.restart ? ' <span class="text-amber-500/70">(needs restart)</span>' : '')));
  let input;
  if (f.kind === 'device') {
    input = el('select', base + ' w-full');
    for (const [v, label] of DEVICE_OPTS) { const o = el('option', null, label); o.value = v; if (v === f.value) o.selected = true; input.append(o); }
  } else {
    input = el('input', base + ' w-full'); input.type = f.kind === 'int' ? 'number' : 'text'; input.value = f.value;
    if (f.key === 'CADENCE_CONVERSATION_MODEL') input.setAttribute('list', 'ollama-models-list');
  }
  input.dataset.key = f.key;
  wrap.append(input);
  if (f.overridden_by_env) wrap.append(el('p', 'text-[11px] text-amber-500/70', 'Currently set by an environment variable — saving here overrides it.'));
  if (f.key === 'CADENCE_OLLAMA_URL') {
    const row = el('div', 'flex items-center gap-2 mt-1');
    const btn = el('button', 'text-xs px-2 py-1 rounded border border-gray-600 text-gray-300 hover:border-brand-500'); btn.textContent = 'Detect models'; btn.type = 'button';
    const stat = el('span', 'text-xs text-gray-500'); stat.id = 'ollama-detect-status';
    btn.addEventListener('click', () => detectModels(stat));
    row.append(btn, stat); wrap.append(row);
    wrap.append(Object.assign(document.createElement('datalist'), { id: 'ollama-models-list' }));
  }
  return wrap;
}

async function detectModels(stat) {
  stat.textContent = 'checking…'; stat.className = 'text-xs text-gray-500';
  const url = val('CADENCE_OLLAMA_URL') || '';
  try {
    const d = await (await fetch('/api/settings/ollama-models?url=' + encodeURIComponent(url))).json();
    const list = document.getElementById('ollama-models-list');
    if (list) list.innerHTML = (d.models || []).map(m => `<option value="${m}">`).join('');
    if (d.models && d.models.length) { stat.textContent = `✓ reachable — ${d.models.length} model(s)`; stat.className = 'text-xs text-emerald-400'; }
    else if (d.reachable) { stat.textContent = 'reachable, but no models installed (run: ollama pull <model>)'; stat.className = 'text-xs text-amber-400'; }
    else { stat.textContent = '✗ not reachable at that URL'; stat.className = 'text-xs text-red-400'; }
  } catch { stat.textContent = 'check failed'; stat.className = 'text-xs text-red-400'; }
}

function render() {
  const root = document.getElementById('settings-groups'); root.innerHTML = '';
  const groups = [...new Set(FIELDS.map(f => f.group))];
  for (const g of groups) {
    const node = document.getElementById('group-tpl').content.cloneNode(true);
    node.querySelector('.group-title').textContent = g;
    const box = node.querySelector('.group-fields');
    FIELDS.filter(f => f.group === g).forEach(f => box.append(control(f)));
    root.append(node);
  }
}

async function loadSettings() {
  try {
    const d = await (await fetch('/api/settings')).json();
    FIELDS = d.fields || [];
    render();
    const list = document.getElementById('ollama-models-list');
    if (list && d.ollama_models) list.innerHTML = d.ollama_models.map(m => `<option value="${m}">`).join('');
  } catch { document.getElementById('settings-status').textContent = 'Failed to load settings.'; }
  document.getElementById('settings-loading').remove();
}

async function saveSettings() {
  const status = document.getElementById('settings-status');
  const payload = {}; FIELDS.forEach(f => { const v = val(f.key); if (v !== undefined) payload[f.key] = v; });
  status.textContent = 'Saving…'; status.className = 'text-sm text-gray-400';
  try {
    const d = await (await fetch('/api/settings', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) })).json();
    if (d.error) { status.textContent = d.error; status.className = 'text-sm text-red-400'; return; }
    status.textContent = 'Saved.'; status.className = 'text-sm text-emerald-400';
    document.getElementById('restart-banner').classList.toggle('hidden', !d.needs_restart);
    loadSettings();
  } catch (e) { status.textContent = 'Save failed: ' + e.message; status.className = 'text-sm text-red-400'; }
}

document.addEventListener('DOMContentLoaded', () => {
  if (!document.getElementById('settings-groups')) return;
  loadSettings();
  document.getElementById('settings-save').addEventListener('click', saveSettings);
});

// Studio lồng tiếng — chép từ ClipForge web/js/studio.js (545be41); API đổi sang /api/studio/…, theme dùng chung omni.theme.
const $ = s => document.querySelector(s);
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const fmt = t => { t = Math.max(0, t || 0); const m = Math.floor(t / 60), s = t - m * 60; return `${String(m).padStart(2,'0')}:${s.toFixed(1).padStart(4,'0')}`; };
const store = { get(k, d){ try { const v = localStorage.getItem('vns.' + k); return v === null ? d : JSON.parse(v); } catch { return d; } },
                set(k, v){ try { localStorage.setItem('vns.' + k, JSON.stringify(v)); } catch {} } };

function setTheme(theme){
  const value = theme === 'light' ? 'light' : 'dark';
  document.body.dataset.theme = value;
  const next = value === 'dark' ? '\u0073\u00e1\u006e\u0067' : '\u0074\u1ed1\u0069';
  $('#themeToggle').innerHTML = `<span class="theme-icon">${value === 'dark' ? '\u2600' : '\u263E'}</span><span class="theme-label">${value === 'dark' ? '\u0053\u00e1\u006e\u0067' : '\u0054\u1ed1\u0069'}</span>`;
  $('#themeToggle').title = `Chuy\u1ec3n sang giao di\u1ec7n ${next}`;
  $('#themeToggle').setAttribute('aria-label', `Chuy\u1ec3n sang giao di\u1ec7n ${next}`);
  try { localStorage.setItem('omni.theme', value); } catch {}
}
// Dùng chung key với trang chính và lưu chuỗi thô (không qua store/JSON). Bản cũ của Studio từng ghi "dark" có ngoặc kép;
// trang chính coi giá trị lạ là sáng nên quy về sáng, đúng với giao diện người dùng đang thấy.
function savedTheme(){
  try { const t = localStorage.getItem('omni.theme'); return t === 'light' || t === 'dark' ? t : t ? 'light' : 'dark'; } catch { return 'dark'; }
}
setTheme(savedTheme());
$('#themeToggle').onclick = () => setTheme(document.body.dataset.theme === 'dark' ? 'light' : 'dark');


const KIND_NAME = { video: 'file video', sub: 'file phụ đề (.srt/.vtt)', bgm: 'file nhạc', bg: 'file âm thanh' };
const VIDEO_EXT = ['mp4','mov','mkv','webm','avi','m4v'], AUDIO_EXT = ['mp3','wav','m4a','ogg','aac','flac'], SUB_EXT = ['srt','vtt'];
const S = { voices: [], voice: null, video: null, music: [], msel: -1, bg: null, subName: null, cues: [], sel: -1,
            previewDur: 0, t: 0, playing: false, zoom: 60, previewReady: false, lang: null, cover: null, vsel: -1 };
const vid = $('#vid'), voiceAud = new Audio(), bgAud = new Audio(), sampleAud = new Audio();

// ── API ────────────────────────────────────────────────────────────────────────
async function api(path, opts = {}) {
  const r = await fetch(path, opts);
  if (!r.ok) { let m = r.statusText; try { const j = await r.json(); m = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail); } catch {} throw new Error(m); }
  return r.json();
}
const postJSON = (p, b) => api(p, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) });
async function upload(file) { const fd = new FormData(); fd.append('file', file); return api('/api/studio/upload', { method: 'POST', body: fd }); }

let busyCount = 0;
function status(msg, kind) {
  const el = $('#status'); $('#statusText').textContent = msg;
  el.classList.toggle('busy', kind === 'busy'); el.classList.toggle('err', kind === 'err');
}
async function task(msg, fn, done) {
  busyCount++; status(msg, 'busy');
  try { const r = await fn(); if (--busyCount === 0) status(done || 'Sẵn sàng'); return r; }
  catch (e) { busyCount--; status('⚠️ ' + e.message, 'err'); throw e; }
}

// ── Tabs ──────────────────────────────────────────────────────────────────────
document.querySelectorAll('[data-tabs]').forEach(tabs => tabs.addEventListener('click', e => {
  const b = e.target.closest('button[data-pane]'); if (!b) return;
  tabs.querySelectorAll('button').forEach(x => x.classList.toggle('on', x === b));
  tabs.parentElement.querySelectorAll(':scope > .pane').forEach(p => p.classList.toggle('on', p.id === b.dataset.pane));
  document.querySelectorAll('[data-studio-target]').forEach(x => x.classList.toggle('on', x.dataset.studioTarget === b.dataset.pane));
  store.set('tab.' + tabs.dataset.tabs, b.dataset.pane);
}));
document.addEventListener('click', e => {
  const button = e.target.closest('[data-studio-target]');
  if (!button) return;
  const pane = document.querySelector(`[data-pane="${button.dataset.studioTarget}"]`), main = $('#main');
  if (!pane) return;
  if (innerWidth <= 680) {
    const side = ['pMedia','pVoices','pText','pTrans'].includes(button.dataset.studioTarget) ? 'left' : 'right';
    const activeSamePane = pane.classList.contains('on'), wasOpen = main.classList.contains('mobile-' + side);
    main.classList.remove('mobile-left','mobile-right'); pane.click();
    if (!(wasOpen && activeSamePane)) main.classList.add('mobile-' + side);
  } else pane.click();
});
$('#center').addEventListener('click', () => {
  if (innerWidth <= 680) $('#main').classList.remove('mobile-left','mobile-right');
});
// Công tắc tính năng. translate = dịch video (tách giọng → nhận dạng → dịch bằng Ollama).
// Đang tạm tắt theo yêu cầu: code vẫn còn (translate_core.py, API /api/localize…), đổi thành true để bật lại.
const FEATURES = { translate: false };
document.body.classList.toggle('f-translate', FEATURES.translate);
for (const k of ['left', 'right']) { const t = store.get('tab.' + k); const b = t && [...document.querySelectorAll(`[data-pane="${t}"]`)].find(x => x.offsetParent); b && b.click(); }

// ── Files / media ─────────────────────────────────────────────────────────────
function slot(el, file, kind, icon, hint) {
  el.innerHTML = file
    ? `<div class="file"><span>${icon}</span><span class="nm" title="${esc(file.name)}">${esc(file.name)}</span>${file.duration ? `<span class="tag">${fmt(file.duration)}</span>` : ''}${file.count ? `<span class="tag">${file.count} ${file.unit || 'câu'}</span>` : ''}<button class="ghost" data-rm="${kind}" title="Gỡ">✕</button></div>`
    : `<div class="drop" data-pick="${kind}"><span class="ic">${icon}</span>${hint}</div>`;
}
function renderMedia() {
  $('#studioProjectName').textContent = S.video ? S.video.name : (S.subName || 'Chưa có video trong dự án');
  slot($('#videoSlot'), S.video, 'video', '🎞️', 'Chọn hoặc thả video');
  slot($('#subSlot'), S.subName ? { name: S.subName, count: S.cues.length } : (S.cues.length ? { name: 'Phụ đề đã sửa', count: S.cues.length } : null), 'sub', '💬', 'Chọn file .srt / .vtt');
  slot($('#bgmSlot'), S.music.length ? { name: [...new Set(S.music.map(c => c.f.name))].join(', '), count: S.music.length, unit: 'đoạn' } : null,
       'bgm', '🎵', 'Chọn nhạc nền (kéo, cắt trên timeline)');
  slot($('#bgSlot'), S.bg, 'bg', '🎼', 'Tự có sau khi dịch video');
  $('#dlSrtBtn').disabled = !S.cues.length;
}
let pickKind = null;
document.addEventListener('click', e => {
  const p = e.target.closest('[data-pick]'); const rm = e.target.closest('[data-rm]');
  if (p) { pickKind = p.dataset.pick; const f = $('#fileIn');
    f.accept = { video: VIDEO_EXT, sub: SUB_EXT, bgm: AUDIO_EXT, bg: AUDIO_EXT }[pickKind].map(x => '.' + x).join(','); f.click(); }
  if (rm) removeMedia(rm.dataset.rm);
});
$('#fileIn').addEventListener('change', e => { handleFiles([...e.target.files], pickKind); e.target.value = ''; });
$('#studioImportBtn').onclick = () => { pickKind = 'video'; $('#fileIn').accept = VIDEO_EXT.map(x => '.' + x).join(','); $('#fileIn').click(); };

function removeMedia(kind) {
  if (kind === 'video') { S.video = null; S.vsel = -1; vid.removeAttribute('src'); vid.load(); }
  if (kind === 'bgm') { if (S.music.length) snapshotMusic(); stopMusic(); S.music = []; S.msel = -1; }
  if (kind === 'bg') { S.bg = null; bgAud.removeAttribute('src'); }
  if (kind === 'sub') { S.cues = []; S.subName = null; S.sel = -1; voiceAud.removeAttribute('src'); S.previewReady = false; S.previewDur = 0; }
  renderAll();
}

async function handleFiles(files, hint) {
  for (const f of files) {
    const ext = f.name.split('.').pop().toLowerCase();
    const auto = SUB_EXT.includes(ext) ? 'sub' : VIDEO_EXT.includes(ext) ? 'video' : AUDIO_EXT.includes(ext) ? 'bgm' : null;
    let kind = auto;
    if (!auto) { status(`⚠️ Không hỗ trợ file ${f.name}`, 'err'); continue; }
    if (hint === 'bgm' && auto === 'video') kind = 'bgm';          // lấy tiếng của video làm nhạc nền
    else if (hint === 'bg' && auto !== 'sub') kind = 'bg';
    else if (hint && hint !== auto) { status(`⚠️ ${f.name} không phải ${KIND_NAME[hint]}`, 'err'); continue; }
    const info = await task(`Đang tải lên ${f.name}…`, () => upload(f));
    if (kind === 'video') {
      S.video = info; S.vsel = -1; vid.src = info.url; vid.load();
    } else if (kind === 'sub') {
      if (!info.cues || !info.cues.length) { status('⚠️ Không đọc được câu nào trong file phụ đề', 'err'); continue; }
      setCues(info.cues, f.name);
    } else if (kind === 'bg') {
      S.bg = info; bgAud.src = info.url;
    } else {
      addMusic(info);
    }
    renderAll();
  }
}
vid.addEventListener('loadedmetadata', () => {
  $('#screen').classList.toggle('wide', vid.videoWidth > vid.videoHeight);
  const gcd = (a, b) => b ? gcd(b, a % b) : a;
  const divisor = gcd(vid.videoWidth, vid.videoHeight);
  const orientation = vid.videoWidth > vid.videoHeight ? 'Ngang' : vid.videoWidth < vid.videoHeight ? 'Dọc' : 'Vuông';
  $('#studioFormat').textContent = `${vid.videoWidth / divisor}:${vid.videoHeight / divisor} · ${orientation}`;
  if (S.video && !S.video.duration) S.video.duration = vid.duration;
  renderAll(); requestAnimationFrame(renderCover);
});

function setCues(cues, name) {
  S.cues = cues.map(c => ({ start: +c.start, end: +c.end, text: c.text || '', ...(c.src ? { src: c.src } : {}) }));
  sortCues(); S.subName = name; S.sel = -1; S.previewReady = false;
  renderAll(); schedulePreview(0);
}
function sortCues() {
  const sel = S.cues[S.sel];
  S.cues.sort((a, b) => a.start - b.start);
  S.sel = sel ? S.cues.indexOf(sel) : -1;
}

// drag & drop toàn trang
// Khi kéo file vào: đoán loại theo MIME → làm sáng đúng ô; thả vào ô nào thì nạp vào ô đó
let dragDepth = 0;
const slots = [...document.querySelectorAll('.slot')];
function guessKinds(dt) {
  const kinds = new Set();
  for (const it of dt.items || []) {
    if (it.kind !== 'file') continue;
    const t = it.type || '';
    if (t.startsWith('video/')) kinds.add('video');
    else if (t.startsWith('audio/')) kinds.add('bgm');
    else if (!t || /subrip|vtt|text\//.test(t)) kinds.add('sub');   // .srt thường không có MIME
  }
  return kinds;
}
function clearDrag() {
  dragDepth = 0; document.body.classList.remove('dragging');
  slots.forEach(s => s.classList.remove('hint', 'over', 'dim'));
}
addEventListener('dragenter', e => {
  if (!e.dataTransfer.types.includes('Files')) return;
  e.preventDefault();
  if (++dragDepth !== 1) return;
  document.body.classList.add('dragging');
  document.querySelector('[data-pane=pMedia]').click();
  const kinds = guessKinds(e.dataTransfer);
  slots.forEach(s => { const ok = !kinds.size || kinds.has(s.dataset.kind);
    s.classList.toggle('hint', ok); s.classList.toggle('dim', !ok); });
});
addEventListener('dragleave', e => { if (--dragDepth <= 0) clearDrag(); });
addEventListener('dragover', e => e.preventDefault());
addEventListener('drop', e => { e.preventDefault(); const files = [...e.dataTransfer.files]; clearDrag(); if (files.length) handleFiles(files); });
for (const s of slots) {
  s.addEventListener('dragover', e => { e.preventDefault(); slots.forEach(x => x.classList.toggle('over', x === s)); });
  s.addEventListener('dragleave', e => { if (!s.contains(e.relatedTarget)) s.classList.remove('over'); });
  s.addEventListener('drop', e => { e.preventDefault(); e.stopPropagation(); const files = [...e.dataTransfer.files]; clearDrag();
    if (files.length) handleFiles(files, s.dataset.kind); });
}

// dán / tải SRT
const openModal = id => $(id).classList.add('on');
document.querySelectorAll('.modal').forEach(m => m.addEventListener('click', e => {
  if (e.target === m || e.target.closest('[data-close]')) m.classList.remove('on');
}));
// Nhúng trong ứng dụng chính (studio.html?embed=1): ẩn nút quay về và nút đổi giao diện (trang chính điều khiển)
if (new URLSearchParams(location.search).get('embed')) document.body.classList.add('embed');
// Mở Studio kèm dự án AI: studio.html?project=<id> → nạp phụ đề của dự án lên timeline
(async () => {
  const id = new URLSearchParams(location.search).get('project');
  if (!id) return;
  try {
    const p = await api('/api/studio/project/' + encodeURIComponent(id));
    setCues(p.cues, (p.metadata.title || id) + ' · phụ đề AI');
    status('Đã nạp phụ đề của dự án "' + (p.metadata.title || id) + '"');
  } catch (e) { status('⚠️ ' + e.message, 'err'); }
})();

$('#pasteBtn').onclick = () => { openModal('#pasteModal'); $('#pasteText').focus(); };
$('#pasteOk').onclick = async () => {
  const r = await task('Đang đọc phụ đề…', () => postJSON('/api/studio/parse_subs', { text: $('#pasteText').value }));
  $('#pasteModal').classList.remove('on'); setCues(r.cues, 'Phụ đề đã dán');
};
$('#dlSrtBtn').onclick = () => {
  const ts = t => { const ms = Math.round(t * 1000); const p = (n, l = 2) => String(n).padStart(l, '0');
    return `${p(Math.floor(ms / 3600000))}:${p(Math.floor(ms / 60000) % 60)}:${p(Math.floor(ms / 1000) % 60)},${p(ms % 1000, 3)}`; };
  const body = S.cues.filter(c => c.text.trim()).map((c, i) => `${i + 1}\n${ts(c.start)} --> ${ts(c.end)}\n${c.text.trim()}\n`).join('\n');
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([body], { type: 'text/plain' }));
  a.download = (S.subName || 'phude').replace(/\.(srt|vtt)$/i, '') + '_edit.srt'; a.click();
};

// ── Voices ────────────────────────────────────────────────────────────────────
async function loadVoices(select) {
  const r = await api('/api/studio/voices');
  S.voices = r.voices;
  const saved = store.get('voice');
  S.voice = select || (S.voices.some(v => v.id === S.voice) ? S.voice : null)
         || (S.voices.some(v => v.id === saved) ? saved : r.default);
  $('#voiceSel').innerHTML = S.voices.map(v => `<option value="${esc(v.id)}">${esc(v.label.replace(/ — .*/, ''))}</option>`).join('');
  $('#voiceSel').value = S.voice;
  renderVoices();
}
function renderVoices() {
  const q = $('#vSearch').value.trim().toLowerCase();
  $('#vList').innerHTML = S.voices.filter(v => !q || v.label.toLowerCase().includes(q)).map(v => {
    const [name, desc] = v.label.split(' — ');
    return `<div class="voice ${v.id === S.voice ? 'on' : ''}" data-v="${esc(v.id)}">
      <button class="ghost" data-sample="${esc(v.id)}" title="Nghe thử">▶</button>
      <div class="nm"><div>${esc(name)}</div><small>${esc(desc || (v.custom ? 'Giọng clone' : ''))}</small></div>
      ${v.custom ? `<button class="ghost" data-delv="${esc(v.id)}" title="Xoá giọng">🗑</button>` : ''}</div>`;
  }).join('') || '<div class="muted" style="padding:8px">Không tìm thấy giọng.</div>';
}
function setVoice(id) {
  if (id === S.voice) return;
  S.voice = id; store.set('voice', id); $('#voiceSel').value = id; renderVoices(); schedulePreview(300);
}
$('#vSearch').oninput = renderVoices;
$('#voiceSel').onchange = e => setVoice(e.target.value);
$('#vList').addEventListener('click', async e => {
  const sm = e.target.closest('[data-sample]'), dv = e.target.closest('[data-delv]'), row = e.target.closest('[data-v]');
  if (sm) {
    e.stopPropagation();
    const id = sm.dataset.sample;
    if (sampleAud.dataset.v === id && !sampleAud.paused) { sampleAud.pause(); return; }
    status(`Đang tải giọng mẫu ${id}…`, 'busy');
    sampleAud.dataset.v = id; sampleAud.src = '/api/studio/voice_sample/' + encodeURIComponent(id);
    sampleAud.play().then(() => status('Đang nghe thử ' + id)).catch(err => status('⚠️ ' + err.message, 'err'));
  } else if (dv) {
    e.stopPropagation();
    if (!confirm(`Xoá giọng clone "${dv.dataset.delv}"?`)) return;
    await task('Đang xoá giọng…', () => api('/api/studio/voices/' + encodeURIComponent(dv.dataset.delv), { method: 'DELETE' }));
    await loadVoices();
  } else if (row) setVoice(row.dataset.v);
});

// clone
let cloneBlob = null, rec = null;
$('#cPick').onclick = () => $('#cloneIn').click();
$('#cloneIn').onchange = e => { const f = e.target.files[0]; if (f) { cloneBlob = f; $('#cFileInfo').textContent = '📎 ' + f.name; } e.target.value = ''; };
$('#cRec').onclick = async () => {
  if (rec && rec.state === 'recording') { rec.stop(); return; }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const chunks = []; rec = new MediaRecorder(stream);
    rec.ondataavailable = e => chunks.push(e.data);
    rec.onstop = () => { stream.getTracks().forEach(t => t.stop());
      cloneBlob = new File([new Blob(chunks, { type: rec.mimeType })], 'ghi_am.webm', { type: rec.mimeType });
      $('#cRec').textContent = '⏺ Ghi lại'; $('#cRec').classList.remove('rec'); $('#cFileInfo').textContent = '🎤 Đã ghi âm xong'; };
    rec.start(); $('#cRec').textContent = '⏹ Dừng'; $('#cRec').classList.add('rec'); $('#cFileInfo').textContent = '🔴 Đang ghi… đọc 1–2 câu rõ ràng';
  } catch (err) { status('⚠️ Không mở được micro: ' + err.message, 'err'); }
};
$('#cBtn').onclick = async () => {
  const name = $('#cName').value.trim();
  if (!name) return status('⚠️ Hãy đặt tên cho giọng', 'err');
  if (!cloneBlob) return status('⚠️ Hãy chọn file hoặc ghi âm giọng mẫu', 'err');
  const fd = new FormData(); fd.append('name', name); fd.append('file', cloneBlob); fd.append('denoise', $('#cDenoise').checked);
  await task('Đang clone giọng…', () => api('/api/studio/clone', { method: 'POST', body: fd }), `✅ Đã clone giọng "${name}"`);
  cloneBlob = null; $('#cName').value = ''; $('#cFileInfo').textContent = '3–8 giây, rõ tiếng, một người nói.';
  await loadVoices(name); store.set('voice', name); schedulePreview(0);
};

// ── Quick TTS ─────────────────────────────────────────────────────────────────
$('#tSpeed').oninput = e => $('#tSpeedV').textContent = (+e.target.value).toFixed(2) + 'x';
$('#tText').value = store.get('ttsText', '');
$('#tText').oninput = e => store.set('ttsText', e.target.value);
$('#tBtn').onclick = async () => {
  const r = await task('Đang tạo audio…', () => postJSON('/api/studio/tts', { text: $('#tText').value, voice: S.voice,
    speed: +$('#tSpeed').value, temperature: +$('#temp').value, fmt: $('#tFmt').value, watermark: $('#wm').checked }), 'Đã tạo audio');
  $('#tOut').innerHTML = `<audio controls src="${r.audio}" style="width:100%"></audio>
    <div class="row" style="margin-top:6px"><span class="muted grow">${r.duration.toFixed(1)}s</span><a class="dl" href="${r.audio}" download>⬇ Tải về</a></div>`;
};

// ── Settings ──────────────────────────────────────────────────────────────────
const pct = v => Math.round(v * 100) + '%';
const settings = [
  ['temp', 'tempV', v => (+v).toFixed(2), true], ['maxSp', 'maxSpV', v => (+v).toFixed(2) + 'x', true],
  ['orig', 'origV', pct, false], ['bgmVol', 'bgmVolV', pct, false], ['bgVol', 'bgVolV', pct, false],
];
for (const [id, out, f, regen] of settings) {
  const el = $('#' + id); el.value = store.get(id, el.value);
  const show = () => { $('#' + out).textContent = f(el.value); };
  show();
  el.addEventListener('input', () => { show(); store.set(id, el.value); applyVolumes(); });
  if (regen) el.addEventListener('change', () => schedulePreview(0));
}
for (const id of ['burn', 'wm']) { const el = $('#' + id); el.checked = store.get(id, el.checked);
  el.onchange = () => { store.set(id, el.checked); if (id === 'wm') schedulePreview(0); }; }
function applyVolumes() { vid.volume = +$('#orig').value; vid.muted = +$('#orig').value === 0; syncMusic(false);
  bgAud.volume = Math.min(1, +$('#bgVol').value); }

// ── Preview (sinh giọng) ──────────────────────────────────────────────────────
let previewSeq = 0, previewTimer = null;
function payload(extra = {}) {
  const sent = S.cues.filter(c => c.text.trim());
  return { sent, body: { cues: sent.map(c => ({ start: c.start, end: c.end, text: c.text })), voice: S.voice,
    temperature: +$('#temp').value, max_speed: +$('#maxSp').value, watermark: $('#wm').checked,
    video: S.video ? S.video.id : null, segments: cutSegments(), force: sent.map((c, i) => c._force ? i : -1).filter(i => i >= 0),
    original_volume: +$('#orig').value, bgm: null, bgm_volume: +$('#bgmVol').value,
    bgm_clips: S.music.map(c => ({ file: c.f.id, start: c.start, src_in: c.in, dur: c.dur, volume: c.vol, fade_in: c.fi, fade_out: c.fo })),
    burn_subs: $('#burn').checked, background: S.bg ? S.bg.id : null, background_volume: +$('#bgVol').value,
    cover: $('#coverMode').value && S.cover ? { ...S.cover, mode: $('#coverMode').value } : null, ...extra } };
}
function schedulePreview(delay = 1200) {
  S.cues.forEach(c => c._r && (c._stale = true));
  clearTimeout(previewTimer); renderTimeline();
  if (S.cues.length) previewTimer = setTimeout(runPreview, delay);
}
async function runPreview() {
  clearTimeout(previewTimer);
  if (!S.cues.some(c => c.text.trim())) return;
  const seq = ++previewSeq, { sent, body } = payload();
  sent.forEach(c => delete c._force);
  try {
    const r = await task(`Đang sinh giọng cho ${sent.length} câu…`, () => postJSON('/api/studio/preview', body), 'Giọng đã cập nhật');
    if (seq !== previewSeq) return;
    sent.forEach((c, i) => { c._r = r.report[i]; c._stale = false; });
    S.previewDur = r.duration; S.previewReady = true;
    voiceAud.src = r.audio; voiceAud.load();
    renderAll(); syncMedia(true);
  } catch {}
}
$('#refreshBtn').onclick = () => runPreview();

// ── Export ────────────────────────────────────────────────────────────────────
$('#exportBtn').onclick = async () => {
  if (!S.cues.some(c => c.text.trim())) return status('⚠️ Chưa có phụ đề để lồng tiếng', 'err');
  pause();
  $('#exTitle').textContent = S.video ? 'Đang xuất video…' : 'Đang xuất audio…';
  $('#exBody').innerHTML = '<div class="row"><div class="spin" style="display:block"></div><span class="muted">Đang sinh giọng và ghép, vui lòng chờ…</span></div>';
  openModal('#exportModal');
  try {
    const r = await task('Đang xuất…', () => postJSON('/api/studio/export', payload().body), 'Đã xuất xong');
    const bad = r.report.filter(x => x.level !== 'ok').length;
    $('#exTitle').textContent = '✅ Xuất xong';
    $('#exBody').innerHTML = `${r.video ? `<video controls src="${r.video}"></video>` : `<audio controls src="${r.audio}" style="width:100%"></audio>`}
      <div class="muted" style="margin-top:8px">${r.report.length - bad}/${r.report.length} câu khớp thời gian. File được lưu trong thư mục <b>output/</b>.</div>
      <div class="row" style="margin-top:10px">${r.video ? `<a class="dl" href="${r.video}" download>⬇ Video MP4</a>` : ''}
      <a class="dl ${r.video ? 'sec2' : ''}" href="${r.audio}" download>⬇ Track giọng WAV</a></div>`;
  } catch (e) {
    $('#exTitle').textContent = '⚠️ Lỗi khi xuất'; $('#exBody').textContent = e.message;
  }
};

// ── Playback ──────────────────────────────────────────────────────────────────
let clockBase = 0, clockStart = 0, lastSync = 0;
const totalDur = () => Math.max(videoLen(), S.previewDur || 0, ...S.music.map(c => c.start + c.dur),
  S.cues.length ? Math.max(...S.cues.map(c => c.end)) + 1 : 0, 5);
const now = () => S.playing ? clockBase + (performance.now() - clockStart) / 1000 : S.t;

function mediaTargets() {
  const t = now(), out = [];
  if (S.video) out.push([vid, vSegs().length ? segAt(t)?.src ?? Infinity : t]);   // quá cuối video → dừng hình
  if (S.previewReady && voiceAud.src) out.push([voiceAud, t]);
  if (S.bg && bgAud.src) out.push([bgAud, t]);
  return out;
}
function syncMedia(force) {
  if (force) playSeg = segAt(now())?.i ?? -1;
  for (const [m, target] of mediaTargets()) {
    const dur = m.duration || Infinity;
    if (target >= dur) { if (!m.paused) m.pause(); continue; }
    if (force || Math.abs(m.currentTime - target) > 0.2) { try { m.currentTime = target; } catch {} }
    if (S.playing && m.paused) m.play().catch(() => {});
    if (!S.playing && !m.paused) m.pause();
  }
  syncMusic(force);
}
function play() {
  if (S.playing) return;
  trimAud.pause();
  if (S.t >= totalDur() - 0.05) S.t = 0;
  S.playing = true; clockBase = S.t; clockStart = performance.now();
  applyVolumes(); syncMedia(true); $('#previewPlay').textContent = '⏸';
}
function pause() {
  if (!S.playing) return;
  S.t = now(); S.playing = false; [vid, voiceAud, bgAud].forEach(m => m.pause()); stopMusic();
  $('#previewPlay').textContent = '▶';
}
function seek(t) {
  S.t = clamp(t, 0, totalDur());
  if (S.playing) { clockBase = S.t; clockStart = performance.now(); }
  syncMedia(true); drawFrame();
}
$('#previewPlay').onclick = () => S.playing ? pause() : play();
$('#prevBack').onclick = () => seek(now() - 5);
$('#prevFwd').onclick = () => seek(now() + 5);
addEventListener('keydown', e => {
  if (e.target.matches('input,textarea,select')) return;
  if (e.code === 'Space') { e.preventDefault(); S.playing ? pause() : play(); }
  if (e.code === 'ArrowLeft') seek(now() - (e.shiftKey ? 5 : 1));
  if (e.code === 'ArrowRight') seek(now() + (e.shiftKey ? 5 : 1));
  if (e.code === 'Delete' || e.code === 'Backspace') { if (S.vsel >= 0) deleteVideoSeg(); else if (S.msel >= 0) deleteMusic(); else if (S.sel >= 0) deleteCue(); }
  if ((e.ctrlKey || e.metaKey) && e.code === 'KeyB') { e.preventDefault(); splitAny(); }
  if (e.code === 'KeyS' && !e.ctrlKey && !e.metaKey) splitVideo();
  if ((e.ctrlKey || e.metaKey) && e.code === 'KeyZ') { e.preventDefault(); undoMusic(); }
  if (e.code === 'KeyC' && !e.ctrlKey && !e.metaKey) toggleSubs();
  if (e.code === 'Escape' && drawing) stopDraw();
});

function drawFrame() {
  const t = now(), z = S.zoom;
  $('#playhead').style.left = (t * z) + 'px';
  $('#previewTime').textContent = `${fmt(t)} / ${fmt(totalDur())}`;
  const cue = S.showSubs && S.cues.find(c => c.text.trim() && t >= c.start && t < c.end);
  const html = cue ? `<span>${esc(cue.text)}</span>` : '';
  const ov = $('#subov'); if (ov.dataset.h !== html) { ov.innerHTML = html; ov.dataset.h = html; }
}
function loop() {
  if (S.playing) {
    let t = now();
    if (t >= totalDur()) { S.t = totalDur(); pause(); }
    else {
      S.t = t;
      const seg = segAt(t);                       // sang đoạn video khác → nhảy hình ngay, không đợi lượt đồng bộ
      if (seg && seg.i !== playSeg) { playSeg = seg.i; try { vid.currentTime = seg.src; } catch {} }
      if (performance.now() - lastSync > 300) { syncMedia(false); lastSync = performance.now(); }
      else syncMusic(false);   // mỗi khung hình: bật/tắt đúng mép đoạn nhạc + fade mượt
      const sc = $('#tlScroll'), x = t * S.zoom;
      if (x > sc.scrollLeft + sc.clientWidth - 60 || x < sc.scrollLeft) sc.scrollLeft = x - 80;
    }
  }
  tickTrim(); drawFrame(); requestAnimationFrame(loop);
}

// ── Timeline ──────────────────────────────────────────────────────────────────
$('#zoom').value = S.zoom = store.get('zoom', 60);
$('#zoom').oninput = e => {
  const sc = $('#tlScroll'), center = (sc.scrollLeft + sc.clientWidth / 2) / S.zoom;
  S.zoom = +e.target.value; store.set('zoom', S.zoom); renderTimeline();
  sc.scrollLeft = center * S.zoom - sc.clientWidth / 2;
};
$('#tlScroll').addEventListener('wheel', e => {
  if (e.ctrlKey) { e.preventDefault(); const z = $('#zoom'); z.value = clamp(+z.value * (e.deltaY < 0 ? 1.15 : 0.87), 8, 200); z.oninput({ target: z }); }
  else if (Math.abs(e.deltaY) > Math.abs(e.deltaX)) { e.preventDefault(); $('#tlScroll').scrollLeft += e.deltaY; }
}, { passive: false });

function renderTimeline() {
  const z = S.zoom, dur = totalDur(), W = dur * z + 240;
  $('#tlInner').style.width = W + 'px';
  const step = z >= 90 ? 1 : z >= 40 ? 2 : z >= 18 ? 5 : 10;
  let ticks = '';
  for (let t = 0; t <= dur + step; t += step) ticks += `<div class="tick" style="left:${t * z}px">${fmt(t).replace(/\.\d$/, '')}</div>`;
  $('#ruler').innerHTML = ticks;
  renderVideoTrack(dur);
  renderMusicTrack();
  $('#trSub').innerHTML = S.cues.map((c, i) => {
    const lv = c._r && !c._stale ? c._r.level : '';
    return `<div class="clip cue ${lv} ${c._stale ? 'stale' : ''} ${i === S.sel ? 'sel' : ''}" data-i="${i}"
      style="left:${c.start * z}px;width:${Math.max(4, (c.end - c.start) * z)}px" title="${esc(c.text)}">${esc(c.text)}</div>`;
  }).join('');
  $('#trVoice').innerHTML = S.cues.map((c, i) => c._r && !c._stale
    ? `<div class="clip vclip ${c._r.level}" data-i="${i}" style="left:${c._r.at * z}px;width:${Math.max(3, c._r.audio * z)}px" title="${c._r.speed}x">${c._r.speed > 1.001 ? c._r.speed.toFixed(2) + 'x' : ''}</div>` : '').join('');
  const rs = S.cues.filter(c => c._r && !c._stale), bad = rs.filter(c => c._r.level !== 'ok').length;
  const longs = S.cues.map((c, i) => c._r && !c._stale && c._r.level === 'overflow' ? i + 1 : 0).filter(Boolean);
  $('#summary').innerHTML = !S.cues.length ? '' : !rs.length ? `${S.cues.length} câu` :
    `<span style="color:${bad ? 'var(--late)' : 'var(--ok)'}">${rs.length - bad}/${rs.length} câu khớp</span>` +
    (longs.length ? ` · quá dài: câu ${longs.join(', ')}` : '');
  drawFrame();
}

// kéo thả câu trên timeline: giữa = di chuyển, mép = đổi độ dài
let drag = null;
$('#trSub').addEventListener('pointerdown', e => {
  const el = e.target.closest('.cue'); if (!el) return;
  const i = +el.dataset.i, c = S.cues[i], r = el.getBoundingClientRect(), x = e.clientX - r.left;
  drag = { i, c, el, x0: e.clientX, s0: c.start, e0: c.end, mode: x < 7 ? 'l' : x > r.width - 7 ? 'r' : 'm', moved: false };
  el.setPointerCapture(e.pointerId);
});
$('#trSub').addEventListener('pointermove', e => {
  if (!drag) return;
  const dt = (e.clientX - drag.x0) / S.zoom; if (Math.abs(e.clientX - drag.x0) > 3) drag.moved = true;
  if (!drag.moved) return;
  const c = drag.c, len = drag.e0 - drag.s0;
  if (drag.mode === 'm') { c.start = Math.max(0, drag.s0 + dt); c.end = c.start + len; }
  if (drag.mode === 'l') c.start = clamp(drag.s0 + dt, 0, c.end - 0.2);
  if (drag.mode === 'r') c.end = Math.max(c.start + 0.2, drag.e0 + dt);
  c.start = Math.round(c.start * 100) / 100; c.end = Math.round(c.end * 100) / 100;
  drag.el.style.left = c.start * S.zoom + 'px'; drag.el.style.width = (c.end - c.start) * S.zoom + 'px';
  if (S.sel === drag.i) renderInspector();
});
$('#trSub').addEventListener('pointerup', () => {
  if (!drag) return;
  const { i, c, moved } = drag; drag = null;
  if (moved) { sortCues(); S.sel = S.cues.indexOf(c); schedulePreview(); renderInspector(); }
  else { select(i); seek(c.start); }
});
$('#trVoice').addEventListener('click', e => { const el = e.target.closest('[data-i]'); if (el) { select(+el.dataset.i); seek(S.cues[+el.dataset.i]._r.at); } });
for (const id of ['#ruler', '#trBg']) $(id).addEventListener('pointerdown', e => seekDrag(e));
$('#trSub').addEventListener('dblclick', e => { if (!e.target.closest('.cue')) addCue((e.clientX - $('#tlInner').getBoundingClientRect().left) / S.zoom); });

// resize timeline
$('#tlResize').addEventListener('pointerdown', e => {
  const y0 = e.clientY, h0 = $('#tl').offsetHeight;
  const mv = ev => { const h = clamp(h0 - (ev.clientY - y0), 200, innerHeight * 0.65); document.body.style.setProperty('--tl-h', h + 'px'); store.set('tlh', h); };
  const up = () => { removeEventListener('pointermove', mv); removeEventListener('pointerup', up); };
  addEventListener('pointermove', mv); addEventListener('pointerup', up);
});
{ const h = store.get('tlh'); if (h) document.body.style.setProperty('--tl-h', h + 'px'); }

// ── Inspector (câu đang chọn) ─────────────────────────────────────────────────
function select(i) { S.sel = i; if (i >= 0) { S.msel = -1; S.vsel = -1; } if (i >= 0) document.querySelector('[data-pane=pCue]').click(); renderTimeline(); renderInspector(); if (i >= 0) $('#cText').blur(); }
function renderInspector() {
  const m = S.music[S.msel], vs = vSegs()[S.vsel];
  $('#musicBox').classList.toggle('on', !!m); $('#videoBox').classList.toggle('on', !!vs);
  $('#cueSec').style.display = m || vs ? 'none' : '';
  $('#delSegBtn').disabled = !vs;
  if (m) renderMusicBox(m);
  if (vs) renderVideoBox(vs);
  const c = S.cues[S.sel];
  $('#noSel').style.display = c ? 'none' : ''; $('#cueBox').classList.toggle('on', !!c);
  if (!c) return;
  $('#cueNo').textContent = `Câu ${S.sel + 1}/${S.cues.length}`;
  if (document.activeElement !== $('#cStart')) $('#cStart').value = c.start.toFixed(2);
  if (document.activeElement !== $('#cEnd')) $('#cEnd').value = c.end.toFixed(2);
  if (document.activeElement !== $('#cText')) $('#cText').value = c.text;
  const r = c._r && !c._stale ? c._r : null, b = $('#cueBadge');
  b.className = 'badge ' + (r ? r.level : '');
  b.textContent = !r ? (c._stale ? '● chưa cập nhật' : '● chưa sinh giọng') : r.level === 'ok' ? '✓ khớp thời gian' : r.level === 'late' ? '⏱ bị trễ' : '⚠ quá dài';
  $('#cSrc').style.display = c.src ? '' : 'none'; $('#cueTr').style.display = c.src ? '' : 'none';
  if (c.src) $('#cSrc').innerHTML = `Gốc: <b>${esc(c.src)}</b>`;
  const syl = c.text.trim().split(/\s+/).filter(Boolean).length, slot = c.end - c.start;
  $('#cueInfo').innerHTML = `Khung ${slot.toFixed(1)}s · ${syl} tiếng (${(syl / Math.max(slot, .1)).toFixed(1)} tiếng/giây)` +
    (r ? `<br>Giọng ${r.audio.toFixed(1)}s${r.speed > 1.001 ? ` · tăng tốc ${r.speed.toFixed(2)}x` : ''}${r.level !== 'ok' ? ` · ${esc(r.status)}` : ''}` : '') +
    (r && r.level !== 'ok' ? '<br><span style="color:var(--late)">Gợi ý: rút gọn lời hoặc kéo dài khung sub (nên ≤ 4 tiếng/giây)</span>' : '');
}
$('#cText').addEventListener('input', e => {
  const c = S.cues[S.sel]; if (!c) return; c.text = e.target.value;
  const el = document.querySelector(`#trSub [data-i="${S.sel}"]`); if (el) el.textContent = c.text;
  renderInspector(); schedulePreview();
});
for (const [id, key] of [['#cStart', 'start'], ['#cEnd', 'end']]) $(id).addEventListener('change', e => {
  const c = S.cues[S.sel]; if (!c) return;
  const v = Math.max(0, +e.target.value || 0);
  if (key === 'start') c.start = Math.min(v, c.end - 0.2); else c.end = Math.max(v, c.start + 0.2);
  sortCues(); renderTimeline(); renderInspector(); schedulePreview();
});
$('#cuePlay').onclick = () => { const c = S.cues[S.sel]; if (c) { seek(c._r && !c._stale ? c._r.at : c.start); play(); } };
$('#cueRegen').onclick = () => { const c = S.cues[S.sel]; if (c) { c._force = true; schedulePreview(0); } };
$('#cueDel').onclick = () => deleteCue();
function deleteCue() {
  if (S.sel < 0) return;
  S.cues.splice(S.sel, 1); S.sel = Math.min(S.sel, S.cues.length - 1);
  renderAll(); schedulePreview();
}
function addCue(at) {
  const t = Math.max(0, at ?? now());
  const c = { start: Math.round(t * 10) / 10, end: Math.round((t + 2.5) * 10) / 10, text: '' };
  S.cues.push(c); sortCues(); S.sel = S.cues.indexOf(c);
  renderAll(); $('#cText').focus();
}
$('#addCue').onclick = () => addCue();

// ── Nhạc nền: nhiều đoạn, kéo / tỉa / tách như CapCut ─────────────────────────
// Mỗi đoạn: { f: file, start: vị trí trên timeline, in: bắt đầu lấy từ giây nào của file, dur, vol, fi, fo }
const MIN_CLIP = 0.3, SNAP_PX = 8;
const peaks = {};                 // file id → { data, rate } độ lớn sóng âm đã chuẩn hoá (rate điểm/giây)
const musicHist = [];             // ngăn hoàn tác chung: nhạc (mảng đoạn) và cắt video ({video, segs, cues})
const fileDur = c => c.f.duration || (c._a && isFinite(c._a.duration) ? c._a.duration : c.in + c.dur);
const inClip = (c, t) => t > c.start + 1e-3 && t < c.start + c.dur - 1e-3;
const mkClip = (f, start, from, dur) => ({ f: { id: f.id, url: f.url, name: f.name, duration: f.duration }, start, in: from, dur, vol: 1, fi: 0, fo: 0 });
const r2 = v => Math.round(v * 100) / 100;
function sortMusic() { const m = S.music[S.msel]; S.music.sort((a, b) => a.start - b.start); S.msel = m ? S.music.indexOf(m) : -1; }
function snapshotMusic() { musicHist.push(JSON.stringify(S.music.map(({ _a, ...c }) => c))); if (musicHist.length > 60) musicHist.shift(); }
function undoMusic() {
  if (!musicHist.length) return status('Không còn thao tác nào để hoàn tác');
  const snap = JSON.parse(musicHist.pop());
  if (!Array.isArray(snap)) return undoVideo(snap);
  S.music.forEach(c => c._a && c._a.pause());
  S.music = snap; S.msel = Math.min(S.msel, S.music.length - 1); renderAll(); syncMusic(true); status('↶ Đã hoàn tác');
}

function addMusic(info) {
  const d = info.duration || 0;
  if (!d) return status('⚠️ Không đọc được độ dài file nhạc', 'err');
  snapshotMusic();
  const vd = videoLen();
  if (!S.music.length && vd) {
    // đoạn đầu tiên: lặp cho đủ dài video (như trước), muốn bỏ chỗ nào thì tách / xoá
    for (let t = 0; t < vd - 0.05; t += d) S.music.push(mkClip(info, r2(t), 0, r2(Math.min(d, vd - t))));
  } else {
    // thêm tại đầu phát, nhảy tới chỗ trống đầu tiên nếu đã có nhạc
    let t = S.music.length ? now() : 0, hit;
    while ((hit = S.music.find(c => t >= c.start - 1e-3 && t < c.start + c.dur - 1e-3))) t = hit.start + hit.dur;
    let next = Math.min(Infinity, ...S.music.filter(c => c.start >= t).map(c => c.start));
    if (next - t < MIN_CLIP) { t = Math.max(...S.music.map(c => c.start + c.dur)); next = Infinity; }
    S.music.push(mkClip(info, r2(t), 0, r2(Math.min(d, next - t))));
  }
  sortMusic(); S.msel = -1; renderAll();
}

async function loadPeaks(f) {
  if (!f || peaks[f.id] !== undefined) return;
  peaks[f.id] = 'loading';
  try {
    const buf = await (await fetch(f.url)).arrayBuffer();
    const ab = await new OfflineAudioContext(1, 1, 44100).decodeAudioData(buf);
    const rate = 50, ch = ab.getChannelData(0), step = Math.max(1, Math.floor(ab.sampleRate / rate));
    const n = Math.ceil(ch.length / step), data = new Float32Array(n);
    let mx = 0;
    for (let i = 0; i < n; i++) {
      let m = 0;
      for (let j = i * step, e = Math.min(ch.length, j + step); j < e; j += 4) { const v = Math.abs(ch[j]); if (v > m) m = v; }
      data[i] = m; if (m > mx) mx = m;
    }
    if (mx > 0) for (let i = 0; i < n; i++) data[i] = Math.sqrt(data[i] / mx);   // căn bậc hai cho đoạn nhỏ vẫn thấy
    peaks[f.id] = { data, rate }; drawWaves(); if (S.music[S.msel]) renderInspector();
  } catch { peaks[f.id] = null; }
}
function drawWave(cv) {
  const p = peaks[cv.dataset.f]; if (!p || p === 'loading') return;
  const w = Math.min(4096, Math.max(1, cv.clientWidth)), h = Math.max(1, cv.clientHeight);
  cv.width = w; cv.height = h;
  const g = cv.getContext('2d'), a = +cv.dataset.in, d = +cv.dataset.dur;
  g.fillStyle = 'rgba(255,255,255,.85)';
  for (let x = 0; x < w; x++) {
    const i0 = Math.floor((a + d * x / w) * p.rate), i1 = Math.max(i0 + 1, Math.floor((a + d * (x + 1) / w) * p.rate));
    let m = 0; for (let i = i0; i < i1 && i < p.data.length; i++) if (p.data[i] > m) m = p.data[i];
    const bh = Math.max(1, m * (h - 6)); g.fillRect(x, (h - bh) / 2, 1, bh);
  }
}
function drawWaves() { document.querySelectorAll('#tracks canvas[data-f]').forEach(drawWave); }

function musicClipHtml(c, i) {
  const z = S.zoom;
  return `<div class="clip bgm mclip ${i === S.msel ? 'sel' : ''}" data-m="${i}" style="left:${c.start * z}px;width:${Math.max(4, c.dur * z)}px" title="${esc(c.f.name)} · ${c.dur.toFixed(2)}s">
    <canvas data-f="${esc(c.f.id)}" data-in="${c.in}" data-dur="${c.dur}"></canvas>
    ${c.fi ? `<i class="fade fin" style="width:${c.fi * z}px"></i>` : ''}${c.fo ? `<i class="fade fout" style="width:${c.fo * z}px"></i>` : ''}
    <span>🎵 ${esc(c.f.name)}${Math.abs(c.vol - 1) > 0.001 ? ` · ${Math.round(c.vol * 100)}%` : ''}</span></div>`;
}
function renderMusicTrack() {
  $('#trBgm').innerHTML = S.music.map(musicClipHtml).join('');
  const vd = videoLen() || totalDur();
  $('#trBg').innerHTML = S.bg ? `<div class="clip bg wclip" style="left:0;width:${vd * S.zoom}px" title="Nền gốc đã tách giọng">
    <canvas data-f="${esc(S.bg.id)}" data-in="0" data-dur="${vd}"></canvas><span>🎼 Nền gốc</span></div>` : '';
  if (S.bg) loadPeaks(S.bg);
  S.music.forEach(c => loadPeaks(c.f));
  drawWaves();
}

// phát thử: mỗi đoạn một <audio>, chỉ chạy khi đầu phát nằm trong đoạn
const fadeGain = (c, t) => { const x = t - c.start; let g = 1;
  if (c.fi > 0) g = Math.min(g, x / c.fi); if (c.fo > 0) g = Math.min(g, (c.dur - x) / c.fo); return clamp(g, 0, 1); };
function syncMusic(force) {
  const t = now(), master = +$('#bgmVol').value;
  for (const c of S.music) {
    const on = S.playing && t >= c.start && t < c.start + c.dur;
    if (!on) { if (c._a && !c._a.paused) c._a.pause(); continue; }
    const a = c._a || (c._a = Object.assign(new Audio(c.f.url), { preload: 'auto' }));
    const target = c.in + (t - c.start);
    if (force || a.paused || Math.abs(a.currentTime - target) > 0.25) { try { a.currentTime = target; } catch {} }
    a.volume = clamp(master * c.vol * fadeGain(c, t), 0, 1);
    if (a.paused) a.play().catch(() => {});
  }
}
const stopMusic = () => S.music.forEach(c => c._a && c._a.pause());

// chọn / kéo / tỉa
function selectMusic(i, el) {
  S.msel = i; if (i >= 0) { S.sel = -1; S.vsel = -1; document.querySelector('[data-pane=pCue]').click(); }
  if (el) document.querySelectorAll('#trBgm .mclip, #trSub .cue').forEach(x => x.classList.toggle('sel', x === el));
  else renderTimeline();
  renderInspector();
}
function snapPoints(skip) {
  const pts = [0, now()]; if (S.video) pts.push(videoLen());
  S.music.forEach((c, i) => { if (i !== skip) pts.push(c.start, c.start + c.dur); });
  S.cues.forEach(c => pts.push(c.start, c.end));
  return pts;
}
function snap(t, pts) { let best = null, bd = SNAP_PX / S.zoom; for (const p of pts) { const d = Math.abs(p - t); if (d < bd) { bd = d; best = p; } } return best; }
function neighbors(i) {   // khoảng trống quanh đoạn i → không cho đè lên đoạn khác
  const c = S.music[i]; let lo = 0, hi = Infinity;
  S.music.forEach((o, j) => { if (j === i) return;
    if (o.start + o.dur <= c.start + 1e-3) lo = Math.max(lo, o.start + o.dur); else if (o.start >= c.start + c.dur - 1e-3) hi = Math.min(hi, o.start); });
  return [lo, hi];
}
function seekDrag(e) {
  const seekAt = ev => seek((ev.clientX - $('#tlInner').getBoundingClientRect().left) / S.zoom);
  seekAt(e);
  const mv = ev => seekAt(ev), up = () => { removeEventListener('pointermove', mv); removeEventListener('pointerup', up); };
  addEventListener('pointermove', mv); addEventListener('pointerup', up);
}
let mdrag = null;
$('#trBgm').addEventListener('pointerdown', e => {
  document.activeElement?.blur();
  const el = e.target.closest('.mclip');
  if (!el) { if (S.msel >= 0) selectMusic(-1); return seekDrag(e); }
  const i = +el.dataset.m, c = S.music[i], r = el.getBoundingClientRect(), x = e.clientX - r.left;
  const [lo, hi] = neighbors(i), edge = Math.min(8, r.width / 3);
  mdrag = { i, c, el, x0: e.clientX, s0: c.start, in0: c.in, d0: c.dur, lo, hi, pts: snapPoints(i),
            mode: e.shiftKey ? 's' : x < edge ? 'l' : x > r.width - edge ? 'r' : 'm', moved: false };
  el.setPointerCapture(e.pointerId);
  selectMusic(i, el);
});
$('#trBgm').addEventListener('pointermove', e => {
  if (!mdrag) { const el = e.target.closest('.mclip');   // con trỏ đổi theo vùng: mép = tỉa, giữa = kéo
    if (el) { const r = el.getBoundingClientRect(), x = e.clientX - r.left, edge = Math.min(8, r.width / 3);
      el.style.cursor = x < edge || x > r.width - edge ? 'ew-resize' : 'grab'; } return; }
  if (!mdrag.moved && Math.abs(e.clientX - mdrag.x0) <= 3) return;
  if (!mdrag.moved) { mdrag.moved = true; snapshotMusic(); }
  const { c, s0, in0, d0, lo, hi, pts, mode } = mdrag, dt = (e.clientX - mdrag.x0) / S.zoom, free = e.altKey, fd = fileDur(c);
  if (mode === 'm') {
    let s = s0 + dt;
    if (!free) { const a = snap(s, pts), b = snap(s + d0, pts); if (a !== null) s = a; else if (b !== null) s = b - d0; }
    c.start = clamp(s, lo, Math.max(lo, hi - d0));
  } else if (mode === 's') {
    c.in = clamp(in0 - dt, 0, Math.max(0, fd - d0));
  } else if (mode === 'l') {
    let s = s0 + dt; if (!free) { const a = snap(s, pts); if (a !== null) s = a; }
    s = clamp(s, Math.max(lo, s0 - in0), s0 + d0 - MIN_CLIP);
    c.start = s; c.in = in0 + (s - s0); c.dur = d0 - (s - s0);
  } else {
    let en = s0 + d0 + dt; if (!free) { const a = snap(en, pts); if (a !== null) en = a; }
    c.dur = clamp(en, s0 + MIN_CLIP, Math.min(hi, s0 + fd - in0)) - s0;
  }
  c.start = Math.max(0, r2(c.start)); c.in = Math.max(0, r2(c.in)); c.dur = r2(c.dur);
  c.fi = Math.min(c.fi, c.dur / 2); c.fo = Math.min(c.fo, c.dur / 2);
  const el = mdrag.el, cv = el.querySelector('canvas');
  el.style.left = c.start * S.zoom + 'px'; el.style.width = Math.max(4, c.dur * S.zoom) + 'px';
  cv.dataset.in = c.in; cv.dataset.dur = c.dur; drawWave(cv);
  renderInspector();
});
$('#trBgm').addEventListener('pointerup', () => {
  if (!mdrag) return;
  const moved = mdrag.moved; mdrag = null;
  if (moved) { sortMusic(); renderTimeline(); renderInspector(); syncMusic(true); }
});

function splitMusic() {
  const t = now();
  const i = S.msel >= 0 && inClip(S.music[S.msel], t) ? S.msel : S.music.findIndex(c => inClip(c, t));
  if (i < 0) return status('⚠️ Đặt đầu phát lên đoạn nhạc cần tách', 'err');
  const c = S.music[i], k = r2(t - c.start);
  if (k < MIN_CLIP || c.dur - k < MIN_CLIP) return status('⚠️ Đầu phát quá sát mép đoạn nhạc', 'err');
  snapshotMusic();
  const { _a, ...rest } = c;
  S.music.splice(i + 1, 0, { ...rest, start: r2(t), in: r2(c.in + k), dur: r2(c.dur - k), fi: 0 });
  c.dur = k; c.fo = 0;
  S.msel = i + 1; renderTimeline(); renderInspector(); syncMusic(true);
  status('✂ Đã tách đoạn nhạc');
}
function deleteMusic() {
  if (S.msel < 0) return;
  snapshotMusic();
  const [c] = S.music.splice(S.msel, 1); c._a && c._a.pause();
  S.msel = -1; renderAll();
}
$('#splitBtn').onclick = () => splitAny();
$('#undoBtn').onclick = undoMusic;
$('#mSplit').onclick = splitMusic;
$('#mDel').onclick = deleteMusic;

// bảng chỉnh đoạn nhạc đang chọn
function renderMusicBox(m) {
  $('#mName').textContent = m.f.name;
  for (const [id, v] of [['#mStart', m.start], ['#mIn', m.in], ['#mOut', m.in + m.dur]])
    if (document.activeElement !== $(id)) $(id).value = v.toFixed(2);
  $('#mVol').value = m.vol; $('#mVolV').textContent = Math.round(m.vol * 100) + '%';
  $('#mFi').max = $('#mFo').max = Math.min(10, m.dur / 2).toFixed(1);
  $('#mFi').value = m.fi; $('#mFiV').textContent = m.fi.toFixed(1) + 's';
  $('#mFo').value = m.fo; $('#mFoV').textContent = m.fo.toFixed(1) + 's';
  drawTrim(m);
}
let mEditing = false;
const mEdit = fn => () => { const m = S.music[S.msel]; if (!m) return; if (!mEditing) { snapshotMusic(); mEditing = true; } fn(m); renderMusicTrack(); renderInspector(); };
for (const id of ['#mVol', '#mFi', '#mFo', '#mStart', '#mIn', '#mOut']) $(id).addEventListener('change', () => { mEditing = false; });
$('#mVol').addEventListener('input', mEdit(m => { m.vol = +$('#mVol').value; }));
$('#mFi').addEventListener('input', mEdit(m => { m.fi = Math.min(+$('#mFi').value, m.dur / 2); }));
$('#mFo').addEventListener('input', mEdit(m => { m.fo = Math.min(+$('#mFo').value, m.dur / 2); }));
$('#mStart').addEventListener('change', mEdit(m => { const [lo, hi] = neighbors(S.msel);
  m.start = r2(clamp(+$('#mStart').value || 0, lo, Math.max(lo, hi - m.dur))); sortMusic(); mEditing = false; }));
const maxDur = () => { const m = S.music[S.msel], [, hi] = neighbors(S.msel); return hi - m.start; };   // không đè đoạn sau
$('#mIn').addEventListener('change', mEdit(m => { const out = m.in + m.dur;
  m.in = r2(clamp(+$('#mIn').value || 0, Math.max(0, out - maxDur()), out - MIN_CLIP)); m.dur = r2(out - m.in); fitFades(m); mEditing = false; }));
$('#mOut').addEventListener('change', mEdit(m => {
  const out = clamp(+$('#mOut').value || 0, m.in + MIN_CLIP, Math.min(fileDur(m), m.in + maxDur()));
  m.dur = r2(out - m.in); fitFades(m); mEditing = false; }));
const fitFades = m => { m.fi = Math.min(m.fi, m.dur / 2); m.fo = Math.min(m.fo, m.dur / 2); };

// bộ chọn đoạn: sóng âm cả file, kéo 2 đầu để chọn khúc cần lấy (vị trí trên timeline giữ nguyên)
function drawTrim(m) {
  const box = $('#mTrim'), cv = $('#mTrimWave'), W = box.clientWidth, H = box.clientHeight, fd = fileDur(m);
  if (!W || !fd) return;
  const dpr = devicePixelRatio || 1;
  cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
  const g = cv.getContext('2d'); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, H);
  const p = peaks[m.f.id];
  if (p && p !== 'loading') {
    g.fillStyle = '#c9a5f0';
    for (let x = 0; x < W; x++) {
      const i0 = Math.floor(fd * x / W * p.rate), i1 = Math.max(i0 + 1, Math.floor(fd * (x + 1) / W * p.rate));
      let v = 0; for (let i = i0; i < i1 && i < p.data.length; i++) if (p.data[i] > v) v = p.data[i];
      const bh = Math.max(1, v * (H - 8)); g.fillRect(x, (H - bh) / 2, 1, bh);
    }
  } else loadPeaks(m.f);
  const x0 = m.in / fd * W, x1 = (m.in + m.dur) / fd * W;
  Object.assign($('#mWin').style, { left: x0 + 'px', width: Math.max(3, x1 - x0) + 'px' });
  $('#mInT').textContent = fmt(m.in); $('#mOutT').textContent = fmt(m.in + m.dur);
  $('#mLenT').textContent = `lấy ${m.dur.toFixed(1)}s / cả bài ${fmt(fd)}`;
}
let tdrag = null;
$('#mTrim').addEventListener('pointerdown', e => {
  const m = S.music[S.msel]; if (!m) return;
  e.preventDefault(); document.activeElement?.blur();   // rời ô nhập → Ctrl+Z hoàn tác nhạc, không phải chữ trong ô
  const r = $('#mTrim').getBoundingClientRect(), fd = fileDur(m), sx = fd / r.width, x = e.clientX - r.left;
  const dl = Math.abs(x - m.in / sx), dr = Math.abs(x - (m.in + m.dur) / sx);
  let mode = Math.min(dl, dr) < 10 ? (dl <= dr ? 'l' : 'r') : (x > m.in / sx && x < (m.in + m.dur) / sx ? 'w' : 'jump');
  snapshotMusic();
  if (mode === 'jump') { m.in = r2(clamp(x * sx - m.dur / 2, 0, fd - m.dur)); mode = 'w'; trimChanged(); }
  tdrag = { m, mode, x0: e.clientX, in0: m.in, out0: m.in + m.dur, sx, fd, max: maxDur() };
  $('#mTrim').setPointerCapture(e.pointerId);
});
$('#mTrim').addEventListener('pointermove', e => {
  if (!tdrag) {   // con trỏ: mép = kéo đầu, trong khung = trượt
    const m = S.music[S.msel]; if (!m) return;
    const r = $('#mTrim').getBoundingClientRect(), sx = fileDur(m) / r.width, x = e.clientX - r.left;
    const edge = Math.min(Math.abs(x - m.in / sx), Math.abs(x - (m.in + m.dur) / sx)) < 10;
    $('#mTrim').style.cursor = edge ? 'ew-resize' : x > m.in / sx && x < (m.in + m.dur) / sx ? 'grab' : 'pointer'; return;
  }
  const { m, mode, in0, out0, fd, max } = tdrag, d = (e.clientX - tdrag.x0) * tdrag.sx;
  if (mode === 'l') { m.in = clamp(in0 + d, Math.max(0, out0 - max), out0 - MIN_CLIP); m.dur = out0 - m.in; }
  else if (mode === 'r') m.dur = clamp(out0 + d, in0 + MIN_CLIP, Math.min(fd, in0 + max)) - in0;
  else m.in = clamp(in0 + d, 0, fd - m.dur);
  m.in = r2(m.in); m.dur = r2(m.dur); fitFades(m);
  trimChanged();
});
$('#mTrim').addEventListener('pointerup', () => { if (!tdrag) return; tdrag = null; syncMusic(true); });
function trimChanged() {
  renderMusicTrack(); renderInspector();
  if (!trimAud.paused) { const m = S.music[S.msel]; if (m && (trimAud.currentTime < m.in || trimAud.currentTime > m.in + m.dur)) trimAud.currentTime = m.in; }
}

// nghe thử đúng khúc đã chọn
const trimAud = new Audio();
trimAud.onplay = () => { $('#mPrev').textContent = '⏸ Dừng'; };
trimAud.onpause = () => { $('#mPrev').textContent = '▶ Nghe đoạn đã chọn'; $('#mTrimPh').style.display = 'none'; };
$('#mPrev').onclick = async () => {
  const m = S.music[S.msel]; if (!m) return;
  if (!trimAud.paused) return trimAud.pause();
  pause();
  if (trimAud.dataset.f !== m.f.id) {
    trimAud.dataset.f = m.f.id; trimAud.src = m.f.url;
    await new Promise(r => trimAud.addEventListener('loadedmetadata', r, { once: true }));
  }
  trimAud.currentTime = m.in; trimAud.volume = Math.min(1, m.vol);
  trimAud.play().catch(err => status('⚠️ ' + err.message, 'err'));
};
function tickTrim() {   // gọi mỗi khung hình: dừng ở cuối khúc + vạch đang phát
  if (trimAud.paused) return;
  const m = S.music[S.msel];
  if (!m || trimAud.dataset.f !== m.f.id || trimAud.currentTime >= m.in + m.dur) return trimAud.pause();
  const W = $('#mTrim').clientWidth, ph = $('#mTrimPh');
  ph.style.display = 'block'; ph.style.left = trimAud.currentTime / fileDur(m) * W + 'px';
}

// ── Cắt video kiểu CapCut: không phá huỷ ──────────────────────────────────────
// S.video.segs = các đoạn giữ lại {in, out} (giây của file gốc), nối liền nhau trên timeline. Tách/xoá/kéo mép chỉ đổi
// danh sách này nên tức thì; xem trước nhảy hình theo đoạn; lúc xuất server mới cắt thật (trường ``segments``).
// Phụ đề dồn theo video (lời gắn với hình), nhạc nền giữ nguyên vị trí như track nhạc độc lập trong CapCut.
const MIN_SEG = 0.3;
let playSeg = -1, vdrag = null;
function vSegs() {
  const v = S.video; if (!v) return [];
  if (!v.segs && v.duration) v.segs = [{ in: 0, out: v.duration }];
  return v.segs || [];
}
const segLen = s => s.out - s.in;
function videoLen() { const ss = vSegs(); return ss.length ? ss.reduce((a, s) => a + segLen(s), 0) : S.video?.duration || 0; }
const segStart = i => vSegs().slice(0, i).reduce((a, s) => a + segLen(s), 0);
function segAt(t) {   // vị trí trên timeline → đoạn + giây tương ứng trong file gốc
  let a = 0;
  for (const [i, s] of vSegs().entries()) { const b = a + segLen(s); if (t < b - 1e-6) return { i, s, start: a, src: s.in + Math.max(0, t - a) }; a = b; }
  return null;
}
function cutSegments() {   // danh sách gửi server; rỗng = chưa cắt gì, dùng nguyên video
  const ss = vSegs(), d = S.video?.duration || 0;
  if (ss.length <= 1 && (!ss[0] || (ss[0].in < 0.01 && ss[0].out > d - 0.01))) return [];
  return ss.map(s => ({ start: r2(s.in), end: r2(s.out) }));
}
function renderVideoTrack(dur) {
  const z = S.zoom, ss = vSegs();
  if (!S.video) { $('#trVideo').innerHTML = ''; return; }
  if (!ss.length) { $('#trVideo').innerHTML = `<div class="clip video" style="left:0;width:${(S.video.duration || dur) * z}px"><span>${esc(S.video.name)}</span></div>`; return; }
  let a = 0;
  $('#trVideo').innerHTML = ss.map((s, i) => {
    const left = a * z, w = Math.max(4, segLen(s) * z - 1); a += segLen(s);
    const label = ss.length > 1 ? `Đoạn ${i + 1} · ${segLen(s).toFixed(1)}s` : esc(S.video.name);
    return `<div class="clip video vseg ${i === S.vsel ? 'sel' : ''}" data-s="${i}" style="left:${left}px;width:${w}px" title="Kéo mép để cắt · bấm để chọn"><span>${label}</span></div>`;
  }).join('');
}
function renderVideoBox(s) {
  $('#vSegInfo').innerHTML = `<span>Đoạn</span><b>${S.vsel + 1}/${vSegs().length}</b><span>Trong file gốc</span><b>${fmt(s.in)} → ${fmt(s.out)}</b>
    <span>Độ dài</span><b>${segLen(s).toFixed(2)}s</b><span>Video sau khi cắt</span><b>${fmt(videoLen())}</b>`;
  $('#vDel').disabled = vSegs().length < 2;
  $('#vDel').title = vSegs().length < 2 ? 'Đây là đoạn duy nhất: tách trước rồi xoá phần không cần' : 'Xoá đoạn này (Delete)';
}
function selectVideoSeg(i) {
  S.vsel = i; if (i >= 0) { S.sel = -1; S.msel = -1; document.querySelector('[data-pane=pCue]').click(); }
  renderTimeline(); renderInspector();
}
function snapshotVideo() {
  musicHist.push(JSON.stringify({ video: S.video.id, segs: vSegs(), cues: S.cues })); if (musicHist.length > 60) musicHist.shift();
}
function undoVideo(snap) {
  if (!S.video || snap.video !== S.video.id) return status('Video đã đổi, không hoàn tác được lần cắt cũ');
  S.video.segs = snap.segs; S.cues = snap.cues; S.sel = -1; S.vsel = -1;
  S.t = clamp(S.t, 0, totalDur()); afterVideoEdit('↶ Đã hoàn tác');
}
function afterVideoEdit(msg) {
  if (S.playing) { clockBase = S.t; clockStart = performance.now(); }
  syncMedia(true); renderAll(); schedulePreview(); status(msg);
}
// Bỏ khoảng [a, b] trên timeline: câu sau dồn lên, câu nằm trọn trong khoảng bị xoá, câu vắt qua mép bị cắt bớt
function rippleDelete(a, b) {
  const L = b - a, selected = S.cues[S.sel];
  S.cues = S.cues.filter(c => {
    if (c.end <= a) return true;
    if (c.start >= b) { c.start = r2(c.start - L); c.end = r2(c.end - L); return true; }
    const start = Math.min(c.start, a), end = c.end > b ? c.end - L : a;
    if (end - start < MIN_SEG) return false;
    c.start = r2(start); c.end = r2(end); return true;
  });
  S.sel = S.cues.indexOf(selected);
}
function rippleInsert(at, L) {   // kéo mép lấy lại hình: câu từ vị trí đó trở đi lùi xuống, câu vắt qua được kéo dài
  S.cues.forEach(c => {
    if (c.start >= at - 1e-3) { c.start = r2(c.start + L); c.end = r2(c.end + L); }
    else if (c.end > at) c.end = r2(c.end + L);
  });
}
function splitVideo() {
  const t = now(), h = segAt(t);
  if (!h) return status(S.video ? '⚠️ Đầu phát đang nằm ngoài video' : '⚠️ Hãy nạp video trước', 'err');
  if (h.src - h.s.in < MIN_SEG || h.s.out - h.src < MIN_SEG) return status('⚠️ Đầu phát quá sát mép đoạn', 'err');
  snapshotVideo();
  vSegs().splice(h.i + 1, 0, { in: h.src, out: h.s.out }); h.s.out = h.src;
  S.vsel = h.i + 1; S.sel = -1; S.msel = -1; document.querySelector('[data-pane=pCue]').click();
  renderTimeline(); renderInspector(); status('✂ Đã tách video. Chọn đoạn thừa rồi bấm Xoá (Delete)');
}
function splitAny() { if (S.msel >= 0 || !S.video) splitMusic(); else splitVideo(); }
function deleteVideoSeg() {
  const ss = vSegs(), s = ss[S.vsel]; if (!s) return;
  if (ss.length < 2) return status('⚠️ Đây là đoạn duy nhất: tách trước rồi xoá phần không cần', 'err');
  snapshotVideo();
  const a = segStart(S.vsel); rippleDelete(a, a + segLen(s)); ss.splice(S.vsel, 1); S.vsel = -1;
  S.t = clamp(Math.min(S.t, a), 0, totalDur());
  afterVideoEdit('🗑 Đã xoá đoạn video');
}
function trimToPlayhead(side) {
  const t = now(), h = segAt(t);
  if (!h) return status('⚠️ Đầu phát đang nằm ngoài video', 'err');
  if (side === 'l' ? h.s.out - h.src < MIN_SEG || h.src - h.s.in < 0.01 : h.src - h.s.in < MIN_SEG || h.s.out - h.src < 0.01)
    return status('⚠️ Đầu phát quá sát mép đoạn', 'err');
  snapshotVideo();
  if (side === 'l') { rippleDelete(h.start, t); h.s.in = h.src; S.t = h.start; }
  else { rippleDelete(t, h.start + segLen(h.s)); h.s.out = h.src; }
  S.vsel = h.i; afterVideoEdit('✂ Đã cắt đoạn video');
}
$('#vSplit').onclick = splitVideo;
$('#vDel').onclick = deleteVideoSeg;
$('#delSegBtn').onclick = deleteVideoSeg;
$('#vTrimL').onclick = () => trimToPlayhead('l');
$('#vTrimR').onclick = () => trimToPlayhead('r');
const segEdge = (e, el) => { const r = el.getBoundingClientRect(), x = e.clientX - r.left, edge = Math.min(8, r.width / 3);
  return x < edge ? 'l' : x > r.width - edge ? 'r' : ''; };
$('#trVideo').addEventListener('pointerdown', e => {
  document.activeElement?.blur();
  const el = e.target.closest('.vseg');
  if (!el) { if (S.vsel >= 0) selectVideoSeg(-1); return seekDrag(e); }
  const i = +el.dataset.s, ss = vSegs(), s = ss[i], mode = segEdge(e, el);
  selectVideoSeg(i);
  if (!mode) return seekDrag(e);
  vdrag = { i, s, mode, x0: e.clientX, in0: s.in, out0: s.out, st: segStart(i), moved: false,
            lo: ss[i - 1]?.out ?? 0, hi: ss[i + 1]?.in ?? S.video.duration };
  $('#trVideo').setPointerCapture(e.pointerId);
});
$('#trVideo').addEventListener('pointermove', e => {
  if (!vdrag) return;
  if (!vdrag.moved && Math.abs(e.clientX - vdrag.x0) <= 3) return;
  if (!vdrag.moved) { vdrag.moved = true; snapshotVideo(); }
  const { s, mode, in0, out0, lo, hi } = vdrag, dt = (e.clientX - vdrag.x0) / S.zoom;
  if (mode === 'l') s.in = r2(clamp(in0 + dt, lo, out0 - MIN_SEG)); else s.out = r2(clamp(out0 + dt, in0 + MIN_SEG, hi));
  renderTimeline(); renderInspector();
});
$('#trVideo').addEventListener('pointerup', () => {
  if (!vdrag) return;
  const { s, mode, in0, out0, st, moved } = vdrag; vdrag = null;
  if (!moved) return;
  const end0 = st + out0 - in0;
  if (mode === 'l') { const d = s.in - in0; if (d > 0) rippleDelete(st, st + d); else if (d < 0) rippleInsert(st, -d); }
  else { const d = out0 - s.out; if (d > 0) rippleDelete(end0 - d, end0); else if (d < 0) rippleInsert(end0, -d); }
  S.t = clamp(S.t, 0, totalDur());
  afterVideoEdit('✂ Đã cắt đoạn video');
});

// ── Dịch video ────────────────────────────────────────────────────────────────
for (const id of ['trLang', 'trCtx', 'trAsr', 'trLlm']) { const el = $('#' + id); el.value = store.get(id, el.value);
  el.addEventListener('change', () => { store.set(id, el.value); if (id === 'trLlm') checkLlm(); }); }
{ const el = $('#trSep'); el.checked = store.get('trSep', true); el.onchange = () => store.set('trSep', el.checked); }
const llmModel = () => $('#trLlm').value.trim() || S.llmDefault || 'qwen3:8b';
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function pollJob(jid, onUpdate) {
  for (;;) {
    const j = await api('/api/jobs/' + jid); onUpdate && onUpdate(j);
    if (j.state === 'done') return j.result;
    if (j.state === 'error') throw new Error(j.error);
    await sleep(800);
  }
}
function renderJob(el, j) {
  const cur = j.steps.find(x => x.progress < 1);
  const steps = j.steps.map(st => { const p = st.progress, cls = p >= 1 ? 'done' : st === cur ? 'run' : '';
    return `<div class="step ${cls}"><div class="row"><span>${p >= 1 ? '✓' : cls ? '●' : '○'}</span><span class="grow">${esc(st.name)}</span><span>${Math.round(p * 100)}%</span></div>
      <div class="bar"><i style="width:${p * 100}%"></i></div></div>`; }).join('');
  el.innerHTML = `<div class="steps">${steps}</div><div class="joblog">${esc(j.log.slice(-3).join('\n'))}</div>`;
}
async function checkLlm() {
  const box = $('#llmBox');
  try {
    const r = await api('/api/llm_status?model=' + encodeURIComponent(llmModel()));
    S.llmDefault = r.default; $('#trLlm').placeholder = r.default;
    S.llmReady = r.running && r.has_model;
    box.innerHTML = !r.running
      ? `<div class="note warn">Chưa mở <b>Ollama</b> (bộ dịch chạy trên máy). Hãy mở ứng dụng Ollama rồi <a href="#" id="llmRe">kiểm tra lại</a>.</div>`
      : r.has_model ? `<div class="note good">✓ Bộ dịch sẵn sàng · ${esc(llmModel())}</div>`
      : `<div class="note warn">Chưa có model dịch <b>${esc(llmModel())}</b> (~5 GB, tải một lần).<div class="row" style="margin-top:6px"><button class="grow" id="llmPull">⬇ Tải model</button></div></div>`;
  } catch (e) { box.innerHTML = `<div class="note warn">${esc(e.message)}</div>`; }
}
$('#llmBox').addEventListener('click', async e => {
  if (e.target.id === 'llmRe') { e.preventDefault(); checkLlm(); }
  if (e.target.id === 'llmPull') {
    e.target.disabled = true;
    try {
      const { job } = await postJSON('/api/llm_pull', { model: llmModel() });
      await pollJob(job, j => { e.target.textContent = `⬇ Đang tải… ${Math.round(j.steps[0].progress * 100)}%`; });
      status('✅ Đã tải model dịch');
    } catch (err) { status('⚠️ ' + err.message, 'err'); }
    checkLlm();
  }
});
document.querySelector('[data-pane=pTrans]').addEventListener('click', checkLlm);

$('#trBtn').onclick = async () => {
  if (!S.video) return status('⚠️ Hãy nạp video ở tab Media trước', 'err');
  if (S.cues.some(c => c.text.trim()) && !confirm('Thay phụ đề hiện tại bằng bản dịch mới?')) return;
  pause();
  const btn = $('#trBtn'), prog = $('#trProg'); btn.disabled = true; prog.innerHTML = '';
  try {
    const { job } = await postJSON('/api/localize', { video: S.video.id, src_lang: $('#trLang').value || null,
      separate: $('#trSep').checked, asr_model: $('#trAsr').value, llm_model: llmModel(), context: $('#trCtx').value });
    busyCount++;
    let r;
    try { r = await pollJob(job, j => { renderJob(prog, j); status(j.log.at(-1) || 'Đang dịch video…', 'busy'); }); }
    finally { busyCount--; }
    S.lang = r.lang;
    if (r.background) { S.bg = r.background; bgAud.src = r.background.url; $('#orig').value = 0; $('#orig').dispatchEvent(new Event('input')); }
    setCues(r.cues, 'Bản dịch tự động');
    const empty = r.cues.filter(c => !c.text.trim()).length;
    prog.insertAdjacentHTML('beforeend', `<div class="note good" style="margin-top:8px">✓ Đã dịch ${r.cues.length} câu, đang sinh giọng…<br>
      Kiểm tra lời trên timeline: <span style="color:var(--bad)">đỏ</span> = quá dài → bấm vào câu để sửa hoặc 🌐 dịch lại.${empty ? `<br>⚠️ ${empty} câu chưa dịch được.` : ''}</div>`);
    document.querySelector('[data-pane=pCue]').click();
  } catch (e) { status('⚠️ ' + e.message, 'err'); prog.insertAdjacentHTML('beforeend', `<div class="note warn" style="margin-top:8px">${esc(e.message)}</div>`); }
  finally { btn.disabled = false; }
};
$('#cueTr').onclick = async () => {
  const i = S.sel, c = S.cues[i]; if (!c || !c.src) return;
  const before = S.cues.slice(Math.max(0, i - 6), i).map(x => ({ src: x.src || '', text: x.text }));
  const r = await task('Đang dịch lại câu…', () => postJSON('/api/translate_line', { src: c.src, start: c.start, end: c.end,
    next_start: S.cues[i + 1] ? S.cues[i + 1].start : null, before, src_lang: S.lang || $('#trLang').value || 'zh',
    context: $('#trCtx').value, llm_model: llmModel() }), 'Đã dịch lại');
  c.text = r.text; $('#cText').value = r.text; renderTimeline(); renderInspector(); schedulePreview(300);
};

// ── Che sub gốc ───────────────────────────────────────────────────────────────
let drawing = false, drawFrom = null;
S.cover = store.get('cover', null);
$('#coverMode').value = store.get('coverMode', '');
function videoRect() {   // vị trí khung hình thật bên trong #screen (object-fit: contain)
  const sw = $('#screen').clientWidth, sh = $('#screen').clientHeight, vw = vid.videoWidth || 9, vh = vid.videoHeight || 16;
  const k = Math.min(sw / vw, sh / vh), w = vw * k, h = vh * k;
  return { left: (sw - w) / 2, top: (sh - h) / 2, w, h };
}
function renderCover() {
  const box = $('#coverBox'), mode = $('#coverMode').value, ov = $('#subov');
  const on = S.video && S.cover && (mode || drawing);
  box.className = on ? 'on ' + (drawing ? '' : mode) : '';
  $('#coverBtn').classList.toggle('on', !!(mode && S.cover));
  if (on) { const r = videoRect(), c = S.cover;
    Object.assign(box.style, { left: r.left + c.x * r.w + 'px', top: r.top + c.y * r.h + 'px', width: c.w * r.w + 'px', height: c.h * r.h + 'px' }); }
  if (S.video && S.cover && mode && !drawing) { const r = videoRect(), c = S.cover;   // vietsub nằm giữa vùng che
    Object.assign(ov.style, { left: r.left + c.x * r.w + 'px', right: 'auto', width: c.w * r.w + 'px', bottom: 'auto',
      top: r.top + (c.y + c.h / 2) * r.h + 'px', transform: 'translateY(-50%)' });
  } else ov.removeAttribute('style');
}
function startDraw() {
  if (!S.video) return status('⚠️ Hãy nạp video trước', 'err');
  pause(); drawing = true; $('#screen').classList.add('drawing'); $('#stage').classList.add('drawing'); renderCover();
}
function stopDraw() { drawing = false; drawFrom = null; $('#screen').classList.remove('drawing'); $('#stage').classList.remove('drawing'); renderCover(); }
$('#coverBtn').onclick = e => { e.currentTarget.blur(); drawing ? stopDraw() : startDraw(); };
$('#coverDraw').onclick = startDraw;
$('#coverMode').onchange = e => { store.set('coverMode', e.target.value); if (e.target.value && !S.cover) startDraw(); renderCover(); };
const relPt = e => { const b = $('#screen').getBoundingClientRect(), r = videoRect();
  return { x: clamp((e.clientX - b.left - r.left) / r.w, 0, 1), y: clamp((e.clientY - b.top - r.top) / r.h, 0, 1) }; };
$('#screen').addEventListener('pointerdown', e => { if (!drawing) return; e.preventDefault(); drawFrom = relPt(e); $('#screen').setPointerCapture(e.pointerId); });
$('#screen').addEventListener('pointermove', e => {
  if (!drawing || !drawFrom) return; const p = relPt(e);
  S.cover = { x: Math.min(p.x, drawFrom.x), y: Math.min(p.y, drawFrom.y), w: Math.abs(p.x - drawFrom.x), h: Math.abs(p.y - drawFrom.y) };
  renderCover();
});
$('#screen').addEventListener('pointerup', () => {
  if (!drawing || !drawFrom) return;
  if (!S.cover || S.cover.w < 0.02 || S.cover.h < 0.01) { drawFrom = null; return; }
  const k = v => Math.round(v * 10000) / 10000; S.cover = { x: k(S.cover.x), y: k(S.cover.y), w: k(S.cover.w), h: k(S.cover.h) };
  store.set('cover', S.cover);
  if (!$('#coverMode').value) { $('#coverMode').value = 'blur'; store.set('coverMode', 'blur'); }
  stopDraw(); status('✅ Đã đặt vùng che sub gốc, sẽ áp dụng khi xuất video');
});
addEventListener('resize', renderCover);

// ── Render all ────────────────────────────────────────────────────────────────
function renderAll() {
  const hasVid = !!S.video;
  vid.style.display = hasVid ? 'block' : 'none';
  $('#empty').style.display = hasVid ? 'none' : (S.cues.length ? 'none' : 'block');
  $('#exportBtn').textContent = hasVid ? '⬇ Xuất video' : '⬇ Xuất audio';
  renderMedia(); renderTimeline(); renderInspector(); renderCover();
}

S.showSubs = store.get('showSubs', true);
function toggleSubs(v) {
  S.showSubs = v ?? !S.showSubs; store.set('showSubs', S.showSubs);
  $('#ccBtn').classList.toggle('on', S.showSubs);
  $('#ccBtn').title = (S.showSubs ? 'Đang hiện' : 'Đang ẩn') + ' phụ đề xem trước — bấm để ' + (S.showSubs ? 'ẩn' : 'hiện') + ' (phím C)';
  drawFrame();
}
$('#ccBtn').onclick = e => { toggleSubs(); e.currentTarget.blur(); };
toggleSubs(S.showSubs);

applyVolumes();
loadVoices().catch(e => status('⚠️ ' + e.message, 'err'));
if (FEATURES.translate && $('#pTrans').classList.contains('on')) checkLlm();
renderAll(); loop();

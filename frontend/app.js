const PLATFORM_META = {
  all: { placeholder: 'https://www.youtube.com/watch?v=...\nhttps://www.instagram.com/reel/...', hint: 'Paste one or more URLs (one per line for batch download).', mode: 'video' },
  youtube: { placeholder: 'https://www.youtube.com/watch?v=...\nhttps://youtu.be/...', hint: 'YouTube videos, Shorts, MP3 audio, subtitles, or playlists.', mode: 'video' },
  instagram: { placeholder: 'https://www.instagram.com/reel/...\nhttps://www.instagram.com/p/...', hint: 'Instagram Reels, videos, and posts.', mode: 'video' },
  facebook: { placeholder: 'https://www.facebook.com/watch/?v=...\nhttps://fb.watch/...', hint: 'Facebook videos and Reels.', mode: 'video' },
  social: { placeholder: 'https://x.com/user/status/...\nhttps://www.dailymotion.com/video/...', hint: 'X / Twitter media and Dailymotion videos.', mode: 'video' },
  direct: { placeholder: 'https://example.com/archive.zip\nhttps://example.com/photo.jpg', hint: 'Direct HTTP/HTTPS files, images, audio, and documents.', mode: 'file' },
};

let allJobs = [];
let lastInspected = null;
let notificationsEnabled = true;
let queueFilter = 'all';
let currentRole = 'admin';

function headers() {
  return { 'Content-Type': 'application/json', 'X-CSRF-Token': window.__LDP_CSRF__ || '' };
}

function esc(s) {
  return String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

function fmtBytes(b) {
  if (!b || b <= 0) return 'Unknown';
  const u = ['B', 'KB', 'MB', 'GB', 'TB'];
  let i = 0; let v = Number(b);
  while (v >= 1024 && i < u.length - 1) { v /= 1024; i++; }
  return `${v.toFixed(1)} ${u[i]}`;
}

function toast(msg, type = 'ok') {
  if (!notificationsEnabled) return;
  const root = document.getElementById('toast-root');
  const el = document.createElement('div');
  el.className = `toast ${type}`;
  el.textContent = msg;
  root.appendChild(el);
  setTimeout(() => el.remove(), 3500);
}

function toggleSidebar() {
  const sb = document.getElementById('sidebar');
  const bd = document.getElementById('sidebar-backdrop');
  const open = sb.classList.toggle('open');
  if (bd) bd.classList.toggle('open', open);
}

function closeSidebar() {
  document.getElementById('sidebar')?.classList.remove('open');
  document.getElementById('sidebar-backdrop')?.classList.remove('open');
}

function switchView(name, btn) {
  document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
  document.querySelectorAll('.nav-item').forEach(b => b.classList.remove('active'));
  const view = document.getElementById(`view-${name}`);
  if (view) view.classList.add('active');
  if (btn) btn.classList.add('active');
  closeSidebar();
  if (name === 'history') loadHistory();
  if (name === 'files') loadFiles();
  if (name === 'stats') loadStats();
}

function applyTheme(t) {
  document.documentElement.setAttribute('data-theme', t);
  localStorage.setItem('ldp_theme', t);
  const sun = '<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="5"/><line x1="12" y1="1" x2="12" y2="3"/><line x1="12" y1="21" x2="12" y2="23"/><line x1="4.22" y1="4.22" x2="5.64" y2="5.64"/><line x1="18.36" y1="18.36" x2="19.78" y2="19.78"/><line x1="1" y1="12" x2="3" y2="12"/><line x1="21" y1="12" x2="23" y2="12"/><line x1="4.22" y1="19.78" x2="5.64" y2="18.36"/><line x1="18.36" y1="5.64" x2="19.78" y2="4.22"/></svg><span>Light</span>';
  const moon = '<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg><span>Dark</span>';
  document.getElementById('theme-btn').innerHTML = t === 'dark' ? sun : moon;
}

function toggleTheme() {
  const cur = document.documentElement.getAttribute('data-theme') || 'dark';
  applyTheme(cur === 'dark' ? 'light' : 'dark');
}
applyTheme(localStorage.getItem('ldp_theme') || 'dark');

function selectPlatform(key, btn) {
  document.querySelectorAll('.platform-chip').forEach(c => c.classList.remove('active'));
  if (btn) btn.classList.add('active');
  const m = PLATFORM_META[key] || PLATFORM_META.all;
  document.getElementById('url-input').placeholder = m.placeholder;
  document.getElementById('platform-hint').textContent = m.hint;
  document.getElementById('mode-sel').value = m.mode;
}

function autoExpand(el) {
  el.style.height = 'auto';
  el.style.height = Math.min(180, el.scrollHeight) + 'px';
}

async function pasteUrl() {
  try {
    const txt = await navigator.clipboard.readText();
    if (txt) {
      const el = document.getElementById('url-input');
      el.value = el.value ? `${el.value.trim()}\n${txt.trim()}` : txt.trim();
      autoExpand(el);
    }
  } catch { toast('Clipboard permission denied; paste manually with Ctrl+V.', 'err'); }
}

function clearInput() {
  const el = document.getElementById('url-input');
  el.value = '';
  el.style.height = 'auto';
  document.getElementById('preview-area').innerHTML = '';
  lastInspected = null;
}

async function inspectUrl() {
  const raw = document.getElementById('url-input').value.trim();
  const first = raw.split(/\r?\n/)[0]?.trim();
  if (!first) { toast('Paste a URL first.', 'err'); return; }
  const area = document.getElementById('preview-area');
  area.innerHTML = '<div class="skeleton"></div>';
  try {
    const res = await fetch('/api/inspect', { method: 'POST', headers: headers(), body: JSON.stringify({ url: first }) });
    const d = await res.json();
    if (!d.ok) { area.innerHTML = ''; toast(d.error || 'Could not inspect URL.', 'err'); return; }
    lastInspected = d;
    area.innerHTML = `
      <div class="preview-card">
        ${d.thumbnail ? `<img class="preview-thumb" src="${esc(d.thumbnail)}" alt="Thumbnail" />` : ''}
        <div style="flex:1;min-width:200px">
          <div class="job-title">${esc(d.title)}</div>
          <div class="job-meta">${esc(d.platform)}${d.duration ? ` • ${esc(d.duration)}` : ''}${d.estimated_size ? ` • ~${fmtBytes(d.estimated_size)}` : ''}</div>
          ${d.resolutions?.length ? `<div class="job-meta" style="margin-top:4px">Available: ${esc(d.resolutions.join(', '))}</div>` : ''}
        </div>
      </div>`;
  } catch {
    area.innerHTML = '';
    toast('Failed to connect to local engine.', 'err');
  }
}

async function startDownload() {
  const raw = document.getElementById('url-input').value.trim();
  const urls = raw.split(/\r?\n/).map(s => s.trim()).filter(Boolean);
  if (!urls.length) { toast('Paste at least one URL.', 'err'); return; }
  const mode = document.getElementById('mode-sel').value;
  const file_format = document.getElementById('format-sel').value;
  const quality = document.getElementById('quality-sel').value;
  let queued = 0;
  for (const url of urls) {
    const res = await fetch('/api/jobs', {
      method: 'POST',
      headers: headers(),
      body: JSON.stringify({
        url, mode, quality, file_format,
        title: lastInspected?.url === url ? lastInspected.title : '',
        thumbnail: lastInspected?.url === url ? lastInspected.thumbnail : '',
      }),
    });
    const d = await res.json();
    if (d.ok) queued++;
    else toast(d.error || 'Failed to queue URL', 'err');
  }
  if (queued > 0) {
    toast(`Queued ${queued} download(s).`, 'ok');
    clearInput();
  }
  refreshJobs();
}

function renderJobCard(j) {
  const canPause = j.status === 'downloading';
  const canResume = j.status === 'paused';
  const canCancel = ['queued', 'downloading', 'paused', 'processing'].includes(j.status);
  const canRetry = ['failed', 'cancelled'].includes(j.status);
  const hasFile = j.status === 'completed' && j.filepath;
  const isAdmin = currentRole === 'admin';
  return `
    <div class="job-card">
      <div class="job-top">
        <div style="min-width:0;flex:1">
          <div class="job-title">${esc(j.filename || j.title)}</div>
          <div class="job-meta">${esc(j.platform)} • ${esc(j.mode.toUpperCase())} (${esc(j.file_format)}) ${esc(j.quality)} • ${fmtBytes(j.file_size)}${j.requested_by ? ` • By: ${esc(j.requested_by)}` : ''}</div>
        </div>
        <span class="badge-st ${esc(j.status)}">${esc(j.status)}</span>
      </div>
      <div class="progress-track"><div class="progress-fill" style="width:${Number(j.progress || 0)}%"></div></div>
      <div class="job-foot">
        <span>${Number(j.progress || 0).toFixed(1)}% • ${esc(j.speed)} • ETA: ${esc(j.eta)}${j.error ? ` • <span style="color:var(--err)">${esc(j.error)}</span>` : ''}</span>
        <div class="btn-row">
          <button class="btn-sm" ${canPause ? '' : 'disabled'} onclick="jobAction('${j.id}','pause')"><svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="6" y="4" width="4" height="16"/><rect x="14" y="4" width="4" height="16"/></svg><span>Pause</span></button>
          <button class="btn-sm" ${canResume ? '' : 'disabled'} onclick="jobAction('${j.id}','resume')"><svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polygon points="5 3 19 12 5 21 5 3"/></svg><span>Resume</span></button>
          <button class="btn-sm btn-danger" ${canCancel ? '' : 'disabled'} onclick="jobAction('${j.id}','cancel')"><svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg><span>Cancel</span></button>
          <button class="btn-sm" ${canRetry ? '' : 'disabled'} onclick="jobAction('${j.id}','retry')"><svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="23 4 23 10 17 10"/><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"/></svg><span>Retry</span></button>
          ${hasFile ? `<a class="btn-sm btn-link btn-primary" href="/api/jobs/${j.id}/file" target="_blank">Open File</a>` : ''}
          ${hasFile && isAdmin ? `<button class="btn-sm" onclick="jobAction('${j.id}','open-folder')">Open Folder</button>` : ''}
          <button class="btn-sm" data-url="${esc(j.url)}" onclick="copyText(this.dataset.url, 'URL copied')">Copy Link</button>
          ${isAdmin && j.status === 'failed' && /settings|sign-in/i.test(j.error || '') ? `<button class="btn-sm btn-primary" onclick="switchView('settings', document.querySelector('[data-view=settings]'))">Fix in Settings</button>` : ''}
          ${isAdmin ? `<button class="btn-sm" aria-label="Delete" onclick="removeJob('${j.id}')"><svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/></svg></button>` : ''}
        </div>
      </div>
    </div>`;
}

function applyProfile(p) {
  const m = document.getElementById('mode-sel');
  const f = document.getElementById('format-sel');
  const q = document.getElementById('quality-sel');
  if (p === 'best') { m.value = 'video'; f.value = 'mp4'; q.value = 'best'; }
  else if (p === 'balanced') { m.value = 'video'; f.value = 'mp4'; q.value = '720'; }
  else if (p === 'saver') { m.value = 'video'; f.value = 'mp4'; q.value = '360'; }
  else if (p === 'audio') { m.value = 'audio'; f.value = 'mp3'; q.value = 'best'; }
  toast(`Preset applied: ${p}`, 'ok');
}

function setQueueFilter(filter, btn) {
  queueFilter = filter;
  document.querySelectorAll('#queue-tabs [data-qf]').forEach(b => b.classList.remove('btn-primary'));
  if (btn) btn.classList.add('btn-primary');
  renderQueues(allJobs);
}

function renderQueues(jobs) {
  allJobs = jobs || [];
  const active = allJobs.filter(j => ['queued', 'downloading', 'paused', 'processing'].includes(j.status));
  document.getElementById('active-count').textContent = String(active.length);
  const filtered = queueFilter === 'all'
    ? allJobs
    : queueFilter === 'active'
      ? active
      : allJobs.filter(j => j.status === queueFilter);
  const empty = '<div class="job-meta">No downloads in this view yet.</div>';
  document.getElementById('dashboard-queue').innerHTML = filtered.slice(0, 15).map(renderJobCard).join('') || empty;
  document.getElementById('active-queue').innerHTML = active.map(renderJobCard).join('') || '<div class="job-meta">No active downloads.</div>';
}

async function refreshJobs() {
  try {
    const d = await (await fetch('/api/jobs')).json();
    if (d.ok) renderQueues(d.jobs);
  } catch {}
}

async function jobAction(id, act) {
  await fetch(`/api/jobs/${id}/${act}`, { method: 'POST', headers: headers(), body: '{}' });
  refreshJobs();
}

async function removeJob(id) {
  await fetch(`/api/jobs/${id}`, { method: 'DELETE', headers: headers() });
  refreshJobs();
  loadHistory();
}

async function clearHistory() {
  await fetch('/api/jobs/clear', { method: 'POST', headers: headers(), body: '{}' });
  toast('Cleared inactive history.', 'ok');
  refreshJobs();
  loadHistory();
}

async function loadHistory() {
  const q = encodeURIComponent(document.getElementById('hist-search').value.trim());
  const st = encodeURIComponent(document.getElementById('hist-status').value);
  const sort = encodeURIComponent(document.getElementById('hist-sort').value);
  const d = await (await fetch(`/api/jobs?status=${st}&search=${q}&sort=${sort}`)).json();
  document.getElementById('history-list').innerHTML = (d.jobs || []).map(renderJobCard).join('') || '<div class="job-meta">No matching history records.</div>';
}

let cachedFiles = [];

async function copyText(txt, msg = 'Copied!') {
  try {
    await navigator.clipboard.writeText(txt);
    toast(msg, 'ok');
  } catch {
    toast('Clipboard permission denied.', 'err');
  }
}

async function checkSha256(path, name) {
  const res = await fetch(`/api/files/checksum?path=${encodeURIComponent(path)}`);
  const d = await res.json();
  if (d.ok) {
    await copyText(d.sha256, `SHA-256 copied for ${name}: ${d.sha256.slice(0, 16)}...`);
  } else {
    toast(d.detail || 'Could not compute checksum.', 'err');
  }
}

async function deleteDiskFile(path, name) {
  if (!confirm(`Permanently delete "${name}" from your PC? This cannot be undone.`)) return;
  const res = await fetch(`/api/files?path=${encodeURIComponent(path)}`, {
    method: 'DELETE',
    headers: headers(),
  });
  const d = await res.json();
  if (d.ok) {
    toast(`Deleted ${name} from disk.`, 'ok');
    loadFiles();
    loadMetaAndSettings();
  } else {
    toast(d.detail || d.error || 'Could not delete file.', 'err');
  }
}

function renderFiles() {
  const q = (document.getElementById('files-search')?.value || '').trim().toLowerCase();
  const cat = document.getElementById('files-cat')?.value || 'all';
  const isAdmin = currentRole === 'admin';
  const filtered = cachedFiles.filter(f => {
    if (cat !== 'all' && f.category !== cat) return false;
    if (q && !f.name.toLowerCase().includes(q) && !f.category.toLowerCase().includes(q)) return false;
    return true;
  });
  document.getElementById('files-list').innerHTML = filtered.map(f => `
    <div class="job-card">
      <div class="job-top">
        <div style="min-width:0;flex:1">
          <div class="job-title">${esc(f.name)}</div>
          <div class="job-meta">${esc(f.category)} • ${fmtBytes(f.size)} • ${esc(f.path)}</div>
        </div>
        <div class="btn-row">
          <button class="btn-sm" data-path="${esc(f.path)}" data-name="${esc(f.name)}" onclick="checkSha256(this.dataset.path, this.dataset.name)">SHA-256</button>
          ${isAdmin ? `<button class="btn-sm btn-danger" data-path="${esc(f.path)}" data-name="${esc(f.name)}" onclick="deleteDiskFile(this.dataset.path, this.dataset.name)">Delete Permanently</button>` : ''}
        </div>
      </div>
    </div>`).join('') || '<div class="job-meta">No matching files found.</div>';
}

async function loadFiles() {
  const d = await (await fetch('/api/files')).json();
  cachedFiles = d.files || [];
  renderFiles();
}

async function loadStats() {
  const s = await (await fetch('/api/stats')).json();
  const c = s.file_counts || {};
  document.getElementById('stats-grid').innerHTML = `
    <div class="stat-box"><div class="job-meta">Storage Used</div><div class="stat-val">${fmtBytes(s.total_bytes)}</div></div>
    <div class="stat-box"><div class="job-meta">Completed Jobs</div><div class="stat-val">${s.completed_jobs || 0}</div></div>
    <div class="stat-box"><div class="job-meta">Failed Jobs</div><div class="stat-val">${s.failed_jobs || 0}</div></div>
    <div class="stat-box"><div class="job-meta">Videos / Audio</div><div class="stat-val">${c.Videos || 0} / ${c.Audio || 0}</div></div>
    <div class="stat-box"><div class="job-meta">Images / Docs</div><div class="stat-val">${c.Images || 0} / ${c.Documents || 0}</div></div>`;
  if (currentRole === 'admin') {
    const monCard = document.getElementById('admin-monitor-card');
    if (monCard) monCard.style.display = 'block';
    try {
      const a = await (await fetch('/api/admin/clients')).json();
      if (a.ok) {
        const pinEl = document.getElementById('pin-info');
        if (pinEl) {
          pinEl.innerHTML = a.lan_access
            ? `LAN Mode: <strong>Enabled</strong> • Admin PIN: <code>${esc(a.admin_pin)}</code> • Guest Wi-Fi PIN: <code>${esc(a.guest_pin)}</code>`
            : 'LAN Mode: <strong>Localhost Only</strong> (Enable in Settings → Optional LAN Access to let Wi-Fi devices connect).';
        }
        const cl = document.getElementById('clients-list');
        if (cl) {
          cl.innerHTML = (a.clients || []).map(c => `
            <div class="job-card">
              <div class="job-top">
                <div><div class="job-title">${esc(c.ip)} <span class="badge-st ${c.role === 'admin' ? 'completed' : 'queued'}">${esc(c.role)}</span></div>
                <div class="job-meta">Requests: ${c.requests || 0}${c.last_action ? ` • Last: ${esc(c.last_action)}` : ''}</div></div>
              </div>
            </div>`).join('') || '<div class="job-meta">No Wi-Fi clients recorded yet.</div>';
        }
      }
    } catch {}
  }
}

async function submitLanPin() {
  const pin = document.getElementById('lan-pin-input').value.trim();
  if (!pin) return;
  const res = await fetch('/api/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ pin }),
  });
  if (res.ok) {
    document.getElementById('lan-auth-modal').style.display = 'none';
    await loadMetaAndSettings();
    refreshJobs();
    toast('Unlocked!', 'ok');
  } else {
    toast('Invalid PIN.', 'err');
  }
}

async function loadMetaAndSettings() {
  try {
    const h = await (await fetch('/api/health')).json();
    document.getElementById('engine-dot').classList.add('online');
    document.getElementById('engine-label').textContent = 'Engine Online';
    document.getElementById('host-pill').textContent = window.location.origin;
    document.getElementById('deps-pill').textContent = `yt-dlp ${h.yt_dlp_version || 'ready'}${h.ffmpeg ? ' + FFmpeg' : ' (no FFmpeg)'}`;
    if (h.disk_free_bytes) document.getElementById('disk-pill').textContent = `Free: ${fmtBytes(h.disk_free_bytes)}`;
    if (h.version) document.getElementById('ver-pill').textContent = `v${h.version}`;

    currentRole = h.role || 'admin';
    const rolePill = document.getElementById('role-pill');
    if (rolePill) rolePill.textContent = currentRole === 'admin' ? 'Admin' : 'Wi-Fi Guest';

    const modal = document.getElementById('lan-auth-modal');
    if (h.auth_required && modal) {
      modal.style.display = 'flex';
      return;
    }

    if (currentRole !== 'admin') {
      const sb = document.querySelector('[data-view=settings]');
      if (sb) sb.style.display = 'none';
      const topSet = document.getElementById('top-settings-btn');
      if (topSet) topSet.style.display = 'none';
      return;
    }

    const s = (await (await fetch('/api/settings')).json()).settings || {};
    document.getElementById('cfg-dir').value = s.download_dir || '';
    document.getElementById('cfg-conc').value = s.max_concurrent ?? 3;
    document.getElementById('cfg-qual').value = s.default_quality || '720';
    document.getElementById('cfg-fmt').value = s.default_format || 'video';
    document.getElementById('cfg-retry').value = s.retry_count ?? 2;
    document.getElementById('cfg-limit').value = s.speed_limit_kbps ?? 0;
    document.getElementById('cfg-size').value = s.max_file_size_mb ?? 2048;
    document.getElementById('cfg-ret').value = s.history_retention_days ?? 90;
    document.getElementById('cfg-lang').value = s.language || 'en';
    document.getElementById('cfg-cookies-browser').value = s.cookies_browser || '';
    document.getElementById('cfg-cookies-file').value = s.cookies_file || '';
    document.getElementById('cfg-org').value = String(Boolean(s.auto_organize));
    document.getElementById('cfg-notif').value = String(Boolean(s.notifications));
    document.getElementById('cfg-lan').value = String(Boolean(s.lan_access));
    notificationsEnabled = Boolean(s.notifications);
    document.getElementById('quality-sel').value = s.default_quality || '720';
  } catch {
    document.getElementById('engine-dot').classList.remove('online');
    document.getElementById('engine-label').textContent = 'Engine Offline';
  }
}

async function saveSettings() {
  const payload = {
    download_dir: document.getElementById('cfg-dir').value.trim(),
    max_concurrent: Number(document.getElementById('cfg-conc').value || 3),
    default_quality: document.getElementById('cfg-qual').value,
    default_format: document.getElementById('cfg-fmt').value,
    retry_count: Number(document.getElementById('cfg-retry').value || 2),
    speed_limit_kbps: Number(document.getElementById('cfg-limit').value || 0),
    max_file_size_mb: Number(document.getElementById('cfg-size').value || 2048),
    history_retention_days: Number(document.getElementById('cfg-ret').value || 90),
    language: document.getElementById('cfg-lang').value,
    cookies_browser: document.getElementById('cfg-cookies-browser').value,
    cookies_file: document.getElementById('cfg-cookies-file').value.trim(),
    auto_organize: document.getElementById('cfg-org').value === 'true',
    notifications: document.getElementById('cfg-notif').value === 'true',
    lan_access: document.getElementById('cfg-lan').value === 'true',
  };
  const res = await fetch('/api/settings', { method: 'POST', headers: headers(), body: JSON.stringify(payload) });
  const d = await res.json();
  if (d.ok) {
    notificationsEnabled = Boolean(d.settings.notifications);
    toast('Settings saved locally.', 'ok');
  } else {
    toast(d.error || 'Invalid setting value.', 'err');
  }
}

function connectSSE() {
  try {
    const es = new EventSource('/api/events');
    es.onmessage = ev => {
      try { renderQueues(JSON.parse(ev.data)); } catch {}
    };
    es.onerror = () => {
      es.close();
      setTimeout(connectSSE, 3000);
    };
  } catch {
    setInterval(refreshJobs, 1500);
  }
}

loadMetaAndSettings();
refreshJobs();
connectSSE();

document.addEventListener('keydown', e => {
  if ((e.ctrlKey || e.metaKey) && e.key === 'Enter' && document.activeElement?.id === 'url-input') {
    e.preventDefault();
    startDownload();
  } else if (e.key === 'Escape' && document.activeElement?.id === 'url-input') {
    clearInput();
  }
});

function toggleAiDrawer() {
  const d = document.getElementById('ai-drawer');
  if (d) d.style.display = d.style.display === 'none' ? 'flex' : 'none';
}

async function askAi(text) {
  const box = document.getElementById('ai-messages');
  if (!text || !box) return;
  box.innerHTML += `<div class="ai-msg user">${esc(text)}</div>`;
  box.scrollTop = box.scrollHeight;
  try {
    const res = await fetch('/api/assistant', {
      method: 'POST',
      headers: headers(),
      body: JSON.stringify({ message: text }),
    });
    const d = await res.json();
    box.innerHTML += `<div class="ai-msg bot">${esc(d.reply || d.error || 'No response.')}</div>`;
  } catch {
    box.innerHTML += `<div class="ai-msg bot">Could not reach local assistant.</div>`;
  }
  box.scrollTop = box.scrollHeight;
}

function sendAi() {
  const inp = document.getElementById('ai-input');
  const txt = (inp?.value || '').trim();
  if (!txt) return;
  inp.value = '';
  askAi(txt);
}

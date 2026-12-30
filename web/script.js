const TOKEN = window.__UNIGRAB_TOKEN__ || '';

function apiHeaders(extra = {}) {
  return { 'Content-Type': 'application/json', 'X-UniGrab-Token': TOKEN, ...extra };
}

function toggleTheme() {
  const root = document.documentElement;
  const isDark = root.getAttribute('data-theme') === 'dark';
  const next = isDark ? 'light' : 'dark';
  root.setAttribute('data-theme', next);
  document.getElementById('theme-btn').textContent = next === 'dark' ? '☀️ Light' : '🌙 Dark';
  try { localStorage.setItem('unigrab_theme', next); } catch (e) {}
}

(function initTheme() {
  try {
    const saved = localStorage.getItem('unigrab_theme');
    if (saved === 'light' || saved === 'dark') {
      document.documentElement.setAttribute('data-theme', saved);
      document.getElementById('theme-btn').textContent = saved === 'dark' ? '☀️ Light' : '🌙 Dark';
    }
  } catch (e) {}
})();

function toggleSettings() {
  const el = document.getElementById('settings-card');
  el.style.display = el.style.display === 'none' ? 'block' : 'none';
}

async function pasteFromClipboard() {
  try {
    const txt = await navigator.clipboard.readText();
    if (txt) document.getElementById('url-input').value = txt.trim();
  } catch (e) {
    document.getElementById('url-input').focus();
  }
}

function esc(s) {
  return String(s || '').replace(/[&<>"']/g, c => ({ '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;' }[c]));
}

function setStatus(msg, cls = '') {
  const el = document.getElementById('status-line');
  el.className = 'status-line ' + cls;
  el.textContent = msg;
}

async function inspectUrl() {
  const raw = document.getElementById('url-input').value.trim();
  const firstUrl = raw.split(/\r?\n/).map(s => s.trim()).find(Boolean);
  const area = document.getElementById('formats-area');
  if (!firstUrl) { setStatus('Please paste a URL first.', 'err'); return; }
  setStatus('Inspecting URL and extracting available qualities...');
  area.innerHTML = '';
  try {
    const res = await fetch('/api/inspect', {
      method: 'POST',
      headers: apiHeaders(),
      body: JSON.stringify({ url: firstUrl })
    });
    const data = await res.json();
    if (!data.ok) {
      setStatus(data.error || 'Could not inspect URL.', 'err');
      return;
    }
    setStatus(`Found ${data.formats.length} formats for "${data.title}" (${data.platform})`, 'ok');
    area.innerHTML = `<div class="formats-grid">` + data.formats.map(f => `
      <div class="fmt-card">
        <div>
          <div style="font-weight:600;font-size:0.86rem">${esc(f.label)}</div>
          <div class="job-meta">${esc(f.size)} • ${esc(f.ext)}</div>
        </div>
        <button class="btn-sm btn-primary" onclick="queueSingle('${encodeURIComponent(firstUrl)}','${f.audio_only ? 'audio' : 'video'}','${esc(f.quality).replace('p','')}')">⬇</button>
      </div>
    `).join('') + `</div>`;
  } catch (e) {
    setStatus('Error contacting local engine.', 'err');
  }
}

async function queueSingle(encUrl, mode, quality) {
  const url = decodeURIComponent(encUrl);
  const q = ['360','480','720','1080','2160','best'].includes(quality) ? quality : '720';
  await enqueueUrl(url, mode, q);
  refreshJobs();
}

async function enqueueUrl(url, mode, quality) {
  const res = await fetch('/api/jobs', {
    method: 'POST',
    headers: apiHeaders(),
    body: JSON.stringify({ url, mode, quality })
  });
  return res.json();
}

const PLATFORM_META = {
  all: {
    placeholder: 'https://www.youtube.com/watch?v=...\nhttps://www.instagram.com/reel/...\nhttps://www.facebook.com/watch/?v=...',
    hint: 'Supports YouTube, Instagram Reels/Posts, Facebook Videos/Reels, Dailymotion, X, and Direct Files.',
    mode: 'video',
  },
  youtube: {
    placeholder: 'https://www.youtube.com/watch?v=...\nhttps://youtu.be/...',
    hint: 'YouTube Video, Shorts, Audio (MP3), or Playlist. If YouTube asks for sign-in, choose Browser Cookies in Settings.',
    mode: 'video',
  },
  instagram: {
    placeholder: 'https://www.instagram.com/reel/...\nhttps://www.instagram.com/p/...',
    hint: 'Instagram Downloader: Supports Reels, Videos, and Posts. For private/restricted IG content, set Browser Cookies in Settings.',
    mode: 'video',
  },
  facebook: {
    placeholder: 'https://www.facebook.com/watch/?v=...\nhttps://www.facebook.com/reel/...\nhttps://fb.watch/...',
    hint: 'Facebook Downloader: Supports FB Videos, Reels, and fb.watch links. For private/group videos, set Browser Cookies in Settings.',
    mode: 'video',
  },
  social: {
    placeholder: 'https://www.dailymotion.com/video/...\nhttps://x.com/user/status/...',
    hint: 'Supports Dailymotion, X / Twitter, Reddit, Vimeo, TikTok, and Twitch clips.',
    mode: 'video',
  },
  direct: {
    placeholder: 'https://example.com/sample.mp4\nhttps://example.com/archive.zip',
    hint: 'Direct File & Image Downloader with Resume support.',
    mode: 'file',
  },
};

function selectPlatform(key, btn) {
  document.querySelectorAll('.platform-chip').forEach(el => el.classList.remove('active'));
  if (btn) btn.classList.add('active');
  const meta = PLATFORM_META[key] || PLATFORM_META.all;
  const input = document.getElementById('url-input');
  const hint = document.getElementById('platform-hint');
  const modeSel = document.getElementById('mode-sel');
  if (input) input.placeholder = meta.placeholder;
  if (hint) hint.textContent = meta.hint;
  if (modeSel && meta.mode) modeSel.value = meta.mode;
}

async function startBatchDownload() {
  const raw = document.getElementById('url-input').value.trim();
  const urls = raw.split(/\r?\n/).map(s => s.trim()).filter(Boolean);
  if (!urls.length) { setStatus('Please paste at least one URL.', 'err'); return; }

  const mode = document.getElementById('mode-sel').value;
  const quality = document.getElementById('quality-sel').value;
  const btn = document.getElementById('dl-btn');
  btn.disabled = true;
  let okCount = 0;
  let lastErr = '';
  for (const u of urls) {
    try {
      const data = await enqueueUrl(u, mode, quality);
      if (data.ok) okCount++;
      else lastErr = data.error || 'Failed';
    } catch (e) {
      lastErr = 'Connection error';
    }
  }
  btn.disabled = false;
  if (okCount > 0) {
    setStatus(`Queued ${okCount} download(s) — saving to your PC folder!`, 'ok');
    document.getElementById('url-input').value = '';
    document.getElementById('formats-area').innerHTML = '';
  } else {
    setStatus(lastErr || 'Failed to queue download.', 'err');
  }
  refreshJobs();
}

async function jobAction(id, action) {
  await fetch(`/api/jobs/${id}/${action}`, { method: 'POST', headers: apiHeaders(), body: '{}' });
  refreshJobs();
}

async function clearHistory() {
  await fetch('/api/jobs/clear', { method: 'POST', headers: apiHeaders(), body: '{}' });
  refreshJobs();
}

async function saveSettings() {
  const download_dir = document.getElementById('cfg-dir').value.trim();
  const max_file_size_mb = Number(document.getElementById('cfg-size').value || 2048);
  const cookies_browser = document.getElementById('cfg-cookies').value;
  const cookies_file = document.getElementById('cfg-cookies-file').value.trim();
  const res = await fetch('/api/settings', {
    method: 'POST',
    headers: apiHeaders(),
    body: JSON.stringify({ download_dir, max_file_size_mb, cookies_browser, cookies_file })
  });
  const data = await res.json();
  const msg = document.getElementById('settings-msg');
  if (data.ok) {
    msg.className = 'status-line ok';
    msg.textContent = 'Saved! Folder: ' + data.settings.download_dir;
  } else {
    msg.className = 'status-line err';
    msg.textContent = data.error || 'Failed to save settings.';
  }
}

async function refreshJobs() {
  try {
    const res = await fetch('/api/jobs');
    const data = await res.json();
    const list = data.jobs || [];
    const el = document.getElementById('queue-list');
    if (!list.length) {
      el.innerHTML = `<div class="job-meta">No downloads yet. Paste a link above and click Download!</div>`;
      return;
    }
    el.innerHTML = list.map(j => {
      const btns = [];
      if (j.status === 'downloading') btns.push(`<button class="btn-sm" onclick="jobAction('${j.id}','pause')">⏸ Pause</button>`);
      if (j.status === 'paused') btns.push(`<button class="btn-sm btn-primary" onclick="jobAction('${j.id}','resume')">▶ Resume</button>`);
      if (j.status === 'queued' || j.status === 'downloading' || j.status === 'paused') btns.push(`<button class="btn-sm btn-danger" onclick="jobAction('${j.id}','cancel')">✕ Cancel</button>`);
      if (j.status === 'failed' || j.status === 'canceled') btns.push(`<button class="btn-sm" onclick="jobAction('${j.id}','retry')">↻ Retry</button>`);
      if (j.status === 'completed' && j.filepath) btns.push(`<a class="btn-link btn-sm btn-primary" href="/api/jobs/${j.id}/file" download>💾 Save Copy</a>`);

      return `
        <div class="job-card">
          <div class="job-top">
            <div style="min-width:0;flex:1">
              <div class="job-title">${esc(j.title)}</div>
              <div class="job-meta">${esc(j.platform)} • ${esc(j.mode.toUpperCase())} ${j.quality} • ${esc(j.filename || j.url)}</div>
            </div>
            <span class="badge-st ${esc(j.status)}">${esc(j.status)}</span>
          </div>
          <div class="progress-track"><div class="progress-fill" style="width:${Number(j.progress || 0)}%"></div></div>
          <div class="job-foot">
            <span>${Number(j.progress || 0).toFixed(1)}% • ${esc(j.speed)} • ETA: ${esc(j.eta)}${j.error ? ` • <span style="color:var(--err)">${esc(j.error)}</span>` : ''}</span>
            <div class="btn-row">${btns.join('')}</div>
          </div>
        </div>
      `;
    }).join('');
  } catch (e) {}
}

async function loadMeta() {
  try {
    const h = await (await fetch('/api/health')).json();
    document.getElementById('engine-status').textContent = h.yt_dlp
      ? `yt-dlp ${h.yt_dlp_version || 'ready'}${h.ffmpeg ? ' + ffmpeg' : ''}`
      : 'Direct + yt-dlp';
    const s = await (await fetch('/api/settings')).json();
    if (s.download_dir) document.getElementById('cfg-dir').value = s.download_dir;
    if (s.max_file_size_mb) document.getElementById('cfg-size').value = s.max_file_size_mb;
    if (typeof s.cookies_browser === 'string') document.getElementById('cfg-cookies').value = s.cookies_browser;
    if (typeof s.cookies_file === 'string') document.getElementById('cfg-cookies-file').value = s.cookies_file;
  } catch (e) {}
}

loadMeta();
refreshJobs();
setInterval(refreshJobs, 1000);

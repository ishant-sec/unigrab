"""HTTP Web Dashboard & Streaming Media Download Server for UniGrab."""

from __future__ import annotations

import json
import shutil
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional

from .engine import check_dependencies, download_media, inspect_url

DASHBOARD_HTML = r"""<!DOCTYPE html>
<html lang="en" data-theme="light">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>UniGrab — All-in-One Video &amp; Audio Downloader</title>
<style>
  :root {
    --bg: #f8fafc;
    --surface: #ffffff;
    --surface-2: #f1f5f9;
    --border: #e2e8f0;
    --text: #0f172a;
    --muted: #64748b;
    --accent: #0f172a;
    --accent-text: #ffffff;
    --ok: #15803d;
    --ok-bg: #ecfdf5;
    --warn: #b45309;
    --err: #b91c1c;
    --brand: #2563eb;
  }
  [data-theme="dark"] {
    --bg: #0b1120;
    --surface: #111827;
    --surface-2: #1e293b;
    --border: #1f2937;
    --text: #f8fafc;
    --muted: #94a3b8;
    --accent: #f8fafc;
    --accent-text: #0f172a;
    --ok: #4ade80;
    --ok-bg: #052e16;
    --brand: #3b82f6;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.5;
  }
  header {
    position: sticky;
    top: 0;
    z-index: 20;
    background: var(--surface);
    border-bottom: 1px solid var(--border);
    padding: 12px 24px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }
  .brand {
    display: flex;
    align-items: center;
    gap: 10px;
    font-weight: 700;
    font-size: 1.08rem;
  }
  .brand-dot {
    width: 10px;
    height: 10px;
    border-radius: 50%;
    background: #16a34a;
  }
  .hdr-right {
    display: flex;
    align-items: center;
    gap: 10px;
  }
  .pill {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 5px 11px;
    border-radius: 999px;
    border: 1px solid var(--border);
    background: var(--surface-2);
    font-size: 0.78rem;
    color: var(--muted);
    font-weight: 500;
  }
  main {
    max-width: 920px;
    margin: 0 auto;
    padding: 28px 18px 60px;
    display: flex;
    flex-direction: column;
    gap: 20px;
  }
  .hero {
    text-align: center;
    display: flex;
    flex-direction: column;
    gap: 10px;
    align-items: center;
  }
  .hero h1 {
    margin: 0;
    font-size: clamp(1.6rem, 3.6vw, 2.3rem);
    letter-spacing: -0.02em;
  }
  .hero p {
    margin: 0;
    color: var(--muted);
    max-width: 600px;
    font-size: 0.95rem;
  }
  .platforms {
    display: flex;
    flex-wrap: wrap;
    justify-content: center;
    gap: 8px;
    margin-top: 4px;
  }
  .card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 16px;
    padding: 18px;
  }
  .input-row {
    display: flex;
    gap: 10px;
    flex-wrap: wrap;
  }
  input[type="url"], input[type="text"] {
    flex: 1;
    min-width: 220px;
    padding: 12px 14px;
    border-radius: 10px;
    border: 1px solid var(--border);
    background: var(--bg);
    color: var(--text);
    font-size: 0.95rem;
    outline: none;
  }
  input:focus { border-color: var(--brand); }
  button {
    font-family: inherit;
    cursor: pointer;
    border-radius: 10px;
    border: 1px solid var(--border);
    padding: 10px 16px;
    font-size: 0.9rem;
    font-weight: 600;
    transition: opacity 0.15s, transform 0.1s;
  }
  button:active { transform: scale(0.98); }
  button:disabled { opacity: 0.6; cursor: not-allowed; }
  .btn-primary {
    background: var(--accent);
    color: var(--accent-text);
    border-color: var(--accent);
  }
  .btn-sec {
    background: var(--surface-2);
    color: var(--text);
  }
  .btn-dl {
    background: var(--brand);
    color: #ffffff;
    border-color: var(--brand);
    padding: 7px 14px;
    font-size: 0.84rem;
    text-decoration: none;
    border-radius: 8px;
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-weight: 600;
  }
  .status-msg {
    margin-top: 10px;
    font-size: 0.86rem;
    color: var(--muted);
  }
  .status-msg.err { color: var(--err); }
  .media-head {
    display: flex;
    gap: 16px;
    flex-wrap: wrap;
    align-items: flex-start;
  }
  .thumb {
    width: 210px;
    aspect-ratio: 16 / 9;
    border-radius: 10px;
    object-fit: cover;
    background: var(--surface-2);
    border: 1px solid var(--border);
  }
  .media-meta {
    flex: 1;
    min-width: 220px;
    display: flex;
    flex-direction: column;
    gap: 6px;
  }
  .media-title {
    margin: 0;
    font-size: 1.08rem;
  }
  .formats-list {
    margin-top: 16px;
    display: flex;
    flex-direction: column;
    gap: 8px;
  }
  .fmt-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding: 10px 12px;
    border-radius: 10px;
    border: 1px solid var(--border);
    background: var(--bg);
    flex-wrap: wrap;
  }
  .fmt-left {
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
  }
  .tag {
    font-size: 0.75rem;
    font-weight: 700;
    padding: 3px 8px;
    border-radius: 6px;
    background: var(--surface-2);
    border: 1px solid var(--border);
    text-transform: uppercase;
  }
  .tag.audio { background: var(--ok-bg); color: var(--ok); }
  .history-item {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 8px 0;
    border-bottom: 1px solid var(--border);
    font-size: 0.86rem;
  }
  .history-item:last-child { border-bottom: none; }
</style>
</head>
<body>
<header>
  <div class="brand">
    <span class="brand-dot"></span>
    <span>UniGrab</span>
    <span class="pill" id="engine-pill">yt-dlp checking...</span>
  </div>
  <div class="hdr-right">
    <button class="btn-sec" id="theme-btn" onclick="toggleTheme()">🌙 Dark</button>
  </div>
</header>

<main>
  <section class="hero">
    <h1>All-in-One Media Downloader</h1>
    <p>Paste any video or audio link from YouTube, Instagram, Facebook, Dailymotion, TikTok, X, Reddit, and 1,000+ sites to fetch and download instantly.</p>
    <div class="platforms">
      <span class="pill">YouTube</span>
      <span class="pill">Instagram</span>
      <span class="pill">Facebook</span>
      <span class="pill">Dailymotion</span>
      <span class="pill">TikTok</span>
      <span class="pill">X / Twitter</span>
      <span class="pill">SoundCloud</span>
      <span class="pill">+1,000 Sites</span>
    </div>
  </section>

  <section class="card">
    <div class="input-row">
      <input type="url" id="url-input" placeholder="Paste link here (e.g. https://www.youtube.com/watch?v=...)" onkeydown="if(event.key==='Enter')fetchFormats()" />
      <button class="btn-sec" onclick="pasteUrl()">Paste</button>
      <button class="btn-primary" id="fetch-btn" onclick="fetchFormats()">Fetch Formats</button>
    </div>
    <div id="status-msg" class="status-msg"></div>
  </section>

  <section class="card" id="result-card" style="display:none"></section>

  <section class="card" id="history-card" style="display:none">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
      <strong>Recent Links</strong>
      <button class="btn-sec" style="padding:4px 10px;font-size:0.78rem" onclick="clearHistory()">Clear</button>
    </div>
    <div id="history-list"></div>
  </section>
</main>

<script>
const HIST_KEY = 'unigrab_history_v1';

function toggleTheme() {
  const root = document.documentElement;
  const dark = root.getAttribute('data-theme') === 'dark';
  root.setAttribute('data-theme', dark ? 'light' : 'dark');
  document.getElementById('theme-btn').textContent = dark ? '🌙 Dark' : '☀️ White';
}

async function pasteUrl() {
  try {
    const txt = await navigator.clipboard.readText();
    if (txt) {
      document.getElementById('url-input').value = txt.trim();
      fetchFormats();
    }
  } catch (e) {
    document.getElementById('url-input').focus();
  }
}

function saveHistory(item) {
  let list = [];
  try { list = JSON.parse(localStorage.getItem(HIST_KEY) || '[]'); } catch (e) {}
  list = list.filter(x => x.url !== item.url);
  list.unshift({ url: item.url, title: item.title, platform: item.platform });
  list = list.slice(0, 10);
  try { localStorage.setItem(HIST_KEY, JSON.stringify(list)); } catch (e) {}
  renderHistory();
}

function clearHistory() {
  try { localStorage.removeItem(HIST_KEY); } catch (e) {}
  renderHistory();
}

function renderHistory() {
  let list = [];
  try { list = JSON.parse(localStorage.getItem(HIST_KEY) || '[]'); } catch (e) {}
  const card = document.getElementById('history-card');
  const el = document.getElementById('history-list');
  if (!list.length) { card.style.display = 'none'; return; }
  card.style.display = 'block';
  el.innerHTML = list.map(x => `
    <div class="history-item">
      <div style="min-width:0;flex:1">
        <div style="font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(x.title)}</div>
        <div style="font-size:0.76rem;color:var(--muted)">${esc(x.platform)} • ${esc(x.url)}</div>
      </div>
      <button class="btn-sec" style="padding:5px 10px;font-size:0.78rem" onclick="loadFromHistory('${encodeURIComponent(x.url)}')">Load</button>
    </div>
  `).join('');
}

function loadFromHistory(encUrl) {
  document.getElementById('url-input').value = decodeURIComponent(encUrl);
  fetchFormats();
}

function esc(s) {
  return String(s || '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

async function fetchFormats() {
  const url = document.getElementById('url-input').value.trim();
  const statusEl = document.getElementById('status-msg');
  const btn = document.getElementById('fetch-btn');
  const card = document.getElementById('result-card');
  if (!url) {
    statusEl.className = 'status-msg err';
    statusEl.textContent = 'Please paste a media URL first.';
    return;
  }
  btn.disabled = true;
  btn.textContent = 'Fetching...';
  statusEl.className = 'status-msg';
  statusEl.textContent = 'Inspecting link and extracting available qualities...';
  try {
    const res = await fetch('/api/inspect', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url })
    });
    const data = await res.json();
    if (!data.ok) {
      statusEl.className = 'status-msg err';
      statusEl.textContent = data.error || 'Could not inspect URL.';
      card.style.display = 'none';
    } else {
      statusEl.textContent = `Ready — ${data.formats.length} download options found.`;
      renderResult(data);
      saveHistory(data);
    }
  } catch (e) {
    statusEl.className = 'status-msg err';
    statusEl.textContent = 'Network error while inspecting URL.';
  }
  btn.disabled = false;
  btn.textContent = 'Fetch Formats';
}

function renderResult(data) {
  const card = document.getElementById('result-card');
  card.style.display = 'block';
  const thumbHtml = data.thumbnail ? `<img class="thumb" src="${esc(data.thumbnail)}" alt="Thumbnail" />` : '';
  const rows = (data.formats || []).map(f => {
    const dlUrl = `/api/download?url=${encodeURIComponent(data.url)}&format_id=${encodeURIComponent(f.format_id)}&audio=${f.audio_only ? '1' : '0'}`;
    return `
      <div class="fmt-row">
        <div class="fmt-left">
          <span class="tag ${f.audio_only ? 'audio' : ''}">${esc(f.ext)}</span>
          <strong>${esc(f.label)}</strong>
          <span style="font-size:0.8rem;color:var(--muted)">${esc(f.size)}</span>
        </div>
        <a class="btn-dl" href="${dlUrl}" download>⬇ Download</a>
      </div>
    `;
  }).join('');
  card.innerHTML = `
    <div class="media-head">
      ${thumbHtml}
      <div class="media-meta">
        <div><span class="pill">${esc(data.platform)}</span></div>
        <h3 class="media-title">${esc(data.title)}</h3>
        <div style="font-size:0.84rem;color:var(--muted)">By ${esc(data.uploader)} • Duration: ${esc(data.duration)}</div>
      </div>
    </div>
    <div class="formats-list">${rows}</div>
  `;
}

async function checkHealth() {
  try {
    const res = await fetch('/api/health');
    const data = await res.json();
    const el = document.getElementById('engine-pill');
    if (data.yt_dlp) {
      el.textContent = `yt-dlp ${data.yt_dlp_version || 'ready'}${data.ffmpeg ? ' + ffmpeg' : ''}`;
    } else {
      el.textContent = 'yt-dlp missing (run pip install yt-dlp)';
    }
  } catch (e) {}
}

checkHealth();
renderHistory();
</script>
</body>
</html>
"""


def make_handler():
    class UniGrabHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:
            return

        def _send_cors(self) -> None:
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")

        def do_OPTIONS(self) -> None:
            self.send_response(204)
            self._send_cors()
            self.end_headers()

        def _send_json(self, code: int, data: dict) -> None:
            body = json.dumps(data).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self._send_cors()
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path in ("/", "/index.html"):
                body = DASHBOARD_HTML.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif parsed.path == "/api/health":
                self._send_json(200, check_dependencies())
            elif parsed.path == "/api/download":
                qs = urllib.parse.parse_qs(parsed.query)
                url = (qs.get("url") or [""])[0]
                format_id = (qs.get("format_id") or ["best[ext=mp4]/best"])[0]
                audio_only = (qs.get("audio") or ["0"])[0] == "1"
                res = download_media(url=url, format_id=format_id, audio_only=audio_only)
                if not res.get("ok"):
                    self._send_json(400, res)
                    return
                fpath = res["filepath"]
                fname = res["filename"]
                try:
                    with open(fpath, "rb") as fh:
                        content = fh.read()
                    self.send_response(200)
                    self.send_header("Content-Type", res.get("mime_type", "application/octet-stream"))
                    self.send_header("Content-Disposition", f'attachment; filename="{fname}"')
                    self.send_header("Content-Length", str(len(content)))
                    self.end_headers()
                    self.wfile.write(content)
                finally:
                    if res.get("temp_dir"):
                        shutil.rmtree(res["temp_dir"], ignore_errors=True)
            else:
                self._send_json(404, {"ok": False, "error": "Not found"})

        def do_POST(self) -> None:
            if self.path != "/api/inspect":
                self._send_json(404, {"ok": False, "error": "Not found"})
                return
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length > 0 else b"{}"
            try:
                payload = json.loads(raw.decode("utf-8"))
            except Exception:
                self._send_json(400, {"ok": False, "error": "Invalid JSON body"})
                return
            res = inspect_url(str(payload.get("url") or ""))
            self._send_json(200 if res.get("ok") else 400, res)

    return UniGrabHandler


def run_server(host: str = "127.0.0.1", port: int = 8090) -> None:
    srv = ThreadingHTTPServer((host, port), make_handler())
    print(f"[+] UniGrab Web Downloader listening on http://{host}:{port}/")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n[!] Shutting down UniGrab...")
        srv.server_close()

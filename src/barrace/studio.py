"""Clean dark-mode local Web UI ('barrace studio') using Python stdlib http.server."""

from __future__ import annotations

import io
import json
import tempfile
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .data import RaceDataset, parse_csv, parse_json, to_json
from .export import export_auto
from .physics import SimulationConfig, simulate
from .renderer import RESOLUTION_PRESETS, RenderConfig, render_frame
from .samples import get_sample, list_samples
from .themes import list_themes

_STUDIO_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>barrace studio — Broadcast Bar-Chart Race Renderer</title>
<style>
  :root {
    --bg: #0b0e14;
    --panel: #131823;
    --panel-2: #1a2130;
    --border: #263145;
    --text: #f1f5f9;
    --muted: #94a3b8;
    --accent: #38bdf8;
    --accent-2: #ff8c00;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    background: var(--bg);
    color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Inter", "Segoe UI", sans-serif;
    display: grid;
    grid-template-columns: 380px 1fr;
    height: 100vh;
    overflow: hidden;
  }
  aside {
    background: var(--panel);
    border-right: 1px solid var(--border);
    padding: 18px;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 14px;
  }
  h1 {
    font-size: 18px;
    margin: 0;
    display: flex;
    align-items: center;
    gap: 8px;
    letter-spacing: -0.02em;
  }
  .badge {
    font-size: 11px;
    padding: 2px 7px;
    border-radius: 4px;
    background: rgba(56, 189, 248, 0.16);
    color: var(--accent);
    font-weight: 600;
  }
  label {
    display: block;
    font-size: 12px;
    color: var(--muted);
    margin-bottom: 5px;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.04em;
  }
  select, input[type="number"], input[type="text"], textarea {
    width: 100%;
    background: var(--panel-2);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 8px 10px;
    font-size: 13px;
    font-family: inherit;
  }
  textarea {
    font-family: "IBM Plex Mono", "JetBrains Mono", ui-monospace, monospace;
    font-size: 11.5px;
    min-height: 220px;
    resize: vertical;
    line-height: 1.4;
  }
  .row { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
  .row-3 { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 8px; }
  .check {
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 13px;
    color: var(--text);
    cursor: pointer;
    text-transform: none;
    letter-spacing: 0;
    font-weight: 500;
  }
  button {
    background: var(--accent);
    color: #08101a;
    border: none;
    border-radius: 6px;
    padding: 9px 12px;
    font-size: 13px;
    font-weight: 700;
    cursor: pointer;
    transition: opacity 0.15s;
  }
  button:hover { opacity: 0.9; }
  button.secondary {
    background: var(--panel-2);
    color: var(--text);
    border: 1px solid var(--border);
    font-weight: 600;
  }
  main {
    display: flex;
    flex-direction: column;
    padding: 20px 24px;
    gap: 16px;
    overflow: hidden;
  }
  .preview-wrap {
    flex: 1;
    background: #07090e;
    border: 1px solid var(--border);
    border-radius: 10px;
    display: flex;
    align-items: center;
    justify-content: center;
    overflow: hidden;
    position: relative;
  }
  .preview-wrap img {
    max-width: 100%;
    max-height: 100%;
    object-fit: contain;
    display: block;
  }
  .scrubber {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 14px 18px;
    display: flex;
    align-items: center;
    gap: 14px;
  }
  .scrubber input[type="range"] { flex: 1; accent-color: var(--accent); }
  .mono {
    font-family: "IBM Plex Mono", ui-monospace, monospace;
    font-size: 12px;
    color: var(--muted);
    min-width: 68px;
    text-align: right;
  }
  .status {
    font-size: 12px;
    color: var(--muted);
    min-height: 18px;
  }
  .status.error { color: #f87171; }
  .export-bar { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; }

  /* Keep both work areas reachable when a second column no longer fits. */
  .studio-nav { display: none; }
  #studio-editor, #studio-preview { min-width: 0; }
  #status { max-width: 100%; overflow-wrap: anywhere; }
  :focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
  @media (max-width: 800px) {
    html { scroll-padding-top: 52px; }
    body { display: block; height: auto; overflow: visible; }
    .studio-nav {
      display: flex;
      position: sticky;
      top: 0;
      z-index: 2;
      background: var(--bg);
      border-bottom: 1px solid var(--border);
    }
    .studio-nav a {
      flex: 1;
      color: var(--accent);
      text-align: center;
      padding: 13px 4px;
      font-size: 15px;
      font-weight: 600;
      text-underline-offset: 3px;
    }
    .studio-nav a:focus-visible { outline-offset: -3px; }
    aside { border-right: 0; padding: 14px; overflow: visible; }
    .row { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .row > *, select, input, textarea { min-width: 0; max-width: 100%; }
    button, select, input:not([type="checkbox"]) { min-height: 44px; }
    select, textarea, input[type="text"], input[type="number"] { font-size: 16px; }
    button { white-space: normal; overflow-wrap: anywhere; }
    main { padding: 14px; overflow: visible; }
    .preview-wrap { flex: none; width: 100%; aspect-ratio: 16 / 9; }
    .preview-wrap img { width: 100%; height: 100%; }
    .scrubber { gap: 8px; padding: 8px; }
    .scrubber input[type="range"] { min-width: 0; margin: 0; }
    .mono { min-width: 4ch; }
    .export-bar { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .row-3 { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  }
  @media (max-width: 420px) {
    .row { grid-template-columns: minmax(0, 1fr); }
  }

:root { color-scheme: dark; }
select {
  -webkit-appearance: none;
  appearance: none;
  min-width: 0;
  max-width: 100%;
  padding-right: 30px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  background-image: linear-gradient(45deg, transparent 50%, currentColor 51%),
                    linear-gradient(135deg, currentColor 50%, transparent 51%);
  background-position: right 15px center, right 10px center;
  background-size: 5px 5px;
  background-repeat: no-repeat;
}
@media (forced-colors: active) {
  select { appearance: auto; background-image: none; padding-right: 0; }
}
</style>
</head>
<body>
  <nav class="studio-nav" aria-label="Studio sections">
    <a href="#studio-editor">Settings</a>
    <a href="#studio-preview">Preview</a>
  </nav>
  <aside id="studio-editor" tabindex="-1" aria-label="Settings">
    <h1>barrace studio <span class="badge">v1.0</span></h1>

    <div>
      <label for="sampleSelect">Built-in Sample Dataset</label>
      <div class="row">
        <select id="sampleSelect"></select>
        <button class="secondary" id="loadSampleBtn">Load Sample</button>
      </div>
    </div>

    <div class="row">
      <div>
        <label for="themeSelect">Theme</label>
        <select id="themeSelect"></select>
      </div>
      <div>
        <label for="resSelect">Resolution</label>
        <select id="resSelect">
          <option value="1080p">1080p (16:9)</option>
          <option value="720p" selected>720p (16:9)</option>
          <option value="9:16">Vertical (9:16)</option>
          <option value="1:1">Square (1:1)</option>
        </select>
      </div>
    </div>

    <div class="row-3">
      <div>
        <label for="topN">Top N</label>
        <input id="topN" type="number" min="3" max="20" value="10">
      </div>
      <div>
        <label for="duration">Seconds</label>
        <input id="duration" type="number" min="2" max="60" step="0.5" value="10">
      </div>
      <div>
        <label for="fps">FPS</label>
        <input id="fps" type="number" min="10" max="60" value="24">
      </div>
    </div>

    <label class="check">
      <input id="transparent" type="checkbox"> Transparent background (PNG / WebM alpha)
    </label>

    <div>
      <label for="dataEditor">Data Editor (JSON, Long CSV, or Wide CSV)</label>
      <textarea id="dataEditor" spellcheck="false"></textarea>
    </div>

    <button id="renderBtn">Update Preview</button>

    <div>
      <label>Export Output</label>
      <div class="export-bar">
        <button class="secondary" data-fmt="png">PNG</button>
        <button class="secondary" data-fmt="gif">GIF</button>
        <button class="secondary" data-fmt="mp4">MP4</button>
        <button class="secondary" data-fmt="webm">WebM</button>
      </div>
    </div>

    <div id="status" role="status" class="status">Ready.</div>
  </aside>

  <main id="studio-preview" tabindex="-1" aria-label="Preview">
    <div class="preview-wrap">
      <img id="previewImg" alt="Live bar-chart race preview">
    </div>
    <div class="scrubber">
      <button class="secondary" id="playBtn">Play</button>
      <input id="progressSlider" aria-label="Playback position" type="range" min="0" max="100" value="78">
      <span id="progressLabel" class="mono">78%</span>
    </div>
  </main>

<script>
const sampleSelect = document.getElementById('sampleSelect');
const themeSelect = document.getElementById('themeSelect');
const resSelect = document.getElementById('resSelect');
const topN = document.getElementById('topN');
const duration = document.getElementById('duration');
const fps = document.getElementById('fps');
const transparent = document.getElementById('transparent');
const dataEditor = document.getElementById('dataEditor');
const previewImg = document.getElementById('previewImg');
const progressSlider = document.getElementById('progressSlider');
const progressLabel = document.getElementById('progressLabel');
const statusEl = document.getElementById('status');
const playBtn = document.getElementById('playBtn');

let playing = false;
let playTimer = null;

function setStatus(msg, isError = false) {
  statusEl.textContent = msg;
  statusEl.className = isError ? 'status error' : 'status';
}

function getPayload(extra = {}) {
  return {
    data: dataEditor.value,
    theme: themeSelect.value,
    resolution: resSelect.value,
    top_n: parseInt(topN.value || '10', 10),
    duration: parseFloat(duration.value || '10'),
    fps: parseInt(fps.value || '24', 10),
    transparent: transparent.checked,
    progress: parseInt(progressSlider.value, 10) / 100.0,
    ...extra,
  };
}

async function renderPreview() {
  setStatus('Rendering frame...');
  try {
    const res = await fetch('/api/frame', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(getPayload()),
    });
    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.error || 'Render failed');
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    if (previewImg.dataset.url) URL.revokeObjectURL(previewImg.dataset.url);
    previewImg.dataset.url = url;
    previewImg.src = url;
    setStatus('Frame rendered.');
  } catch (e) {
    setStatus(e.message, true);
  }
}

async function loadSample(name) {
  setStatus('Loading sample...');
  const res = await fetch('/api/sample?name=' + encodeURIComponent(name));
  const txt = await res.text();
  dataEditor.value = txt;
  await renderPreview();
}

async function init() {
  const meta = await (await fetch('/api/meta')).json();
  for (const s of meta.samples) {
    const opt = document.createElement('option');
    opt.value = s.key;
    opt.textContent = s.label;
    sampleSelect.appendChild(opt);
  }
  for (const t of meta.themes) {
    const opt = document.createElement('option');
    opt.value = t.name;
    opt.textContent = t.display_name;
    themeSelect.appendChild(opt);
  }
  await loadSample(meta.samples[0].key);
}

document.getElementById('loadSampleBtn').addEventListener('click', () => loadSample(sampleSelect.value));
document.getElementById('renderBtn').addEventListener('click', renderPreview);
themeSelect.addEventListener('change', renderPreview);
resSelect.addEventListener('change', renderPreview);
transparent.addEventListener('change', renderPreview);

let scrubTimer = null;
progressSlider.addEventListener('input', () => {
  progressLabel.textContent = progressSlider.value + '%';
  clearTimeout(scrubTimer);
  scrubTimer = setTimeout(renderPreview, 60);
});

playBtn.addEventListener('click', () => {
  playing = !playing;
  playBtn.textContent = playing ? 'Pause' : 'Play';
  if (playing) {
    playTimer = setInterval(async () => {
      let next = (parseInt(progressSlider.value, 10) + 4) % 101;
      progressSlider.value = String(next);
      progressLabel.textContent = next + '%';
      await renderPreview();
    }, 260);
  } else {
    clearInterval(playTimer);
  }
});

document.querySelectorAll('[data-fmt]').forEach((btn) => {
  btn.addEventListener('click', async () => {
    const fmt = btn.dataset.fmt;
    setStatus('Exporting ' + fmt.toUpperCase() + '...');
    try {
      const res = await fetch('/api/export', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(getPayload({ format: fmt })),
      });
      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.error || 'Export failed');
      }
      const blob = await res.blob();
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = 'barrace-export.' + fmt;
      a.click();
      setStatus('Exported barrace-export.' + fmt);
    } catch (e) {
      setStatus(e.message, true);
    }
  });
});

init();
</script>
</body>
</html>
"""


def _parse_input_text(text: str) -> RaceDataset:
    stripped = text.strip()
    if stripped.startswith(("{", "[")):
        return parse_json(stripped)
    return parse_csv(stripped)


def _configs_from_payload(payload: dict[str, Any], *, preview: bool = False) -> tuple[SimulationConfig, RenderConfig, float]:
    res_key = str(payload.get("resolution", "720p"))
    w, h = RESOLUTION_PRESETS.get(res_key, (1280, 720))
    if preview and max(w, h) > 1280:
        scale = 1280.0 / max(w, h)
        w = int(round(w * scale))
        h = int(round(h * scale))
    top_n = max(1, min(30, int(payload.get("top_n", 10))))
    duration = max(1.0, min(120.0, float(payload.get("duration", 10.0))))
    fps = max(8, min(60, int(payload.get("fps", 24))))
    progress = max(0.0, min(1.0, float(payload.get("progress", 0.8))))
    theme = str(payload.get("theme", "ft-salmon"))
    transparent = bool(payload.get("transparent", False))

    sim_cfg = SimulationConfig(fps=min(fps, 15) if preview else fps, duration=duration, hold_end=0.0 if preview else 1.0, top_n=top_n)
    render_cfg = RenderConfig(
        width=w,
        height=h,
        theme=theme,
        top_n=top_n,
        supersample=1 if preview else 2,
        transparent=transparent,
    )
    return sim_cfg, render_cfg, progress


class StudioRequestHandler(BaseHTTPRequestHandler):
    """HTTP handler for barrace studio."""

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def _send_json(self, obj: Any, status: int = HTTPStatus.OK) -> None:
        raw = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _send_bytes(self, data: bytes, content_type: str, filename: str | None = None) -> None:
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        if self.path == "/" or self.path.startswith("/index.html"):
            self._send_bytes(_STUDIO_HTML.encode("utf-8"), "text/html; charset=utf-8")
            return
        if self.path == "/api/meta":
            self._send_json(
                {
                    "samples": [{"key": k, "label": lbl} for k, lbl in list_samples()],
                    "themes": [
                        {"name": t.name, "display_name": t.display_name, "description": t.description}
                        for t in list_themes()
                    ],
                }
            )
            return
        if self.path.startswith("/api/sample"):
            name = "world-gdp"
            if "name=" in self.path:
                name = self.path.split("name=", 1)[1].split("&", 1)[0]
            try:
                ds = get_sample(name)
                self._send_bytes(to_json(ds).encode("utf-8"), "application/json; charset=utf-8")
            except KeyError as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.NOT_FOUND)
            return
        self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        try:
            payload = json.loads(body.decode("utf-8"))
        except Exception as exc:
            self._send_json({"error": f"Invalid JSON payload: {exc}"}, status=HTTPStatus.BAD_REQUEST)
            return

        if self.path == "/api/frame":
            try:
                ds = _parse_input_text(str(payload.get("data", "")))
                sim_cfg, render_cfg, progress = _configs_from_payload(payload, preview=True)
                frames = simulate(ds, sim_cfg)
                idx = min(len(frames) - 1, max(0, int(round(progress * (len(frames) - 1)))))
                img = render_frame(ds, frames[idx], render_cfg)
                buf = io.BytesIO()
                img.save(buf, format="PNG")
                self._send_bytes(buf.getvalue(), "image/png")
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if self.path == "/api/export":
            try:
                fmt = str(payload.get("format", "png")).lower().lstrip(".")
                if fmt not in ("png", "gif", "mp4", "webm"):
                    raise ValueError(f"Unsupported export format: {fmt}")
                ds = _parse_input_text(str(payload.get("data", "")))
                sim_cfg, render_cfg, progress = _configs_from_payload(payload, preview=False)
                mime_map = {
                    "png": "image/png",
                    "gif": "image/gif",
                    "mp4": "video/mp4",
                    "webm": "video/webm",
                }
                with tempfile.TemporaryDirectory(prefix="barrace_studio_") as tmp:
                    out_path = Path(tmp) / f"export.{fmt}"
                    export_auto(ds, out_path, sim_config=sim_cfg, render_config=render_cfg, progress=progress)
                    self._send_bytes(out_path.read_bytes(), mime_map[fmt], filename=f"barrace-export.{fmt}")
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)


def create_studio_server(host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    """Create a ThreadingHTTPServer instance serving barrace studio."""
    return ThreadingHTTPServer((host, port), StudioRequestHandler)


def run_studio(host: str = "127.0.0.1", port: int = 8765) -> None:
    """Run the local barrace studio server until Ctrl+C."""
    server = create_studio_server(host, port)
    actual_port = server.server_address[1]
    print(f"barrace studio listening on http://{host}:{actual_port}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping barrace studio.")
    finally:
        server.server_close()

"""Downloader — a phone-friendly page that runs `song` and `manhwa` from a pasted link.

Only fixed commands are run (song-batch / manhwa), links are passed as arguments, never
through a shell. Jobs of the same kind wait for each other (and for runs started from the
terminal), so two `song` runs never write the same log at once.
"""
import json
import os
import queue
import re
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOME = Path(os.environ.get("HOME", "/home/USER"))
BIN = HOME / ".local/bin"
PORT = int(os.environ.get("PORT", "5050"))
URL_RE = re.compile(r"^https?://[^\s<>\"']{3,2000}$")

# pattern of a running download of each kind (pid: host -> terminal runs are seen too)
RUNNING = {
    "song": rf"^python3 -I {re.escape(str(BIN))}/song( |$)",
    "manhwa": rf"^python3 -I {re.escape(str(BIN))}/manhwa( |$)",
}

queues = {"song": queue.Queue(), "manhwa": queue.Queue()}
waiting = {"song": [], "manhwa": []}   # jobs not started yet, for the page
current = {"song": None, "manhwa": None}
lock = threading.Lock()


def busy(kind):
    return subprocess.run(["pgrep", "-f", RUNNING[kind]], capture_output=True).returncode == 0


def command(job):
    if job["kind"] == "song":
        cmd = [str(BIN / "song-batch")]
        if job["name"]:
            cmd += ["-a", job["name"]]
    else:
        cmd = [str(BIN / "manhwa")]
        if job["name"]:
            cmd += ["-n", job["name"]]
    return cmd + job["links"]


def worker(kind):
    q = queues[kind]
    while True:
        job = q.get()
        while busy(kind):                 # a terminal run is going: wait for it
            time.sleep(5)
        with lock:
            waiting[kind].remove(job)
            current[kind] = job
        job["started"] = time.strftime("%H:%M")
        # both commands write their own log (song-log.txt / ~/.cache/manhwa/download.log)
        subprocess.run(command(job), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       cwd=HOME, start_new_session=True)
        with lock:
            current[kind] = None


def progress(kind):
    tool = BIN / ("song-progress" if kind == "song" else "manhwa-progress")
    try:
        p = subprocess.run([str(tool)], capture_output=True, text=True, timeout=20)
        return (p.stdout + p.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"(progress unavailable: {e})"


def series_list():
    try:
        p = subprocess.run([str(BIN / "manhwa"), "--list"], capture_output=True, text=True, timeout=20)
        out = []
        for line in p.stdout.splitlines():
            name, _, url = line.partition("\t")
            m = re.search(r"/([^/]+)/list\?", url)
            out.append({"name": name if name != "(site name)" else
                        (m[1].replace("-", " ").title() if m else url), "url": url})
        return out
    except (OSError, subprocess.TimeoutExpired):
        return []


def short(job):
    return {"kind": job["kind"], "links": len(job["links"]), "name": job["name"],
            "first": job["links"][0], "added": job["added"], "started": job.get("started")}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def send(self, code, body, ctype="application/json"):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            return self.send(200, PAGE, "text/html")
        if self.path == "/api/status":
            with lock:
                state = {k: {"running": short(current[k]) if current[k] else None,
                             "waiting": [short(j) for j in waiting[k]]} for k in queues}
            for k in queues:
                state[k]["progress"] = progress(k)
                state[k]["busy"] = busy(k)
            return self.send(200, json.dumps(state))
        if self.path == "/api/series":
            return self.send(200, json.dumps(series_list()))
        if self.path == "/manifest.json":
            return self.send(200, MANIFEST, "application/manifest+json")
        self.send(404, json.dumps({"error": "not found"}))

    def do_POST(self):
        if self.path != "/api/download":
            return self.send(404, json.dumps({"error": "not found"}))
        try:
            n = int(self.headers.get("Content-Length", 0))
            if n > 200_000:
                raise ValueError("too much text")
            body = json.loads(self.rfile.read(n))
            kind = body.get("kind")
            if kind not in queues:
                raise ValueError("pick Music or Manhwa")
            links = [l.strip() for l in re.split(r"[\s,]+", body.get("links", "")) if l.strip()]
            bad = [l for l in links if not URL_RE.match(l)]
            if not links:
                raise ValueError("paste at least one link")
            if bad:
                raise ValueError(f"not a link: {bad[0][:80]}")
            name = re.sub(r"[\x00-\x1f/\\]", "", (body.get("name") or "")).strip()[:120]
        except (ValueError, json.JSONDecodeError) as e:
            return self.send(400, json.dumps({"error": str(e)}))
        job = {"kind": kind, "links": links, "name": name, "added": time.strftime("%H:%M")}
        with lock:
            waiting[kind].append(job)
        queues[kind].put(job)
        ahead = len(waiting[kind]) - 1 + (1 if current[kind] or busy(kind) else 0)
        self.send(200, json.dumps({"ok": True, "ahead": ahead}))


MANIFEST = json.dumps({
    "name": "Downloader", "short_name": "Downloader", "start_url": "/", "display": "standalone",
    "background_color": "#101114", "theme_color": "#101114",
})

PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="Downloader">
<meta name="theme-color" content="#101114">
<link rel="manifest" href="/manifest.json">
<title>Downloader</title>
<style>
  :root { --bg:#f6f6f4; --card:#fff; --text:#1b1c1f; --muted:#6b6e76; --line:#e3e3df;
          --accent:#3a5bd9; --ok:#1f8a4c; --bad:#c23b3b; --pre:#f0f0ec; }
  @media (prefers-color-scheme: dark) {
    :root { --bg:#101114; --card:#1a1b20; --text:#ececef; --muted:#9a9ca5; --line:#2b2d34;
            --accent:#7b95ff; --ok:#4cc38a; --bad:#ff7a7a; --pre:#14151a; } }
  * { box-sizing: border-box; }
  body { margin:0; background:var(--bg); color:var(--text);
         font:16px/1.45 -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif;
         padding: env(safe-area-inset-top) 0 env(safe-area-inset-bottom); }
  main { max-width: 640px; margin: 0 auto; padding: 20px 16px 40px; }
  h1 { font-size: 22px; margin: 4px 0 16px; letter-spacing: -0.01em; }
  .tabs { display:grid; grid-template-columns:1fr 1fr; gap:4px; background:var(--line);
          padding:4px; border-radius:12px; margin-bottom:16px; }
  .tabs button { border:0; background:transparent; color:var(--muted); padding:10px; border-radius:9px;
                 font:600 15px/1 inherit; font-family:inherit; cursor:pointer; }
  .tabs button[aria-selected="true"] { background:var(--card); color:var(--text);
                 box-shadow:0 1px 2px rgba(0,0,0,.12); }
  .card { background:var(--card); border:1px solid var(--line); border-radius:14px; padding:16px; margin-bottom:14px; }
  label { display:block; font-weight:600; font-size:14px; margin:0 0 6px; }
  .hint { color:var(--muted); font-size:13px; margin:6px 0 0; }
  textarea, input { width:100%; font:inherit; font-size:16px; color:var(--text); background:var(--bg);
                    border:1px solid var(--line); border-radius:10px; padding:10px 12px; }
  textarea { min-height: 96px; resize: vertical; }
  textarea:focus, input:focus { outline:2px solid var(--accent); outline-offset:-1px; }
  .row { margin-bottom:14px; }
  .actions { display:flex; gap:8px; }
  .btn { flex:1; border:0; border-radius:10px; padding:13px; font:600 16px/1 inherit; font-family:inherit;
         background:var(--accent); color:#fff; cursor:pointer; }
  .btn.secondary { flex:0 0 auto; background:var(--line); color:var(--text); padding:13px 16px; }
  .btn:disabled { opacity:.5; }
  .msg { min-height: 20px; font-size:14px; margin-top:10px; }
  .msg.ok { color:var(--ok); } .msg.bad { color:var(--bad); }
  h2 { font-size:15px; margin:0 0 10px; display:flex; align-items:center; gap:8px; }
  .dot { width:8px; height:8px; border-radius:50%; background:var(--muted); }
  .dot.on { background:var(--ok); animation: pulse 1.6s infinite; }
  @keyframes pulse { 50% { opacity:.35; } }
  pre { margin:0; background:var(--pre); border-radius:10px; padding:12px; font:12.5px/1.5 ui-monospace, SFMono-Regular, Menlo, monospace;
        white-space:pre-wrap; word-break:break-word; overflow-x:auto; }
  ul { list-style:none; margin:0; padding:0; }
  li { padding:8px 0; border-top:1px solid var(--line); font-size:14px; }
  li:first-child { border-top:0; }
  .muted { color:var(--muted); }
  [hidden] { display:none !important; }
  .sites { display:flex; flex-wrap:wrap; gap:8px; margin-top:10px; }
  .sites a { flex:1 1 140px; text-align:center; text-decoration:none; color:var(--accent); font-weight:600;
             font-size:14px; border:1px solid var(--line); border-radius:10px; padding:11px 8px; }
  .sites a small { display:block; color:var(--muted); font-weight:400; font-size:12px; margin-top:2px; }
</style>
</head>
<body>
<main>
  <h1>Downloader</h1>
  <div class="tabs" role="tablist">
    <button role="tab" id="tab-song" aria-selected="true" onclick="pick('song')">🎵 Music</button>
    <button role="tab" id="tab-manhwa" aria-selected="false" onclick="pick('manhwa')">📚 Manhwa</button>
  </div>

  <form class="card" id="find" onsubmit="find(event)">
    <label for="q" id="find-label">Find</label>
    <div class="actions">
      <input id="q" type="search" autocomplete="off" enterkeyhint="search">
    </div>
    <div class="sites" id="sites"></div>
    <p class="hint" id="find-hint"></p>
  </form>

  <form class="card" id="form" onsubmit="go(event)">
    <div class="row">
      <label for="links" id="links-label">Links</label>
      <textarea id="links" autocomplete="off" autocapitalize="off" spellcheck="false"></textarea>
      <p class="hint" id="links-hint"></p>
    </div>
    <div class="row">
      <label for="name" id="name-label"></label>
      <input id="name" autocomplete="off">
      <p class="hint" id="name-hint"></p>
    </div>
    <div class="actions">
      <button type="button" class="btn secondary" onclick="paste()">Paste</button>
      <button class="btn" id="go">Download</button>
    </div>
    <div class="msg" id="msg" role="status"></div>
  </form>

  <section class="card">
    <h2><span class="dot" id="dot"></span><span id="prog-title">Progress</span></h2>
    <pre id="progress">…</pre>
    <ul id="queue" class="hint"></ul>
  </section>

  <section class="card" id="series-card" hidden>
    <h2>Series checked every night</h2>
    <ul id="series"></ul>
    <p class="hint">New chapters download at 3:00 and you get a notification.</p>
  </section>
</main>
<script>
const TEXT = {
  song: { links: "YouTube or Spotify links", linksHint: "A song, playlist or album — one or more links.",
          name: "Album (optional)", nameHint: "Leave empty for “Songs”. Fill in to put them in that album." ,
          ph: "https://music.youtube.com/watch?v=…", title: "Music progress",
          find: "Find a song", findPh: "Song or artist",
          findHint: "Open the song, then Share → Copy link, and paste it below.",
          sites: [["YouTube Music", "", "https://music.youtube.com/search?q="],
                  ["Spotify", "", "https://open.spotify.com/search/"]] },
  manhwa: { links: "Series or chapter links", linksHint: "A series link gets every chapter; works for manhwa and manhua (e.g. webtoons.com).",
            name: "Series name (optional)", nameHint: "Leave empty to use the site’s name.",
            ph: "https://www.webtoons.com/en/…/list?title_no=…", title: "Manhwa progress",
            find: "Find a series", findPh: "Series name",
            findHint: "Open the series (its episode list), copy the link — in the Webtoons app: Share → Copy link — and paste it below. These are the sites that work.",
            sites: [["Webtoons", "English", "https://www.webtoons.com/en/search?keyword="],
                    ["Webtoons 中文", "manhua · Chinese", "https://www.webtoons.com/zh-hant/search?keyword="],
                    ["Naver Webtoon", "Korean originals", "https://comic.naver.com/search?keyword="]] },
};
let kind = localStorage.getItem("kind") || "song";
const $ = id => document.getElementById(id);

function pick(k) {
  kind = k; localStorage.setItem("kind", k);
  for (const t of ["song", "manhwa"]) $("tab-" + t).setAttribute("aria-selected", t === k);
  const t = TEXT[k];
  $("links-label").textContent = t.links; $("links-hint").textContent = t.linksHint;
  $("name-label").textContent = t.name; $("name-hint").textContent = t.nameHint;
  $("links").placeholder = t.ph; $("prog-title").textContent = t.title;
  $("series-card").hidden = k !== "manhwa";
  $("find-label").textContent = t.find; $("q").placeholder = t.findPh; $("find-hint").textContent = t.findHint;
  drawSites();
  $("msg").textContent = "";
  refresh(); if (k === "manhwa") loadSeries();
}

function drawSites() {
  const q = encodeURIComponent($("q").value.trim());
  $("sites").innerHTML = TEXT[kind].sites.map(([name, sub, url]) =>
    `<a href="${q ? url + q : new URL(url).origin}" target="_blank" rel="noopener">${name}${sub ? `<small>${sub}</small>` : ""}</a>`).join("");
}
function find(e) { e.preventDefault(); drawSites(); const a = $("sites").querySelector("a"); if (a) window.open(a.href, "_blank"); }

async function paste() {
  try { const t = await navigator.clipboard.readText();
        $("links").value = ($("links").value.trim() + "\n" + t).trim(); }
  catch { $("links").focus(); }
}

async function go(e) {
  e.preventDefault();
  const msg = $("msg"); msg.className = "msg"; msg.textContent = "Adding…"; $("go").disabled = true;
  try {
    const r = await fetch("/api/download", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ kind, links: $("links").value, name: $("name").value }) });
    const d = await r.json();
    if (!r.ok) throw new Error(d.error || "failed");
    msg.className = "msg ok";
    msg.textContent = d.ahead ? `Queued — starts after ${d.ahead} other download${d.ahead > 1 ? "s" : ""}.` : "Started.";
    $("links").value = ""; $("name").value = "";
    setTimeout(refresh, 1500); if (kind === "manhwa") setTimeout(loadSeries, 20000);
  } catch (err) { msg.className = "msg bad"; msg.textContent = err.message; }
  $("go").disabled = false;
}

function esc(s) { return s.replace(/[&<>]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c])); }

async function refresh() {
  try {
    const s = (await (await fetch("/api/status")).json())[kind];
    $("progress").textContent = s.progress || "Nothing downloading.";
    $("dot").className = "dot" + (s.busy ? " on" : "");
    $("queue").innerHTML = s.waiting.map(j =>
      `<li>⏳ waiting: ${j.links} link${j.links > 1 ? "s" : ""}${j.name ? " → " + esc(j.name) : ""} <span class="muted">(added ${j.added})</span></li>`).join("");
  } catch { $("progress").textContent = "Can’t reach the server."; }
}

async function loadSeries() {
  try {
    const list = await (await fetch("/api/series")).json();
    $("series").innerHTML = list.length ? list.map(s => `<li>${esc(s.name)}</li>`).join("")
      : `<li class="muted">None yet.</li>`;
  } catch {}
}

$("q").addEventListener("input", drawSites);
pick(kind);
setInterval(() => { if (!document.hidden) refresh(); }, 3000);
</script>
</body>
</html>
"""

if __name__ == "__main__":
    for k in queues:
        threading.Thread(target=worker, args=(k,), daemon=True).start()
    print(f"Downloader on :{PORT}")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()

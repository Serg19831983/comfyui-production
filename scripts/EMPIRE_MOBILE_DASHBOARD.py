import http.server, socketserver, json, sqlite3, subprocess
from pathlib import Path
PORT = 9090
DB_PATH = Path(r"C:\AI_Project\comfyui-production\output\AUTONOMOUS_SHOWRUNNER\showrunner_memory.db")
QUEUE_FILE = Path(r"C:\AI_Project\comfyui-production\data\night_themes.json")
HTML = """<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>EMPIRE FACTORY 2027</title><style>
body{background:#090b10;color:#e2e8f0;font-family:system-ui,sans-serif;margin:0;padding:16px}
.card{background:#121622;border:1px solid #232a3d;border-radius:12px;padding:14px;margin-bottom:12px}
h2{margin:0 0 10px;color:#38bdf8;font-size:18px}
.row{display:flex;justify-content:space-between;margin:6px 0;font-size:14px}
input,button{width:100%;box-sizing:border-box;padding:10px;border-radius:8px;border:1px solid #334155;margin-top:8px;font-size:14px}
input{background:#0f172a;color:#fff}button{background:#0284c7;color:#fff;font-weight:700;border:none}
.ep{border-top:1px solid #1e293b;padding-top:8px;margin-top:8px;font-size:13px}
</style></head><body>
<div class="card"><h2>EMPIRE 24/7 FACTORY [RTX 3060]</h2><div id="gpu">Loading...</div></div>
<div class="card"><h2>ADD THEME TO NIGHT QUEUE</h2>
<input id="th" placeholder="Enter IMAX concept..."><button onclick="add()">QUEUE EPISODE</button></div>
<div class="card"><h2>COMPLETED EPISODES</h2><div id="eps"></div></div>
<script>
async function load(){
  let r=await fetch('/api/state');let d=await r.json();
  document.getElementById('gpu').innerHTML=`<div class="row"><span>GPU Load / Temp:</span><b>${d.gpu}% / ${d.temp}°C</b></div>
  <div class="row"><span>VRAM Used:</span><b>${d.vram} MB / 12288 MB</b></div>
  <div class="row"><span>Themes in Queue:</span><b>${d.queue_len}</b></div>`;
  document.getElementById('eps').innerHTML=d.episodes.map(e=>`<div class="ep"><b>#${e[0]}</b> [${e[3]}]<br>${e[1]}</div>`).join('');
}
async function add(){
  let v=document.getElementById('th').value;if(!v)return;
  await fetch('/api/add',{method:'POST',body:JSON.stringify({theme:v})});
  document.getElementById('th').value='';load();
}
load();setInterval(load,4000);
</script></body></html>"""
class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        if self.path == "/api/state":
            try:
                out = subprocess.check_output(["nvidia-smi", "--query-gpu=utilization.gpu,temperature.gpu,memory.used", "--format=csv,noheader,nounits"], text=True).strip().split(",")
                gpu, temp, vram = [x.strip() for x in out]
            except Exception:
                gpu, temp, vram = "0", "0", "0"
            q_len = len(json.loads(QUEUE_FILE.read_text("utf-8"))) if QUEUE_FILE.exists() else 0
            eps = []
            if DB_PATH.exists():
                conn = sqlite3.connect(DB_PATH)
                eps = conn.execute("SELECT id, concept, video_path, status FROM episodes ORDER BY id DESC LIMIT 10").fetchall()
                conn.close()
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers()
            self.wfile.write(json.dumps({"gpu": gpu, "temp": temp, "vram": vram, "queue_len": q_len, "episodes": eps}).encode("utf-8"))
        else:
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.end_headers()
            self.wfile.write(HTML.encode("utf-8"))
    def do_POST(self):
        if self.path == "/api/add":
            length = int(self.headers.get("Content-Length", 0))
            data = json.loads(self.rfile.read(length).decode("utf-8"))
            themes = json.loads(QUEUE_FILE.read_text("utf-8")) if QUEUE_FILE.exists() else []
            themes.append(data["theme"])
            QUEUE_FILE.write_text(json.dumps(themes, ensure_ascii=False, indent=2), encoding="utf-8")
            self.send_response(200); self.end_headers(); self.wfile.write(b'{"ok":true}')
with socketserver.ThreadingTCPServer(("127.0.0.1", PORT), Handler) as httpd:
    httpd.serve_forever()
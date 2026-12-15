import asyncio, json, os, shutil, sqlite3, subprocess, time, urllib.parse, urllib.request, uuid
from pathlib import Path
import psutil, torch, uvicorn, websockets
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
COMFY_DIR  = Path(r"C:\AI_Project\ComfyUI")
IN_DIR     = COMFY_DIR / "input"
OUT_DIR    = COMFY_DIR / "output"
MODELS_DIR = Path(r"C:\AI_Models")
DB_PATH    = Path(r"C:\AI_Project\comfyui-production\data\studio_jobs.db")
FFMPEG_BIN = Path(r"C:\AI_Project\bin\ffmpeg.exe")
H = "http" + "://127.0.0.1"
COMFY_HTTP, COMFY_WS, OLLAMA_BASE = f"{H}:8188", "ws" + "://127.0.0.1:8188/ws", f"{H}:11434/api"
def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    IN_DIR.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("CREATE TABLE IF NOT EXISTS jobs (job_id TEXT PRIMARY KEY, mode TEXT, status TEXT, progress INTEGER, step_info TEXT, idea TEXT, enhanced_prompt TEXT, input_image TEXT, output_file TEXT, created_at INTEGER)")
        cols = [r[1] for r in conn.execute("PRAGMA table_info(jobs)").fetchall()]
        for c, t in [("progress","INTEGER DEFAULT 0"),("step_info","TEXT DEFAULT ''"),("enhanced_prompt","TEXT DEFAULT ''"),("input_image","TEXT DEFAULT ''")]:
            if c not in cols: conn.execute(f"ALTER TABLE jobs ADD COLUMN {c} {t}")
def update_job(job_id: str, **kwargs):
    if not kwargs: return
    sets = ", ".join(f"{k}=?" for k in kwargs)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(f"UPDATE jobs SET {sets} WHERE job_id=?", list(kwargs.values()) + [job_id])
def purge_vram():
    for m in ["work:latest", "qwen2.5:14b"]:
        try: urllib.request.urlopen(urllib.request.Request(f"{OLLAMA_BASE}/generate", data=json.dumps({"model": m, "keep_alive": 0}).encode(), headers={"Content-Type": "application/json"}, method="POST"), timeout=3)
        except Exception: pass
    try: urllib.request.urlopen(urllib.request.Request(f"{COMFY_HTTP}/free", data=json.dumps({"unload_models": True, "free_memory": True}).encode(), headers={"Content-Type": "application/json"}, method="POST"), timeout=5)
    except Exception: pass
    if torch.cuda.is_available(): torch.cuda.empty_cache()
def enhance_prompt(idea: str, mode: str) -> str:
    sys_p = f"Translate and expand this {mode} idea into one vivid English prompt for AI generation (camera motion, lighting, lens, 8k photorealism). Output ONLY the prompt."
    for model in ["work:latest", "qwen2.5:14b"]:
        try:
            req = urllib.request.Request(f"{OLLAMA_BASE}/generate", data=json.dumps({"model": model, "prompt": f"{sys_p}\nIdea: {idea}", "stream": False, "keep_alive": 0}).encode(), headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=20) as r:
                res = json.loads(r.read().decode()).get("response", "").strip()
                if res: return res
        except Exception: continue
    return idea
def build_video_graph(prompt: str, prefix: str, image_name: str, frames: int = 81, fps: int = 24) -> dict:
    is_i2v = bool(image_name) and (MODELS_DIR / "unet" / "wan2.1-i2v-14b-480p-Q4_K_M.gguf").exists()
    g = {
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": "umt5_xxl_fp8_e4m3fn_scaled.safetensors", "type": "wan", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "wan_2.1_vae.safetensors"}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": "blurry, low quality, distorted, watermark, text, static, deformed", "clip": ["2", 0]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["7", 0], "vae": ["3", 0]}},
        "9": {"class_type": "VHS_VideoCombine", "inputs": {"images": ["8", 0], "frame_rate": fps, "loop_count": 0, "filename_prefix": prefix, "format": "video/h264-mp4", "pix_fmt": "yuv420p", "crf": 16, "save_metadata": True, "trim_to_audio": False, "pingpong": False, "save_output": True}}
    }
    if is_i2v:
        g["1"] = {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": "wan2.1-i2v-14b-480p-Q4_K_M.gguf"}}
        g["10"] = {"class_type": "wanBlockSwap", "inputs": {"model": ["1", 0], "offload_txt_emb": False, "offload_img_emb": False, "blocks_to_swap": 20}}
        g["11"] = {"class_type": "WanVideoTeaCacheKJ", "inputs": {"model": ["10", 0], "rel_l1_thresh": 0.25, "start_percent": 0.1, "end_percent": 1.0, "cache_device": "main_device", "coefficients": "i2v_480p"}}
        g["20"] = {"class_type": "CLIPVisionLoader", "inputs": {"clip_name": "clip_vision_h.safetensors"}}
        g["21"] = {"class_type": "LoadImage", "inputs": {"image": image_name}}
        g["22"] = {"class_type": "CLIPVisionEncode", "inputs": {"clip_vision": ["20", 0], "image": ["21", 0], "crop": "center"}}
        g["23"] = {"class_type": "WanImageToVideo", "inputs": {"positive": ["4", 0], "negative": ["5", 0], "vae": ["3", 0], "width": 832, "height": 480, "length": frames, "batch_size": 1, "clip_vision_output": ["22", 0], "start_image": ["21", 0]}}
        g["7"] = {"class_type": "KSampler", "inputs": {"model": ["11", 0], "positive": ["23", 0], "negative": ["23", 1], "latent_image": ["23", 2], "seed": int.from_bytes(os.urandom(4), "big"), "steps": 20, "cfg": 6.0, "sampler_name": "uni_pc", "scheduler": "simple", "denoise": 1.0}}
    else:
        g["1"] = {"class_type": "UNETLoader", "inputs": {"unet_name": "wan2.1_t2v_1.3B_fp16.safetensors", "weight_dtype": "default"}}
        g["11"] = {"class_type": "WanVideoTeaCacheKJ", "inputs": {"model": ["1", 0], "rel_l1_thresh": 0.25, "start_percent": 0.1, "end_percent": 1.0, "cache_device": "main_device", "coefficients": "1.3B"}}
        g["6"] = {"class_type": "EmptyHunyuanLatentVideo", "inputs": {"width": 832, "height": 480, "length": frames, "batch_size": 1}}
        g["7"] = {"class_type": "KSampler", "inputs": {"model": ["11", 0], "positive": ["4", 0], "negative": ["5", 0], "latent_image": ["6", 0], "seed": int.from_bytes(os.urandom(4), "big"), "steps": 20, "cfg": 6.0, "sampler_name": "uni_pc", "scheduler": "simple", "denoise": 1.0}}
    return g
def build_image_graph(prompt: str, prefix: str) -> dict:
    return {
        "1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": "flux1-dev-Q4_K_S.gguf"}},
        "2": {"class_type": "DualCLIPLoader", "inputs": {"clip_name1": "t5xxl_fp8_e4m3fn.safetensors", "clip_name2": "clip_l.safetensors", "type": "flux", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "ae.safetensors"}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}},
        "5": {"class_type": "EmptySD3LatentImage", "inputs": {"width": 1024, "height": 1024, "batch_size": 1}},
        "6": {"class_type": "KSampler", "inputs": {"model": ["1", 0], "positive": ["4", 0], "negative": ["4", 0], "latent_image": ["5", 0], "seed": int.from_bytes(os.urandom(4), "big"), "steps": 20, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}},
        "7": {"class_type": "VAEDecode", "inputs": {"samples": ["6", 0], "vae": ["3", 0]}},
        "8": {"class_type": "SaveImage", "inputs": {"images": ["7", 0], "filename_prefix": prefix}}
    }

def nvenc_upscale(raw_mp4: Path) -> Path:
    if not FFMPEG_BIN.exists(): return raw_mp4
    hd_mp4 = raw_mp4.with_name(f"{raw_mp4.stem}_1080p_NVENC.mp4")
    cmd = [str(FFMPEG_BIN), "-y", "-i", str(raw_mp4), "-vf", "scale=1920:1080:flags=lanczos", "-c:v", "h264_nvenc", "-preset", "p5", "-cq", "18", "-pix_fmt", "yuv420p", str(hd_mp4)]
    if subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0 and hd_mp4.exists(): return hd_mp4
    return raw_mp4
TASK_QUEUE = asyncio.Queue()
async def cluster_worker():
    while True:
        job_id, idea, mode, image_name = await TASK_QUEUE.get()
        try:
            purge_vram()
            update_job(job_id, status="Промпт...", progress=8, step_info="Ollama готовит промпт")
            prompt = enhance_prompt(idea, mode)
            update_job(job_id, status="Рендер...", progress=15, step_info="RTX 3060 выполняет граф", enhanced_prompt=prompt)
            cid = str(uuid.uuid4())
            graph = build_image_graph(prompt, f"Img_{job_id}") if mode == "image" else build_video_graph(prompt, f"Vid_{job_id}", image_name)
            async with websockets.connect(f"{COMFY_WS}?clientId={urllib.parse.quote(cid)}") as ws:
                req = urllib.request.Request(f"{COMFY_HTTP}/prompt", data=json.dumps({"prompt": graph, "client_id": cid}).encode(), headers={"Content-Type": "application/json"}, method="POST")
                try:
                    with urllib.request.urlopen(req, timeout=15) as r: pid = json.loads(r.read().decode())["prompt_id"]
                except urllib.error.HTTPError as he:
                    raise RuntimeError(f"ComfyUI 400: {he.read().decode('utf-8', 'ignore')[:250]}")
                while True:
                    raw = await ws.recv()
                    if isinstance(raw, bytes): continue
                    msg = json.loads(raw)
                    mtype, data = msg.get("type"), msg.get("data", {})
                    if data.get("prompt_id") and data.get("prompt_id") != pid: continue
                    if mtype == "progress":
                        val, mx = data.get("value", 0), max(data.get("max", 1), 1)
                        update_job(job_id, progress=15 + int((val / mx) * 75), step_info=f"Шаг {val}/{mx}")
                    elif mtype == "executing" and data.get("node") is None: break
            ext = "*.png" if mode == "image" else "*.mp4"
            pref = f"Img_{job_id}" if mode == "image" else f"Vid_{job_id}"
            files = sorted(OUT_DIR.rglob(f"{pref}{ext}"), key=lambda p: p.stat().st_mtime, reverse=True)
            final_path = nvenc_upscale(files[0]) if (files and mode != "image") else (files[0] if files else Path(""))
            status_text = "Готово" if (final_path and final_path.exists()) else "Ошибка файла"
            update_job(job_id, status=status_text, progress=100 if status_text == "Готово" else 0, step_info="Завершено", output_file=str(final_path))
        except Exception as e:
            update_job(job_id, status=f"Ошибка: {e}", progress=0, step_info="Сбой")
        finally:
            purge_vram()
            TASK_QUEUE.task_done()
async def cluster_watchdog():
    py_exe = r"C:\AI_Project\ComfyUI\venv_prod\Scripts\python.exe"
    while True:
        await asyncio.sleep(15)
        try: urllib.request.urlopen(f"{COMFY_HTTP}/system_stats", timeout=3)
        except Exception: subprocess.Popen([py_exe, "main.py", "--listen", "127.0.0.1", "--port", "8188", "--reserve-vram", "1.5", "--fast"], cwd=str(COMFY_DIR))
HTML_UI = """<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8"><title>AI Cluster 2026</title><style>
body{background:#0b0d12;color:#f1f5f9;font-family:system-ui,sans-serif;max-width:980px;margin:20px auto;padding:0 16px}
.bar{display:flex;justify-content:space-between;align-items:center;background:#141821;padding:12px 18px;border-radius:12px;border:1px solid #232936;margin-bottom:16px;font-size:13px}
.panel{background:#141821;padding:20px;border-radius:14px;border:1px solid #232936}
textarea{width:100%;height:95px;background:#0b0d12;color:#fff;border:1px solid #334155;border-radius:10px;padding:12px;font-size:15px;box-sizing:border-box}
.file-box{margin:12px 0;padding:10px 14px;background:#0b0d12;border:1px dashed #475569;border-radius:10px;display:flex;justify-content:space-between;align-items:center}
.btns{display:flex;gap:12px;margin-top:12px}
button{padding:14px 18px;font-size:15px;font-weight:700;border:none;border-radius:10px;cursor:pointer;color:#fff}
.b-vid{flex:1;background:#16a34a}.b-img{flex:1;background:#2563eb}.b-vram{background:#dc2626;padding:8px 14px;font-size:12px}
.gallery{display:grid;grid-template-columns:repeat(auto-fill,minmax(420px,1fr));gap:16px;margin-top:18px}
.item{background:#141821;border:1px solid #232936;border-radius:12px;padding:16px;display:flex;flex-direction:column;gap:10px}
.prog-wrap{background:#0b0d12;border-radius:8px;height:10px;overflow:hidden;border:1px solid #232936}
.prog-bar{background:linear-gradient(90deg,#2563eb,#38bdf8,#4ade80);height:100%;transition:width .4s}
video,img.preview{width:100%;border-radius:10px;background:#000;max-height:360px;object-fit:contain}
.actions{display:flex;flex-wrap:wrap;gap:8px;margin-top:auto}
.act-btn{padding:8px 12px;font-size:12px;font-weight:600;border-radius:8px;background:#1e293b;color:#e2e8f0;text-decoration:none;border:1px solid #334155;cursor:pointer}
</style></head><body>
<div class="bar"><span id="tel">Загрузка телеметрии...</span><button class="b-vram" onclick="act('/purge')">Сбросить VRAM</button></div>
<div class="panel">
<textarea id="prompt" placeholder="Опишите сцену на русском..."></textarea>
<div class="file-box"><input type="file" id="imgFile" accept="image/*"><button class="act-btn" onclick="document.getElementById('imgFile').value=''">Очистить</button></div>
<div class="btns"><button class="b-vid" onclick="send('video')">Сделать видео</button><button class="b-img" onclick="send('image')">Сделать картинку</button></div>
</div>
<div id="gallery" class="gallery"></div>
<script>
async function send(mode){
  const p=document.getElementById('prompt').value.trim(), f=document.getElementById('imgFile').files[0];
  if(!p && !f) return alert('Введите промпт или выберите картинку');
  const fd=new FormData(); fd.append('prompt', p || 'Оживи изображение'); fd.append('mode', (mode==='video'&&f)?'i2v':mode);
  if(f) fd.append('file', f);
  document.getElementById('prompt').value=''; document.getElementById('imgFile').value='';
  await fetch('/run', {method:'POST', body:fd}); load();
}
async function act(u){ await fetch(u, {method:'POST'}); load(); }
async function load(){
  const [rj, rt] = await Promise.all([fetch('/jobs'), fetch('/telemetry')]);
  const d = await rj.json(), t = await rt.json();
  document.getElementById('tel').innerText = `CPU: ${t.cpu}% | ОЗУ: ${t.ram}% | ComfyUI: ${t.comfy} | Ollama: ${t.ollama} | Очередь: ${t.queue}`;
  document.getElementById('gallery').innerHTML=d.map(x=>`<div class="item">
    <div><b>[${x.mode}] ${x.status} (${x.progress}%)</b> #${x.job_id}</div>
    ${x.status!=='Готово'&&!x.status.startsWith('Ошибка')?`<div class="prog-wrap"><div class="prog-bar" style="width:${x.progress}%"></div></div><small>${x.step_info}</small>`:''}
    <div>${x.idea}</div>
    ${x.media_url?(x.is_video?`<video src="${x.media_url}" controls loop></video>`:`<img class="preview" src="${x.media_url}">`):''}
    <div class="actions">
      ${x.media_url?`<a class="act-btn" href="${x.media_url}" download>Скачать</a>`:''}
      ${x.media_url&&!x.is_video?`<button class="act-btn" onclick="act('/animate/${x.job_id}')">Оживить в видео</button>`:''}
      <button class="act-btn" onclick="act('/retry/${x.job_id}')">Повторить</button>
      <button class="act-btn" style="background:#450a0a" onclick="act('/delete/${x.job_id}')">Удалить</button>
    </div></div>`).join('');
}
setInterval(load, 2000); load();
</script></body></html>"""
app = FastAPI()
@app.on_event("startup")
async def on_start():
    init_db()
    asyncio.create_task(cluster_worker())
    asyncio.create_task(cluster_watchdog())
@app.get("/", response_class=HTMLResponse)
def home(): return HTML_UI
@app.get("/telemetry")
def telemetry():
    c_ok, o_ok = "OFF", "OFF"
    try: urllib.request.urlopen(f"{COMFY_HTTP}/system_stats", timeout=1); c_ok = "ON"
    except Exception: pass
    try: urllib.request.urlopen(f"{H}:11434/", timeout=1); o_ok = "ON"
    except Exception: pass
    return {"cpu": psutil.cpu_percent(), "ram": psutil.virtual_memory().percent, "comfy": c_ok, "ollama": o_ok, "queue": TASK_QUEUE.qsize()}
@app.post("/purge")
def manual_purge():
    purge_vram()
    return {"ok": True}
@app.post("/run")
async def run_job(prompt: str = Form(...), mode: str = Form("video"), file: UploadFile = File(None)):
    job_id = uuid.uuid4().hex[:8].upper()
    saved_name = ""
    if file and file.filename:
        saved_name = f"{job_id}_{file.filename}"
        with open(IN_DIR / saved_name, "wb") as buf: shutil.copyfileobj(file.file, buf)
    label = "Видео из фото" if mode == "i2v" else ("Видео" if mode == "video" else "Картинка")
    with sqlite3.connect(DB_PATH) as conn: conn.execute("INSERT INTO jobs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (job_id, label, "В очереди...", 2, "Ожидание очереди", prompt, "", saved_name, "", int(time.time())))
    await TASK_QUEUE.put((job_id, prompt, mode, saved_name))
    return {"ok": True}
@app.post("/animate/{job_id}")
async def animate_existing(job_id: str):
    with sqlite3.connect(DB_PATH) as conn: row = conn.execute("SELECT idea, output_file FROM jobs WHERE job_id=?", (job_id,)).fetchone()
    if not row or not row[1] or not Path(row[1]).exists(): raise HTTPException(status_code=404)
    src = Path(row[1]); new_id = uuid.uuid4().hex[:8].upper(); saved_name = f"{new_id}_{src.name}"
    shutil.copy2(src, IN_DIR / saved_name)
    with sqlite3.connect(DB_PATH) as conn: conn.execute("INSERT INTO jobs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (new_id, "Видео из фото", "В очереди...", 2, "I2V в очереди", row[0], "", saved_name, "", int(time.time())))
    await TASK_QUEUE.put((new_id, row[0], "i2v", saved_name))
    return {"ok": True}
@app.post("/retry/{job_id}")
async def retry_existing(job_id: str):
    with sqlite3.connect(DB_PATH) as conn: row = conn.execute("SELECT mode, idea, input_image FROM jobs WHERE job_id=?", (job_id,)).fetchone()
    if not row: raise HTTPException(status_code=404)
    m_raw = "i2v" if row[0] == "Видео из фото" else ("image" if row[0] == "Картинка" else "video")
    new_id = uuid.uuid4().hex[:8].upper()
    with sqlite3.connect(DB_PATH) as conn: conn.execute("INSERT INTO jobs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (new_id, row[0], "В очереди...", 2, "Повтор в очереди", row[1], "", row[2] or "", "", int(time.time())))
    await TASK_QUEUE.put((new_id, row[1], m_raw, row[2] or ""))
    return {"ok": True}
@app.post("/delete/{job_id}")
def delete_existing(job_id: str):
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute("SELECT output_file FROM jobs WHERE job_id=?", (job_id,)).fetchone()
        conn.execute("DELETE FROM jobs WHERE job_id=?", (job_id,))
    if row and row[0] and Path(row[0]).exists():
        try: Path(row[0]).unlink()
        except Exception: pass
    return {"ok": True}
@app.get("/media/{job_id}")
def get_media(job_id: str):
    with sqlite3.connect(DB_PATH) as conn: row = conn.execute("SELECT output_file FROM jobs WHERE job_id=?", (job_id,)).fetchone()
    if row and row[0] and Path(row[0]).exists(): return FileResponse(row[0])
    return HTMLResponse("Not found", status_code=404)
@app.get("/jobs")
def get_jobs():
    with sqlite3.connect(DB_PATH) as conn: rows = conn.execute("SELECT job_id, mode, status, progress, step_info, idea, output_file FROM jobs ORDER BY created_at DESC LIMIT 20").fetchall()
    return [{"job_id": r[0], "mode": r[1], "status": r[2], "progress": r[3] or 0, "step_info": r[4] or "", "idea": r[5], "media_url": f"/media/{r[0]}" if (r[6] and Path(r[6]).exists()) else "", "is_video": str(r[6]).lower().endswith(".mp4")} for r in rows]
if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=9000)
TASK_QUEUE = asyncio.Queue()
async def cluster_worker():
    while True:
        job_id, idea, mode, image_name = await TASK_QUEUE.get()
        try:
            purge_vram()
            update_job(job_id, status="Промпт...", progress=8, step_info="Ollama готовит промпт")
            prompt = enhance_prompt(idea, mode)
            update_job(job_id, status="Рендер...", progress=15, step_info="RTX 3060 выполняет граф", enhanced_prompt=prompt)
            cid = str(uuid.uuid4())
            graph = build_image_graph(prompt, f"Img_{job_id}") if mode == "image" else build_video_graph(prompt, f"Vid_{job_id}", image_name)
            async with websockets.connect(f"{COMFY_WS}?clientId={urllib.parse.quote(cid)}") as ws:
                req = urllib.request.Request(f"{COMFY_HTTP}/prompt", data=json.dumps({"prompt": graph, "client_id": cid}).encode(), headers={"Content-Type": "application/json"}, method="POST")
                with urllib.request.urlopen(req, timeout=15) as r: pid = json.loads(r.read().decode())["prompt_id"]
                while True:
                    raw = await ws.recv()
                    if isinstance(raw, bytes): continue
                    msg = json.loads(raw)
                    mtype, data = msg.get("type"), msg.get("data", {})
                    if data.get("prompt_id") and data.get("prompt_id") != pid: continue
                    if mtype == "progress":
                        val, mx = data.get("value", 0), max(data.get("max", 1), 1)
                        update_job(job_id, progress=15 + int((val / mx) * 75), step_info=f"Шаг {val}/{mx}")
                    elif mtype == "executing" and data.get("node") is None: break
            ext = "*.png" if mode == "image" else "*.mp4"
            pref = f"Img_{job_id}" if mode == "image" else f"Vid_{job_id}"
            files = sorted(OUT_DIR.rglob(f"{pref}{ext}"), key=lambda p: p.stat().st_mtime, reverse=True)
            final_path = nvenc_upscale(files[0]) if (files and mode != "image") else (files[0] if files else Path(""))
            status_text = "Готово" if (final_path and final_path.exists()) else "Ошибка файла"
            update_job(job_id, status=status_text, progress=100 if status_text == "Готово" else 0, step_info="Завершено", output_file=str(final_path))
        except Exception as e:
            update_job(job_id, status=f"Ошибка: {e}", progress=0, step_info="Сбой")
        finally:
            purge_vram()
            TASK_QUEUE.task_done()
async def cluster_watchdog():
    py_exe = r"C:\AI_Project\ComfyUI\venv_prod\Scripts\python.exe"
    while True:
        await asyncio.sleep(15)
        try: urllib.request.urlopen(f"{COMFY_HTTP}/system_stats", timeout=3)
        except Exception: subprocess.Popen([py_exe, "main.py", "--listen", "127.0.0.1", "--port", "8188", "--reserve-vram", "1.5", "--fast"], cwd=str(COMFY_DIR))
HTML_UI = """<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8"><title>AI Cluster 2026</title><style>
body{background:#0b0d12;color:#f1f5f9;font-family:system-ui,sans-serif;max-width:980px;margin:20px auto;padding:0 16px}
.bar{display:flex;justify-content:space-between;align-items:center;background:#141821;padding:12px 18px;border-radius:12px;border:1px solid #232936;margin-bottom:16px;font-size:13px}
.panel{background:#141821;padding:20px;border-radius:14px;border:1px solid #232936}
textarea{width:100%;height:95px;background:#0b0d12;color:#fff;border:1px solid #334155;border-radius:10px;padding:12px;font-size:15px;box-sizing:border-box}
.file-box{margin:12px 0;padding:10px 14px;background:#0b0d12;border:1px dashed #475569;border-radius:10px;display:flex;justify-content:space-between;align-items:center}
.btns{display:flex;gap:12px;margin-top:12px}
button{padding:14px 18px;font-size:15px;font-weight:700;border:none;border-radius:10px;cursor:pointer;color:#fff}
.b-vid{flex:1;background:#16a34a}.b-img{flex:1;background:#2563eb}.b-vram{background:#dc2626;padding:8px 14px;font-size:12px}
.gallery{display:grid;grid-template-columns:repeat(auto-fill,minmax(420px,1fr));gap:16px;margin-top:18px}
.item{background:#141821;border:1px solid #232936;border-radius:12px;padding:16px;display:flex;flex-direction:column;gap:10px}
.prog-wrap{background:#0b0d12;border-radius:8px;height:10px;overflow:hidden;border:1px solid #232936}
.prog-bar{background:linear-gradient(90deg,#2563eb,#38bdf8,#4ade80);height:100%;transition:width .4s}
video,img.preview{width:100%;border-radius:10px;background:#000;max-height:360px;object-fit:contain}
.actions{display:flex;flex-wrap:wrap;gap:8px;margin-top:auto}
.act-btn{padding:8px 12px;font-size:12px;font-weight:600;border-radius:8px;background:#1e293b;color:#e2e8f0;text-decoration:none;border:1px solid #334155;cursor:pointer}
</style></head><body>
<div class="bar"><span id="tel">Загрузка телеметрии...</span><button class="b-vram" onclick="act('/purge')">Сбросить VRAM</button></div>
<div class="panel">
<textarea id="prompt" placeholder="Опишите сцену на русском..."></textarea>
<div class="file-box"><input type="file" id="imgFile" accept="image/*"><button class="act-btn" onclick="document.getElementById('imgFile').value=''">Очистить</button></div>
<div class="btns"><button class="b-vid" onclick="send('video')">Сделать видео</button><button class="b-img" onclick="send('image')">Сделать картинку</button></div>
</div>
<div id="gallery" class="gallery"></div>
<script>
async function send(mode){
  const p=document.getElementById('prompt').value.trim(), f=document.getElementById('imgFile').files[0];
  if(!p && !f) return alert('Введите промпт или выберите картинку');
  const fd=new FormData(); fd.append('prompt', p || 'Оживи изображение'); fd.append('mode', (mode==='video'&&f)?'i2v':mode);
  if(f) fd.append('file', f);
  document.getElementById('prompt').value=''; document.getElementById('imgFile').value='';
  await fetch('/run', {method:'POST', body:fd}); load();
}
async function act(u){ await fetch(u, {method:'POST'}); load(); }
async function load(){
  const [rj, rt] = await Promise.all([fetch('/jobs'), fetch('/telemetry')]);
  const d = await rj.json(), t = await rt.json();
  document.getElementById('tel').innerText = `CPU: ${t.cpu}% | ОЗУ: ${t.ram}% | ComfyUI: ${t.comfy} | Ollama: ${t.ollama} | Очередь: ${t.queue}`;
  document.getElementById('gallery').innerHTML=d.map(x=>`<div class="item">
    <div><b>[${x.mode}] ${x.status} (${x.progress}%)</b> #${x.job_id}</div>
    ${x.status!=='Готово'&&!x.status.startsWith('Ошибка')?`<div class="prog-wrap"><div class="prog-bar" style="width:${x.progress}%"></div></div><small>${x.step_info}</small>`:''}
    <div>${x.idea}</div>
    ${x.media_url?(x.is_video?`<video src="${x.media_url}" controls loop></video>`:`<img class="preview" src="${x.media_url}">`):''}
    <div class="actions">
      ${x.media_url?`<a class="act-btn" href="${x.media_url}" download>Скачать</a>`:''}
      ${x.media_url&&!x.is_video?`<button class="act-btn" onclick="act('/animate/${x.job_id}')">Оживить в видео</button>`:''}
      <button class="act-btn" onclick="act('/retry/${x.job_id}')">Повторить</button>
      <button class="act-btn" style="background:#450a0a" onclick="act('/delete/${x.job_id}')">Удалить</button>
    </div></div>`).join('');
}
setInterval(load, 2000); load();
</script></body></html>"""
from contextlib import asynccontextmanager
@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    with sqlite3.connect(DB_PATH) as conn:
        cols = [r[1] for r in conn.execute("PRAGMA table_info(jobs)").fetchall()]
        for c, t in [("progress","INTEGER DEFAULT 0"),("step_info","TEXT DEFAULT ''"),("enhanced_prompt","TEXT DEFAULT ''"),("input_image","TEXT DEFAULT ''")]:
            if c not in cols: conn.execute(f"ALTER TABLE jobs ADD COLUMN {c} {t}")
    w1 = asyncio.create_task(cluster_worker())
    w2 = asyncio.create_task(cluster_watchdog())
    yield
    w1.cancel()
    w2.cancel()
app = FastAPI(lifespan=lifespan)
@app.get("/", response_class=HTMLResponse)
def home(): return HTML_UI
@app.get("/telemetry")
def telemetry():
    c_ok, o_ok = "OFF", "OFF"
    try: urllib.request.urlopen(f"{COMFY_HTTP}/system_stats", timeout=1); c_ok = "ON"
    except Exception: pass
    try: urllib.request.urlopen(f"{H}:11434/", timeout=1); o_ok = "ON"
    except Exception: pass
    return {"cpu": psutil.cpu_percent(), "ram": psutil.virtual_memory().percent, "comfy": c_ok, "ollama": o_ok, "queue": TASK_QUEUE.qsize()}
@app.post("/purge")
def manual_purge():
    purge_vram()
    return {"ok": True}
@app.post("/run")
async def run_job(prompt: str = Form(...), mode: str = Form("video"), file: UploadFile = File(None)):
    job_id = uuid.uuid4().hex[:8].upper()
    saved_name = ""
    if file and file.filename:
        saved_name = f"{job_id}_{file.filename}"
        with open(IN_DIR / saved_name, "wb") as buf: shutil.copyfileobj(file.file, buf)
    label = "Видео из фото" if mode == "i2v" else ("Видео" if mode == "video" else "Картинка")
    with sqlite3.connect(DB_PATH) as conn: conn.execute("INSERT INTO jobs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (job_id, label, "В очереди...", 2, "Ожидание очереди", prompt, "", saved_name, "", int(time.time())))
    await TASK_QUEUE.put((job_id, prompt, mode, saved_name))
    return {"ok": True}
@app.post("/animate/{job_id}")
async def animate_existing(job_id: str):
    with sqlite3.connect(DB_PATH) as conn: row = conn.execute("SELECT idea, output_file FROM jobs WHERE job_id=?", (job_id,)).fetchone()
    if not row or not row[1] or not Path(row[1]).exists(): raise HTTPException(status_code=404)
    src = Path(row[1]); new_id = uuid.uuid4().hex[:8].upper(); saved_name = f"{new_id}_{src.name}"
    shutil.copy2(src, IN_DIR / saved_name)
    with sqlite3.connect(DB_PATH) as conn: conn.execute("INSERT INTO jobs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (new_id, "Видео из фото", "В очереди...", 2, "I2V в очереди", row[0], "", saved_name, "", int(time.time())))
    await TASK_QUEUE.put((new_id, row[0], "i2v", saved_name))
    return {"ok": True}
@app.post("/retry/{job_id}")
async def retry_existing(job_id: str):
    with sqlite3.connect(DB_PATH) as conn: row = conn.execute("SELECT mode, idea, input_image FROM jobs WHERE job_id=?", (job_id,)).fetchone()
    if not row: raise HTTPException(status_code=404)
    m_raw = "i2v" if row[0] == "Видео из фото" else ("image" if row[0] == "Картинка" else "video")
    new_id = uuid.uuid4().hex[:8].upper()
    with sqlite3.connect(DB_PATH) as conn: conn.execute("INSERT INTO jobs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (new_id, row[0], "В очереди...", 2, "Повтор в очереди", row[1], "", row[2] or "", "", int(time.time())))
    await TASK_QUEUE.put((new_id, row[1], m_raw, row[2] or ""))
    return {"ok": True}
@app.post("/delete/{job_id}")
def delete_existing(job_id: str):
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute("SELECT output_file FROM jobs WHERE job_id=?", (job_id,)).fetchone()
        conn.execute("DELETE FROM jobs WHERE job_id=?", (job_id,))
    if row and row[0] and Path(row[0]).exists():
        try: Path(row[0]).unlink()
        except Exception: pass
    return {"ok": True}
@app.get("/media/{job_id}")
def get_media(job_id: str):
    with sqlite3.connect(DB_PATH) as conn: row = conn.execute("SELECT output_file FROM jobs WHERE job_id=?", (job_id,)).fetchone()
    if row and row[0] and Path(row[0]).exists(): return FileResponse(row[0])
    return HTMLResponse("Not found", status_code=404)
@app.get("/jobs")
def get_jobs():
    with sqlite3.connect(DB_PATH) as conn: rows = conn.execute("SELECT job_id, mode, status, progress, step_info, idea, output_file FROM jobs ORDER BY created_at DESC LIMIT 20").fetchall()
    return [{"job_id": r[0], "mode": r[1], "status": r[2], "progress": r[3] or 0, "step_info": r[4] or "", "idea": r[5], "media_url": f"/media/{r[0]}" if (r[6] and Path(r[6]).exists()) else "", "is_video": str(r[6]).lower().endswith(".mp4")} for r in rows]
if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=9000)

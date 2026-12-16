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
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
        torch.cuda.ipc_collect()
def enhance_prompt(idea: str, mode: str) -> str:
    sys_p = f"You are an elite Hollywood cinematographer. Translate and expand this {mode} idea into ONE vivid English prompt (35mm anamorphic lens, dynamic camera movement, volumetric dramatic lighting, realistic physics, shallow depth of field, 8k photorealism). Output ONLY the English prompt without quotes."
    for model in ["work:latest", "qwen2.5:14b"]:
        try:
            req = urllib.request.Request(f"{OLLAMA_BASE}/generate", data=json.dumps({"model": model, "prompt": f"{sys_p}\nIdea: {idea}", "stream": False, "keep_alive": 0}).encode(), headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=20) as r:
                res = json.loads(r.read().decode()).get("response", "").strip()
                if res: return res
        except Exception: continue
    return idea
def get_dims(aspect: str, is_img: bool = False):
    if is_img:
        return {"16:9": (1280, 720), "9:16": (720, 1280)}.get(aspect, (1024, 1024))
    return {"9:16": (480, 832), "1:1": (640, 640)}.get(aspect, (832, 480))
def build_video_graph(prompt: str, prefix: str, image_name: str, frames: int = 81, fps: int = 24, aspect: str = "16:9") -> dict:
    w, h = get_dims(aspect, False)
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
        g["12"] = {"class_type": "WanVideoMemoryEfficientSageAttentionPatch", "inputs": {"model": ["10", 0]}}
        g["11"] = {"class_type": "WanVideoTeaCacheKJ", "inputs": {"model": ["12", 0], "rel_l1_thresh": 0.25, "start_percent": 0.1, "end_percent": 1.0, "cache_device": "main_device", "coefficients": "i2v_480"}}
        g["20"] = {"class_type": "CLIPVisionLoader", "inputs": {"clip_name": "clip_vision_h.safetensors"}}
        g["21"] = {"class_type": "LoadImage", "inputs": {"image": image_name}}
        g["22"] = {"class_type": "CLIPVisionEncode", "inputs": {"clip_vision": ["20", 0], "image": ["21", 0], "crop": "center"}}
        g["23"] = {"class_type": "WanImageToVideo", "inputs": {"positive": ["4", 0], "negative": ["5", 0], "vae": ["3", 0], "width": w, "height": h, "length": frames, "batch_size": 1, "clip_vision_output": ["22", 0], "start_image": ["21", 0]}}
        g["7"] = {"class_type": "KSampler", "inputs": {"model": ["11", 0], "positive": ["23", 0], "negative": ["23", 1], "latent_image": ["23", 2], "seed": int.from_bytes(os.urandom(4), "big"), "steps": 20, "cfg": 6.0, "sampler_name": "uni_pc", "scheduler": "simple", "denoise": 1.0}}
    else:
        g["1"] = {"class_type": "UNETLoader", "inputs": {"unet_name": "wan2.1_t2v_1.3B_fp16.safetensors", "weight_dtype": "default"}}
        g["12"] = {"class_type": "WanVideoMemoryEfficientSageAttentionPatch", "inputs": {"model": ["1", 0]}}
        g["11"] = {"class_type": "WanVideoTeaCacheKJ", "inputs": {"model": ["12", 0], "rel_l1_thresh": 0.25, "start_percent": 0.1, "end_percent": 1.0, "cache_device": "main_device", "coefficients": "1.3B"}}
        g["6"] = {"class_type": "EmptyHunyuanLatentVideo", "inputs": {"width": w, "height": h, "length": frames, "batch_size": 1}}
        g["7"] = {"class_type": "KSampler", "inputs": {"model": ["11", 0], "positive": ["4", 0], "negative": ["5", 0], "latent_image": ["6", 0], "seed": int.from_bytes(os.urandom(4), "big"), "steps": 20, "cfg": 6.0, "sampler_name": "uni_pc", "scheduler": "simple", "denoise": 1.0}}
    return g
def build_image_graph(prompt: str, prefix: str, aspect: str = "1:1") -> dict:
    w, h = get_dims(aspect, True)
    return {
        "1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": "flux1-dev-Q4_K_S.gguf"}},
        "2": {"class_type": "DualCLIPLoader", "inputs": {"clip_name1": "t5xxl_fp8_e4m3fn.safetensors", "clip_name2": "clip_l.safetensors", "type": "flux", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "ae.safetensors"}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}},
        "5": {"class_type": "EmptySD3LatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}},
        "10": {"class_type": "TorchCompileModelFluxAdvancedV2", "inputs": {"model": ["1", 0], "backend": "inductor", "fullgraph": False, "mode": "default", "dynamic": False, "compile_transformer_blocks_only": True}},
        "6": {"class_type": "KSampler", "inputs": {"model": ["10", 0], "positive": ["4", 0], "negative": ["4", 0], "latent_image": ["5", 0], "seed": int.from_bytes(os.urandom(4), "big"), "steps": 20, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}},
        "7": {"class_type": "VAEDecode", "inputs": {"samples": ["6", 0], "vae": ["3", 0]}},
        "8": {"class_type": "SaveImage", "inputs": {"images": ["7", 0], "filename_prefix": prefix}}
    }

def nvenc_upscale(raw_mp4: Path) -> Path:
    if not FFMPEG_BIN.exists(): return raw_mp4
    hd_mp4 = raw_mp4.with_name(f"{raw_mp4.stem}_1080p_NVENC.mp4")
    cmd = [str(FFMPEG_BIN), "-y", "-i", str(raw_mp4), "-vf", "scale=1920:1080:flags=lanczos", "-c:v", "h264_nvenc", "-preset", "p5", "-cq", "18", "-pix_fmt", "yuv420p", str(hd_mp4)]
    if subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0 and hd_mp4.exists():
        try: raw_mp4.unlink()
        except Exception: pass
        return hd_mp4
    return raw_mp4
TASK_QUEUE = asyncio.Queue()
async def cluster_worker():
    while True:
        item = await TASK_QUEUE.get()
        job_id, idea, mode, image_name, frames, aspect = (item + (81, '16:9'))[:6]
        try:
            purge_vram()
            update_job(job_id, status="Промпт...", progress=8, step_info="Ollama готовит промпт")
            prompt = enhance_prompt(idea, mode)
            update_job(job_id, status="Рендер...", progress=15, step_info="RTX 3060 выполняет граф", enhanced_prompt=prompt)
            cid = str(uuid.uuid4())
            graph = build_image_graph(prompt, f"Img_{job_id}", aspect) if mode == "image" else build_video_graph(prompt, f"Vid_{job_id}", image_name, frames, 24, aspect)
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
        except Exception:
            subprocess.Popen([py_exe, "main.py", "--listen", "127.0.0.1", "--port", "8188", "--use-sage-attention", "--reserve-vram", "1.5", "--fast"], cwd=str(COMFY_DIR))
            await asyncio.sleep(60)
HTML_UI = """<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>EMPIRE STUDIO 2026</title>
<style>
:root{--bg:#06080f;--card:rgba(17,24,39,0.85);--border:rgba(56,189,248,0.22);--accent:#38bdf8;--text:#f8fafc;--muted:#94a3b8}
*{box-sizing:border-box}
body{margin:0;background:radial-gradient(circle at 15% 10%,#0f172a 0%,#06080f 60%,#02040a 100%);color:var(--text);font-family:'Segoe UI',system-ui,sans-serif;min-height:100vh;padding:24px}
.wrap{max-width:1180px;margin:0 auto}
.topbar{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:14px;background:var(--card);border:1px solid var(--border);border-radius:16px;padding:16px 22px;margin-bottom:22px}
.brand{display:flex;align-items:center;gap:12px}
.logo{width:38px;height:38px;border-radius:10px;background:linear-gradient(135deg,#38bdf8,#8b5cf6);display:flex;align-items:center;justify-content:center;font-weight:900;font-size:18px;color:#06080f}
.brand h1{margin:0;font-size:19px;color:#38bdf8}
.brand small{display:block;color:var(--muted);font-size:11px}
.pills{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.pill{background:#0f172a;border:1px solid #1e293b;padding:6px 12px;border-radius:20px;font-size:12px;font-weight:600;display:flex;align-items:center;gap:6px}
.dot{width:8px;height:8px;border-radius:50%;background:#475569}.dot.on{background:#10b981;box-shadow:0 0 8px #10b981}.dot.px{background:#38bdf8;box-shadow:0 0 8px #38bdf8}
.btn-purge{background:#dc2626;color:#fff;border:none;padding:8px 14px;border-radius:10px;font-size:12px;font-weight:700;cursor:pointer}
.studio-card{background:var(--card);border:1px solid var(--border);border-radius:18px;padding:24px;margin-bottom:26px}
.presets{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:12px}
.chip{background:#1e293b;border:1px solid #334155;color:#cbd5e1;padding:5px 11px;border-radius:20px;font-size:12px;cursor:pointer}
.chip:hover{border-color:var(--accent);color:#fff}
textarea{width:100%;height:105px;background:#06080f;color:#fff;border:1px solid #334155;border-radius:12px;padding:14px;font-size:15px}
.controls-grid{display:grid;grid-template-columns:1.4fr 1fr 1fr;gap:12px;margin:14px 0}
.dropzone{background:#06080f;border:1px dashed #475569;border-radius:12px;padding:10px 14px;display:flex;align-items:center;justify-content:space-between;gap:8px}
select{width:100%;background:#06080f;color:#f8fafc;border:1px solid #334155;border-radius:12px;padding:12px;font-size:14px;font-weight:600}
.action-bar{display:flex;flex-wrap:wrap;gap:12px;margin-top:16px}
.btn-main{flex:1;min-width:180px;padding:15px 20px;border:none;border-radius:12px;font-size:15px;font-weight:800;cursor:pointer;color:#fff}
.btn-vid{background:linear-gradient(135deg,#059669,#10b981)}.btn-img{background:linear-gradient(135deg,#2563eb,#38bdf8)}.btn-magic{background:linear-gradient(135deg,#6d28d9,#8b5cf6)}
.gal-head{display:flex;justify-content:space-between;align-items:center;margin-bottom:16px}
.tabs{display:flex;gap:8px}
.tab{background:#111827;border:1px solid #334155;color:var(--muted);padding:6px 14px;border-radius:10px;font-size:12px;font-weight:700;cursor:pointer}
.tab.active{background:rgba(56,189,248,0.2);border-color:var(--accent);color:#fff}
.gallery{display:grid;grid-template-columns:repeat(auto-fill,minmax(460px,1fr));gap:18px}
.item{background:var(--card);border:1px solid #1e293b;border-radius:16px;padding:18px;display:flex;flex-direction:column;gap:12px}
.badge-st{padding:4px 10px;border-radius:8px;font-weight:700;font-size:12px}
.st-ok{background:rgba(16,185,129,0.15);color:#34d399}.st-run{background:rgba(56,189,248,0.15);color:#38bdf8}.st-err{background:rgba(239,68,68,0.15);color:#f87171}
.prog-wrap{background:#06080f;border-radius:10px;height:10px;overflow:hidden;border:1px solid #1e293b}
.prog-bar{background:linear-gradient(90deg,#3b82f6,#38bdf8,#10b981);height:100%;transition:width .4s}
video,img.preview{width:100%;border-radius:12px;background:#000;max-height:380px;object-fit:contain}
.item-acts{display:flex;flex-wrap:wrap;gap:8px;margin-top:auto}
.act{padding:8px 13px;font-size:12px;font-weight:700;border-radius:9px;background:#1e293b;color:#e2e8f0;text-decoration:none;border:1px solid #334155;cursor:pointer}
</style></head><body><div class="wrap">
<div class="topbar">
  <div class="brand"><div class="logo">AI</div><div><h1>EMPIRE STUDIO 2026</h1><small>RTX 3060 12GB • SAGEATTENTION • TEACACHE • NVENC</small></div></div>
  <div class="pills">
    <div class="pill"><span class="dot" id="d-comfy"></span>ComfyUI</div>
    <div class="pill"><span class="dot" id="d-ollama"></span>Alamut</div>
    <div class="pill"><span class="dot" id="d-px"></span><span id="t-px">USB</span></div>
    <div class="pill" id="t-vram">VRAM: 0 / 12288 MB</div>
    <div class="pill" id="t-sys">GPU: 0% • 0°C • Очередь: 0</div>
    <button class="btn-purge" onclick="act('/purge')">Сбросить VRAM</button>
  </div>
</div>
<div class="studio-card">
  <div class="presets">
    <span class="chip" onclick="setPreset('Ночной киберпанк-мегаполис под проливным дождем, неоновые отражения в лужах, пролет камеры, 8k')">Киберпанк-пролёт</span>
    <span class="chip" onclick="setPreset('Кинематографичный крупный план, драматическое боковое освещение, легкое движение ветра в волосах, плавный наезд камеры')">Оживление портрета</span>
    <span class="chip" onclick="setPreset('Эпический горный хребет на рассвете, золотые лучи солнца сквозь туман, плавный облет дроном, фотореализм')">Природа с дрона</span>
  </div>
  <textarea id="prompt" placeholder="Опишите сцену на русском (или введите 2-5 сцен с новой строки для пакетной раскадровки)..."></textarea>
  <div class="controls-grid">
    <div class="dropzone"><input type="file" id="imgFile" accept="image/*" style="color:#cbd5e1;font-size:12px;width:100%"><button class="act" onclick="document.getElementById('imgFile').value=''">✕</button></div>
    <select id="dur"><option value="81">Длительность: ~3.5 сек (81 кадр)</option><option value="121">Длительность: 5 сек (121 кадр)</option><option value="241">Длительность: 10 сек (241 кадр)</option></select>
    <select id="asp"><option value="16:9">Формат: 16:9 (Кино / YouTube)</option><option value="9:16">Формат: 9:16 (Reels / Shorts)</option><option value="1:1">Формат: 1:1 (Квадрат)</option></select>
  </div>
  <div class="action-bar">
    <button class="btn-main btn-vid" onclick="send('video')">Сделать видео</button>
    <button class="btn-main btn-img" onclick="send('image')">Сделать картинку</button>
    <button class="btn-main btn-magic" id="btnMagic" onclick="magicPrompt()">Улучшить промпт (Alamut)</button>
  </div>
</div>
<div class="gal-head"><h2>Галерея продакшна</h2><div class="tabs"><button class="tab active" onclick="setFilter('all',this)">Все</button><button class="tab" onclick="setFilter('video',this)">Видео</button><button class="tab" onclick="setFilter('image',this)">Фото</button></div></div>
<div id="gallery" class="gallery"></div></div>
<script>
let curFilter = 'all';
function setPreset(t){ document.getElementById('prompt').value = t; }
function setFilter(f, el){ curFilter = f; document.querySelectorAll('.tab').forEach(function(b){ b.classList.remove('active'); }); el.classList.add('active'); load(); }
async function magicPrompt(){
  const el = document.getElementById('prompt'), btn = document.getElementById('btnMagic');
  if(!el.value.trim()) return alert('Сначала напишите черновик идеи на русском');
  btn.innerText = 'Alamut пишет сценарий...'; btn.disabled = true;
  try{
    const fd = new FormData(); fd.append('prompt', el.value.trim()); fd.append('mode', 'video');
    const r = await fetch('/magic_prompt', {method:'POST', body:fd});
    const d = await r.json();
    if(d.enhanced) el.value = d.enhanced;
  } finally { btn.innerText = 'Улучшить промпт (Alamut)'; btn.disabled = false; }
}
async function send(mode){
  const p=document.getElementById('prompt').value.trim(), f=document.getElementById('imgFile').files[0];
  if(!p && !f) return alert('Введите промпт или выберите картинку');
  const fd=new FormData(); fd.append('prompt', p || 'Оживи изображение');
  fd.append('mode', (mode==='video'&&f)?'i2v':mode);
  fd.append('frames', document.getElementById('dur').value);
  fd.append('aspect', document.getElementById('asp').value);
  if(f) fd.append('file', f);
  document.getElementById('prompt').value=''; document.getElementById('imgFile').value='';
  await fetch('/run', {method:'POST', body:fd}); load();
}
async function act(u){ await fetch(u, {method:'POST'}); load(); }
async function pushPixel(id){ const r = await fetch('/push_pixel/'+id, {method:'POST'}); const d = await r.json(); alert(d.msg); }
function renderCard(x){
  const stCls = x.status==='Готово' ? 'st-ok' : (x.status.startsWith('Ошибка') ? 'st-err' : 'st-run');
  const isRun = x.status!=='Готово' && !x.status.startsWith('Ошибка');
  let h = '<div class="item">';
  h += '<div style="display:flex;justify-content:space-between"><span class="badge-st ' + stCls + '">[' + x.mode + '] ' + x.status + ' (' + x.progress + '%)</span><span style="color:#64748b">#' + x.job_id + '</span></div>';
  if(isRun){ h += '<div class="prog-wrap"><div class="prog-bar" style="width:' + x.progress + '%"></div></div><small style="color:#94a3b8">' + x.step_info + '</small>'; }
  h += '<div style="font-size:14px">' + x.idea + '</div>';
  if(x.media_url){ h += x.is_video ? '<video src="' + x.media_url + '" controls loop></video>' : '<img class="preview" src="' + x.media_url + '">'; }
  h += '<div class="item-acts">';
  if(x.media_url){ h += '<a class="act" href="' + x.media_url + '" download>Скачать</a>'; }
  if(x.media_url && !x.is_video){ h += '<button class="act" style="background:#065f46" onclick="act(\'/animate/' + x.job_id + '\')">Оживить в видео</button>'; }
  if(x.media_url){ h += '<button class="act" style="background:#1e3a8a" onclick="pushPixel(\'' + x.job_id + '\')">На Pixel 7 Pro</button>'; }
  h += '<button class="act" onclick="act(\'/retry/' + x.job_id + '\')">Повтор</button>';
  h += '<button class="act" style="background:#450a0a" onclick="act(\'/delete/' + x.job_id + '\')">X</button>';
  h += '</div></div>';
  return h;
}
async function load(){
  const [rj, rt] = await Promise.all([fetch('/jobs'), fetch('/telemetry')]);
  const d = await rj.json(), t = await rt.json();
  document.getElementById('d-comfy').className = 'dot ' + (t.comfy==='ON'?'on':'');
  document.getElementById('d-ollama').className = 'dot ' + (t.ollama==='ON'?'on':'');
  document.getElementById('d-px').className = 'dot ' + (t.pixel && t.pixel!=='OFF'?'px':'');
  document.getElementById('t-px').innerText = (!t.pixel || t.pixel==='OFF') ? 'USB: Нет' : t.pixel;
  document.getElementById('t-vram').innerText = 'VRAM: ' + (t.vram_used||0) + ' / ' + (t.vram_tot||12288) + ' MB';
  document.getElementById('t-sys').innerText = 'GPU: ' + (t.gpu||0) + '% | ' + (t.temp||0) + 'C | CPU: ' + t.cpu + '% | Очередь: ' + t.queue;
  const filtered = d.filter(function(x){ return curFilter==='all' || (curFilter==='video' && x.is_video) || (curFilter==='image' && !x.is_video); });
  document.getElementById('gallery').innerHTML = filtered.map(renderCard).join('');
}
setInterval(load, 2000); load();
</script></body></html>"""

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
    gpu_util, vram_used, vram_tot, gpu_temp = "0", "0", "12288", "0"
    try:
        out = subprocess.check_output(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used,memory.total,temperature.gpu", "--format=csv,noheader,nounits"], timeout=2).decode().strip()
        parts = [x.strip() for x in out.split(",")]
        if len(parts) == 4:
            gpu_util, vram_used, vram_tot, gpu_temp = parts
    except Exception:
        pass
    px_ok = "OFF"
    adb_bin = r"C:\AI_Project\bin\adb.exe" if Path(r"C:\AI_Project\bin\adb.exe").exists() else "adb"
    try:
        devs = subprocess.check_output([adb_bin, "devices", "-l"], timeout=2).decode()
        if any("pixel" in l.lower() and "device" in l.lower() for l in devs.splitlines()):
            px_ok = "PIXEL 7 PRO"
        elif any("\tdevice" in l for l in devs.splitlines()):
            px_ok = "ANDROID"
    except Exception:
        pass
    return {"cpu": psutil.cpu_percent(), "ram": psutil.virtual_memory().percent, "gpu": gpu_util, "vram_used": vram_used, "vram_tot": vram_tot, "temp": gpu_temp, "comfy": c_ok, "ollama": o_ok, "pixel": px_ok, "queue": TASK_QUEUE.qsize()}
@app.post("/magic_prompt")
def api_magic_prompt(prompt: str = Form(...), mode: str = Form("video")):
    enhanced = enhance_prompt(prompt, mode)
    return {"ok": True, "enhanced": enhanced}
@app.post("/purge")
def manual_purge():
    purge_vram()
    return {"ok": True}
@app.post("/run")
async def run_job(prompt: str = Form(...), mode: str = Form("video"), frames: int = Form(81), aspect: str = Form("16:9"), file: UploadFile = File(None)):
    lines = [ln.strip() for ln in prompt.splitlines() if ln.strip()]
    if len(lines) > 1 and not (file and file.filename):
        for idx, line_prompt in enumerate(lines, 1):
            jid = uuid.uuid4().hex[:8].upper()
            lbl = f"Сцена {idx}/{len(lines)} ({'Видео' if mode == 'video' else 'Картинка'})"
            with sqlite3.connect(DB_PATH) as conn:
                conn.execute("INSERT INTO jobs (job_id, mode, status, progress, step_info, idea, enhanced_prompt, input_image, output_file, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (jid, lbl, "В очереди...", 2, "Пакетная раскадровка", line_prompt, "", "", "", int(time.time())))
            await TASK_QUEUE.put((jid, line_prompt, mode, "", int(frames), aspect))
        return {"ok": True, "batch": len(lines)}
    job_id = uuid.uuid4().hex[:8].upper()
    saved_name = ""
    if file and file.filename:
        saved_name = f"{job_id}_{file.filename}"
        with open(IN_DIR / saved_name, "wb") as buf: shutil.copyfileobj(file.file, buf)
    label = "Видео из фото" if mode == "i2v" else ("Видео" if mode == "video" else "Картинка")
    with sqlite3.connect(DB_PATH) as conn: conn.execute("INSERT INTO jobs (job_id, mode, status, progress, step_info, idea, enhanced_prompt, input_image, output_file, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (job_id, label, "В очереди...", 2, "Ожидание очереди", prompt, "", saved_name, "", int(time.time())))
    await TASK_QUEUE.put((job_id, prompt, mode, saved_name, int(frames), aspect))
    return {"ok": True}
@app.post("/animate/{job_id}")
async def animate_existing(job_id: str):
    with sqlite3.connect(DB_PATH) as conn: row = conn.execute("SELECT idea, output_file FROM jobs WHERE job_id=?", (job_id,)).fetchone()
    if not row or not row[1] or not Path(row[1]).exists(): raise HTTPException(status_code=404)
    src = Path(row[1]); new_id = uuid.uuid4().hex[:8].upper(); saved_name = f"{new_id}_{src.name}"
    shutil.copy2(src, IN_DIR / saved_name)
    with sqlite3.connect(DB_PATH) as conn: conn.execute("INSERT INTO jobs (job_id, mode, status, progress, step_info, idea, enhanced_prompt, input_image, output_file, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (new_id, "Видео из фото", "В очереди...", 2, "I2V в очереди", row[0], "", saved_name, "", int(time.time())))
    await TASK_QUEUE.put((new_id, row[0], "i2v", saved_name))
    return {"ok": True}
@app.post("/retry/{job_id}")
async def retry_existing(job_id: str):
    with sqlite3.connect(DB_PATH) as conn: row = conn.execute("SELECT mode, idea, input_image FROM jobs WHERE job_id=?", (job_id,)).fetchone()
    if not row: raise HTTPException(status_code=404)
    m_raw = "i2v" if row[0] == "Видео из фото" else ("image" if row[0] == "Картинка" else "video")
    new_id = uuid.uuid4().hex[:8].upper()
    with sqlite3.connect(DB_PATH) as conn: conn.execute("INSERT INTO jobs (job_id, mode, status, progress, step_info, idea, enhanced_prompt, input_image, output_file, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (new_id, row[0], "В очереди...", 2, "Повтор в очереди", row[1], "", row[2] or "", "", int(time.time())))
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

@app.post("/push_pixel/{job_id}")
def push_to_pixel(job_id: str):
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute("SELECT output_file FROM jobs WHERE job_id=?", (job_id,)).fetchone()
    if not row or not row[0] or not Path(row[0]).exists():
        raise HTTPException(status_code=404, detail="Файл не найден")
    adb_bin = r"C:\AI_Project\bin\adb.exe"
    if not Path(adb_bin).exists():
        adb_bin = "adb"
    try:
        devs = subprocess.run([adb_bin, "devices", "-l"], capture_output=True, text=True, timeout=5).stdout
        lines = [l for l in devs.splitlines() if " device " in l or "\tdevice" in l]
        if not lines:
            return {"ok": False, "msg": "Pixel 7 Pro не в режиме отладки. Разрешите отладку по USB на экране телефона."}
        pixel_line = next((l for l in lines if "pixel" in l.lower()), lines[0])
        serial = pixel_line.split()[0]
        target_dir = "/sdcard/Download/AI_Studio_2026"
        subprocess.run([adb_bin, "-s", serial, "shell", "mkdir", "-p", target_dir], capture_output=True, timeout=5)
        fname = Path(row[0]).name
        remote_path = f"{target_dir}/{fname}"
        res = subprocess.run([adb_bin, "-s", serial, "push", row[0], remote_path], capture_output=True, text=True, timeout=30)
        if res.returncode == 0:
            subprocess.run([adb_bin, "-s", serial, "shell", "am", "broadcast", "-a", "android.intent.action.MEDIA_SCANNER_SCAN_FILE", "-d", f"file://{remote_path}"], capture_output=True, timeout=5)
            return {"ok": True, "msg": f"Отправлено на Pixel 7 Pro [{serial}] -> Download/AI_Studio_2026/"}
        return {"ok": False, "msg": f"Ошибка ADB: {res.stderr.strip() or res.stdout.strip()}"}
    except Exception as e:
        return {"ok": False, "msg": f"Сбой связи с Pixel: {e}"}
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

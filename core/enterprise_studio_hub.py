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
    sys_p = f"You are an Oscar-winning Hollywood cinematographer & VFX director (Sora/Kling/Wan2.2 benchmark). Include temporal motion physics, dynamic camera tracking, volumetric lighting, photorealistic textures, 24fps film grain. Rewrite this {mode} idea into ONE vivid English cinematic scene using ARRI Alexa 65, Panavision 35mm Anamorphic lens, Steadicam tracking motion, shallow depth of field, rim lighting, subsurface scattering, natural skin pores, physically based motion, volumetric global illumination, 24fps cinema shutter 180 deg, ACES filmic color grading. Enforce ACES color grading, 35mm film look, volumetric lighting, realistic physics, 24 FPS cinema shutter. Output ONLY the English prompt."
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
def build_video_graph(prompt: str, prefix: str, image_name: str, frames: int = 121, fps: int = 24, aspect: str = "16:9", seed: int = -1, post_fx: str = "rife") -> dict:
    purge_vram()
    w, h = (960, 544) if aspect == "16:9" else ((544, 960) if aspect == "9:16" else (720, 720))
    s_val = seed if seed >= 0 else int.from_bytes(os.urandom(4), "big")
    neg = "worst quality, low quality, blurry, pixelated, mosaic, blocky, 8-bit, lowres, jpeg artifacts, distorted, deformed, plastic skin, watermark, text, static, grainy"
    g = {
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": "umt5_xxl_fp8_e4m3fn_scaled.safetensors", "type": "wan", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "wan_2.1_vae.safetensors"}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": neg, "clip": ["2", 0]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["7", 0], "vae": ["3", 0]}}
    }
    if image_name:
        g.update({
            "1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": "wan2.1-i2v-14b-480p-Q4_K_M.gguf"}},
            "10": {"class_type": "wanBlockSwap", "inputs": {"model": ["1", 0], "offload_txt_emb": False, "offload_img_emb": False, "blocks_to_swap": 12}},
            "11": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["10", 0], "shift": 8.0}},
            "20": {"class_type": "CLIPVisionLoader", "inputs": {"clip_name": "clip_vision_h.safetensors"}},
            "21": {"class_type": "LoadImage", "inputs": {"image": image_name}},
            "22": {"class_type": "CLIPVisionEncode", "inputs": {"clip_vision": ["20", 0], "image": ["21", 0], "crop": "center"}},
            "23": {"class_type": "WanImageToVideo", "inputs": {"positive": ["4", 0], "negative": ["5", 0], "vae": ["3", 0], "width": w, "height": h, "length": min(frames, 121), "batch_size": 1, "clip_vision_output": ["22", 0], "start_image": ["21", 0]}},
            "7": {"class_type": "KSampler", "inputs": {"model": ["11", 0], "positive": ["23", 0], "negative": ["23", 1], "latent_image": ["23", 2], "seed": s_val, "steps": 28, "cfg": 6.0, "sampler_name": "uni_pc", "scheduler": "simple", "denoise": 1.0}}
        })
    else:
        g.update({
            "1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": "HighNoise/Wan2.2-T2V-A14B-HighNoise-Q4_K_M.gguf"}},
            "10": {"class_type": "wanBlockSwap", "inputs": {"model": ["1", 0], "offload_txt_emb": False, "offload_img_emb": False, "blocks_to_swap": 12}},
            "11": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["10", 0], "shift": 8.0}},
            "12": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": "LowNoise/Wan2.2-T2V-A14B-LowNoise-Q4_K_M.gguf"}},
            "13": {"class_type": "wanBlockSwap", "inputs": {"model": ["12", 0], "offload_txt_emb": False, "offload_img_emb": False, "blocks_to_swap": 12}},
            "15": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["13", 0], "shift": 8.0}},
            "6": {"class_type": "EmptyHunyuanLatentVideo", "inputs": {"width": w, "height": h, "length": min(frames, 121), "batch_size": 1}},
            "30": {"class_type": "KSamplerAdvanced", "inputs": {"model": ["11", 0], "add_noise": "enable", "noise_seed": s_val, "steps": 28, "cfg": 5.5, "sampler_name": "uni_pc", "scheduler": "simple", "positive": ["4", 0], "negative": ["5", 0], "latent_image": ["6", 0], "start_at_step": 0, "end_at_step": 14, "return_with_leftover_noise": "enable"}},
            "7": {"class_type": "KSamplerAdvanced", "inputs": {"model": ["15", 0], "add_noise": "disable", "noise_seed": s_val, "steps": 28, "cfg": 5.5, "sampler_name": "uni_pc", "scheduler": "simple", "positive": ["4", 0], "negative": ["5", 0], "latent_image": ["30", 0], "start_at_step": 14, "end_at_step": 28, "return_with_leftover_noise": "disable"}}
        })
    g["14"] = {"class_type": "RIFE VFI", "inputs": {"ckpt_name": "rife47.pth", "clear_cache_after_n_frames": 10, "multiplier": 2, "fast_mode": True, "ensemble": True, "scale_factor": 1.0, "frames": ["8", 0]}}
    g["9"] = {"class_type": "VHS_VideoCombine", "inputs": {"images": ["14", 0], "frame_rate": fps * 2, "loop_count": 0, "filename_prefix": prefix, "format": "video/h264-mp4", "pix_fmt": "yuv420p", "crf": 6, "save_metadata": True, "trim_to_audio": False, "pingpong": False, "save_output": True}}
    return g
def build_image_graph(prompt: str, prefix: str, aspect: str = "1:1") -> dict:
    purge_vram()
    w, h = get_dims(aspect, True)
    return {"1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": "flux1-dev-Q4_K_S.gguf"}}, "2": {"class_type": "DualCLIPLoader", "inputs": {"clip_name1": "t5xxl_fp8_e4m3fn.safetensors", "clip_name2": "clip_l.safetensors", "type": "flux", "device": "default"}}, "3": {"class_type": "VAELoader", "inputs": {"vae_name": "ae.safetensors"}}, "4": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}}, "5": {"class_type": "EmptySD3LatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}}, "6": {"class_type": "KSampler", "inputs": {"model": ["1", 0], "positive": ["4", 0], "negative": ["4", 0], "latent_image": ["5", 0], "seed": int.from_bytes(os.urandom(4), "big"), "steps": 35, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}}, "7": {"class_type": "VAEDecode", "inputs": {"samples": ["6", 0], "vae": ["3", 0]}}, "8": {"class_type": "SaveImage", "inputs": {"images": ["7", 0], "filename_prefix": prefix}}}
def nvenc_upscale(in_mp4: Path, out_mp4: Path):
    cmd = [
        FFMPEG_BIN, "-y", "-i", str(in_mp4),
        "-vf", "scale=1920:1080:flags=lanczos,unsharp=5:5:0.9:5:5:0.0,eq=contrast=1.04:saturation=1.06",
        "-r", "60",
        "-c:v", "h264_nvenc", "-preset", "p7", "-tune", "hq",
        "-rc", "cbr", "-b:v", "75M", "-maxrate", "90M", "-bufsize", "150M",
        "-pix_fmt", "yuv420p", "-c:a", "copy", str(out_mp4)
    ]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

def home(): return HTML_UI

@app.get("/app.js")
def get_app_js():
    from fastapi.responses import Response
    js = r"""let curFilter = 'all';
const $ = id => document.getElementById(id);
function setPreset(t){ if($('prompt')) $('prompt').value = t; }
function setFilter(f, el){
  curFilter = f;
  document.querySelectorAll('.tab').forEach(b => b.classList.remove('active'));
  if(el) el.classList.add('active');
  load();
}
async function magicPrompt(){
  const el = $('prompt'), btn = $('btnMagic');
  if(!el || !el.value.trim()) return alert('Сначала введите идею!');
  const orig = btn ? btn.innerText : 'Улучшить промпт';
  if(btn){ btn.innerText = 'Alamut пишет...'; btn.disabled = true; }
  try{
    const fd = new FormData();
    fd.append('prompt', el.value.trim());
    fd.append('mode', 'video');
    const r = await fetch('/magic_prompt', {method:'POST', body:fd});
    const d = await r.json();
    if(d.enhanced) el.value = d.enhanced;
  } catch(e){ alert('Ошибка Alamut: ' + e); }
  finally { if(btn){ btn.innerText = orig; btn.disabled = false; } }
}
async function send(mode){
  const pEl = $('prompt'), fEl = $('imgFile');
  const rawP = pEl ? pEl.value.trim() : '';
  const f = (fEl && fEl.files) ? fEl.files[0] : null;
  if(!rawP && !f) return alert('Введите промпт или выберите картинку!');
  const cam = $('camMove') ? $('camMove').value : '';
  const fd = new FormData();
  fd.append('prompt', (rawP + cam).trim() || 'Оживи изображение');
  fd.append('mode', (mode==='video' && f) ? 'i2v' : mode);
  fd.append('frames', $('dur') ? $('dur').value : '81');
  fd.append('aspect', $('asp') ? $('asp').value : '16:9');
  fd.append('post_fx', $('postFx') ? $('postFx').value : 'none');
  fd.append('seed', ($('seed') && $('seed').value) ? $('seed').value : '-1');
  if(f) fd.append('file', f);
  if(pEl) pEl.value = '';
  if(fEl) fEl.value = '';
  const r = await fetch('/run', {method:'POST', body:fd});
  if(!r.ok) alert('Ошибка запуска: ' + r.status);
  load();
}
async function act(u){ const r = await fetch(u, {method:'POST'}); if(!r.ok) alert('Ошибка: ' + r.status); load(); }
async function pushPixel(id){ const r = await fetch('/push_pixel/' + id, {method:'POST'}); const d = await r.json(); alert(d.msg); }
async function assembleMovie(){ const r = await fetch('/assemble_movie', {method:'POST'}); const d = await r.json(); alert(d.msg); load(); }
async function runStoryboard(){
  const p = $('prompt') ? $('prompt').value.trim() : '';
  if(!p) return alert('Введите идею фильма!');
  const fd = new FormData(); fd.append('prompt', p); fd.append('aspect', $('asp') ? $('asp').value : '16:9');
  const r = await fetch('/storyboard', {method:'POST', body:fd}); const d = await r.json(); alert(d.msg); load();
}
function renderCard(x){
  const stCls = x.status==='Готово' ? 'st-ok' : (x.status.indexOf('Ошибка')===0 ? 'st-err' : 'st-run');
  const isRun = x.status!=='Готово' && x.status.indexOf('Ошибка')!==0;
  let h = '<div class="item">';
  h += '<div style="display:flex;justify-content:space-between"><span class="badge-st ' + stCls + '">[' + x.mode + '] ' + x.status + ' (' + x.progress + '%)</span><span style="color:#64748b">#' + x.job_id + '</span></div>';
  if(isRun){ h += '<div class="prog-wrap"><div class="prog-bar" style="width:' + x.progress + '%"></div></div><small style="color:#94a3b8">' + x.step_info + '</small>'; }
  h += '<div style="font-size:14px">' + x.idea.replace(/</g,'&lt;') + '</div>';
  if(x.media_url){
    h += x.is_video ? '<video src="' + x.media_url + '" controls playsinline preload="metadata" loop style="width:100%;border-radius:10px;background:#000"></video>' : '<img class="preview" src="' + x.media_url + '">';
  }
  h += '<div class="item-acts">';
  if(x.media_url){ h += '<a class="act" href="' + x.media_url + '" download>Скачать</a>'; }
  if(x.media_url && !x.is_video){ h += '<button class="act" style="background:#065f46" onclick="act(\'/animate/' + x.job_id + '\')">Оживить в видео</button>'; }
  if(x.media_url && x.is_video){ h += '<button class="act" style="background:#7c2d12" onclick="act(\'/add_audio/' + x.job_id + '\')">Озвучить (MMAudio)</button>'; }
  if(x.media_url){ h += '<button class="act" style="background:#1e3a8a" onclick="pushPixel(\'' + x.job_id + '\')">На телефон (USB)</button>'; }
  h += '<button class="act" onclick="act(\'/retry/' + x.job_id + '\')">Повтор</button>';
  h += '<button class="act" style="background:#450a0a" onclick="act(\'/delete/' + x.job_id + '\')">X</button>';
  h += '</div></div>';
  return h;
}
async function load(){
  try{
    const [rj, rt] = await Promise.all([fetch('/jobs'), fetch('/telemetry')]);
    if(rt.ok){
      const t = await rt.json();
      if($('d-comfy')) $('d-comfy').className = 'dot ' + (t.comfy==='ON'?'on':'');
      if($('d-ollama')) $('d-ollama').className = 'dot ' + (t.ollama==='ON'?'on':'');
      if($('d-px')) $('d-px').className = 'dot ' + (t.pixel && t.pixel!=='OFF'?'px':'');
      if($('t-px')) $('t-px').innerText = (!t.pixel || t.pixel==='OFF') ? 'USB: Нет' : t.pixel;
      if($('t-vram')) $('t-vram').innerText = 'VRAM: ' + (t.vram_used||0) + ' / ' + (t.vram_tot||12288) + ' MB';
      if($('t-sys')) $('t-sys').innerText = 'GPU: ' + (t.gpu||0) + '% | ' + (t.temp||0) + 'C | CPU: ' + t.cpu + '% | Очередь: ' + t.queue;
    }
    if(rj.ok){
      const d = await rj.json();
      const filtered = d.filter(x => curFilter==='all' || (curFilter==='video' && x.is_video) || (curFilter==='image' && !x.is_video));
      if($('gallery')) $('gallery').innerHTML = filtered.map(renderCard).join('');
    }
  } catch(e){}
}
setInterval(load, 2000); load();"""
    return Response(content=js, media_type="application/javascript")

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
@app.post("/storyboard")
async def make_storyboard(prompt: str = Form(...), aspect: str = Form("16:9"), post_fx: str = Form("rife")):
    import urllib.request
    sys_sb = "You are a Hollywood film director. Split this movie concept into exactly 4 sequential cinematic shots (each 1 detailed English paragraph with ARRI Alexa 65, 35mm anamorphic lens, camera movement, lighting, realistic physics). Output ONLY 4 lines separated by newline without numbering."
    url = "http" + "://127.0.0.1:11434/api/generate"
    req = urllib.request.Request(url, data=json.dumps({"model": "qwen2.5:14b", "system": sys_sb, "prompt": prompt, "stream": False, "keep_alive": 0}).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
    raw = json.loads(urllib.request.urlopen(req, timeout=90).read().decode("utf-8")).get("response", "")
    shots = [s.strip() for s in raw.splitlines() if len(s.strip()) > 15][:4]
    if not shots:
        shots = [prompt]
    for idx, sc in enumerate(shots, 1):
        jid = uuid.uuid4().hex[:8].upper()
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute("INSERT INTO jobs VALUES (?, 'Кино-сцена', 'В очереди', 0, ?, ?, ?, '', '', ?)",
                         (jid, f"Сцена {idx}/{len(shots)}", f"[Сцена {idx}/{len(shots)}] {prompt[:40]}", sc, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        await TASK_QUEUE.put((jid, sc, "video", "", 81, aspect, -1, post_fx))
    return {"ok": True, "msg": f"В очередь поставлено {len(shots)} кино-сцен! После рендера нажмите 'Склеить фильм (MP4)'."}
@app.post("/assemble_movie")
def assemble_movie():
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute("SELECT output_file FROM jobs WHERE status='Готово' ORDER BY created_at ASC").fetchall()
    clips = [Path(r[0]) for r in rows if r[0] and Path(r[0]).is_file() and r[0].lower().endswith(".mp4")]
    if len(clips) < 2:
        return {"ok": False, "msg": f"Нужно минимум 2 готовых видео (сейчас: {len(clips)})"}
    lst = STUDIO_OUT / f"concat_{uuid.uuid4().hex[:6]}.txt"
    lst.write_text("\n".join([f"file '{c.as_posix()}'" for c in clips]), encoding="utf-8")
    out_mp4 = STUDIO_OUT / f"EMPIRE_MOVIE_{int(time.time())}.mp4"
    subprocess.run([FFMPEG_BIN, "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out_mp4)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    lst.unlink(missing_ok=True)
    jid = uuid.uuid4().hex[:8].upper()
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("INSERT INTO jobs VALUES (?, 'Фильм (Монтаж)', 'Готово', 100, 'Склеено из сцен', ?, '', '', ?, ?)",
                     (jid, f"Единый фильм ({len(clips)} сцен)", str(out_mp4), datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
    return {"ok": True, "msg": f"Склеен фильм из {len(clips)} сцен: {out_mp4.name}"}
@app.post("/purge")
def manual_purge():
    purge_vram()
    return {"ok": True}
@app.post("/run")
async def run_job(prompt: str = Form(...), mode: str = Form("video"), frames: int = Form(81), aspect: str = Form("16:9"), seed: int = Form(-1), post_fx: str = Form("none"), file: UploadFile = File(None)):
    lines = [ln.strip() for ln in prompt.splitlines() if ln.strip()]
    if len(lines) > 1 and not (file and file.filename):
        for idx, line_prompt in enumerate(lines, 1):
            jid = uuid.uuid4().hex[:8].upper()
            lbl = f"Сцена {idx}/{len(lines)} ({'Видео' if mode == 'video' else 'Картинка'})"
            with sqlite3.connect(DB_PATH) as conn:
                conn.execute("INSERT INTO jobs (job_id, mode, status, progress, step_info, idea, enhanced_prompt, input_image, output_file, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (jid, lbl, "В очереди...", 2, "Пакетная раскадровка", line_prompt, "", "", "", int(time.time())))
            await TASK_QUEUE.put((jid, line_prompt, mode, "", int(frames), aspect, int(seed), post_fx))
        return {"ok": True, "batch": len(lines)}
    job_id = uuid.uuid4().hex[:8].upper()
    saved_name = ""
    if file and file.filename:
        saved_name = f"{job_id}_{file.filename}"
        with open(IN_DIR / saved_name, "wb") as buf: shutil.copyfileobj(file.file, buf)
    label = "Видео из фото" if mode == "i2v" else ("Видео" if mode == "video" else "Картинка")
    with sqlite3.connect(DB_PATH) as conn: conn.execute("INSERT INTO jobs (job_id, mode, status, progress, step_info, idea, enhanced_prompt, input_image, output_file, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (job_id, label, "В очереди...", 2, "Ожидание очереди", prompt, "", saved_name, "", int(time.time())))
    await TASK_QUEUE.put((job_id, prompt, mode, saved_name, int(frames), aspect, int(seed), post_fx))
    return {"ok": True}
@app.post("/add_audio/{job_id}")
async def add_audio(job_id: str):
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute("SELECT idea, enhanced_prompt, output_file FROM jobs WHERE job_id=?", (job_id,)).fetchone()
    fp = Path(row[2]) if (row and row[2] and Path(row[2]).is_file()) else next(COMFY_OUT.rglob(f"*{job_id}*.mp4"), None)
    if not fp or not fp.is_file():
        return {"ok": False, "msg": "Видео не найдено"}
    new_id = uuid.uuid4().hex[:8].upper()
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("INSERT INTO jobs VALUES (?, 'Озвучка MMAudio', 'В очереди', 0, 'Ожидание звука', ?, ?, ?, '', ?)",
                     (new_id, row[0], row[1] or row[0], str(fp), datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
    await TASK_QUEUE.put((new_id, row[1] or row[0], "audio", str(fp), 81, "16:9", -1, "none"))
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
def push_to_phone(job_id: str):
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute("SELECT output_file FROM jobs WHERE job_id=?", (job_id,)).fetchone()
    fp = Path(row[0]) if (row and row[0] and Path(row[0]).is_file()) else next(COMFY_OUT.rglob(f"*{job_id}*"), None)
    if not fp or not fp.is_file():
        return {"ok": False, "msg": "Файл не найден на диске"}
    res = subprocess.run([ADB_BIN, "devices"], capture_output=True, text=True)
    devs = [l.split("	")[0] for l in res.stdout.splitlines()[1:] if "	device" in l]
    if not devs:
        return {"ok": False, "msg": "Ни один смартфон (Samsung/Pixel) не подключён по USB ADB"}
    sent = []
    for d in devs:
        remote = f"/sdcard/Download/AI_Studio_2026/{fp.name}"
        subprocess.run([ADB_BIN, "-s", d, "shell", "mkdir", "-p", "/sdcard/Download/AI_Studio_2026"], stdout=subprocess.DEVNULL)
        subprocess.run([ADB_BIN, "-s", d, "push", str(fp), remote], stdout=subprocess.DEVNULL, check=True)
        subprocess.run([ADB_BIN, "-s", d, "shell", "am", "broadcast", "-a", "android.intent.action.MEDIA_SCANNER_SCAN_FILE", "-d", f"file://{remote}"], stdout=subprocess.DEVNULL)
        sent.append(d)
    return {"ok": True, "msg": f"Отправлено в галерею ({', '.join(sent)}): {fp.name}"}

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
    return [{"job_id": r[0], "mode": r[1], "status": r[2], "progress": r[3] or 0, "step_info": r[4] or "", "idea": r[5], "media_url": f"/media/{r[0]}" if (r[6] and Path(r[6]).exists()) else "", "is_video": (str(out).lower().endswith(".mp4") or "видео" in mode.lower() or "фильм" in mode.lower() or "озвучка" in mode.lower())} for r in rows]
if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=9000)

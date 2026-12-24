import asyncio, json, os, shutil, sqlite3, subprocess, time, urllib.parse, urllib.request, uuid
from contextlib import asynccontextmanager
from pathlib import Path
import psutil, torch, uvicorn, websockets
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
COMFY_DIR = Path(r"C:\AI_Project\ComfyUI")
IN_DIR, COMFY_OUT = COMFY_DIR / "input", COMFY_DIR / "output"
STUDIO_OUT = Path(r"C:\AI_Project\comfyui-production\output")
DB_PATH = Path(r"C:\AI_Project\comfyui-production\data\studio_jobs.db")
HTML_PATH = Path(r"C:\AI_Project\comfyui-production\core\index.html")
FFMPEG_BIN = r"C:\AI_Project\bin\ffmpeg.exe" if Path(r"C:\AI_Project\bin\ffmpeg.exe").exists() else "ffmpeg"
ADB_BIN = r"C:\AI_Project\bin\adb.exe" if Path(r"C:\AI_Project\bin\adb.exe").exists() else "adb"
COMFY_HTTP, COMFY_WS = "http://127.0.0.1:8188", "ws://127.0.0.1:8188/ws"
OLLAMA_API = "http://127.0.0.1:11434/api/generate"
TASK_QUEUE = asyncio.Queue()
def init_db():
    for d in (DB_PATH.parent, IN_DIR, STUDIO_OUT): d.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as c:
        c.execute("PRAGMA journal_mode=WAL;")
        c.execute("CREATE TABLE IF NOT EXISTS jobs (job_id TEXT PRIMARY KEY, mode TEXT, status TEXT, progress INTEGER, step_info TEXT, idea TEXT, enhanced_prompt TEXT, input_image TEXT, last_image TEXT, audio_flag INTEGER, seed_val INTEGER, output_file TEXT, created_at INTEGER)")
def update_job(jid, **kw):
    if kw:
        with sqlite3.connect(DB_PATH) as c:
            c.execute("UPDATE jobs SET " + ",".join(k+"=?" for k in kw) + " WHERE job_id=?", list(kw.values())+[jid])
def purge_vram():
    for m in ["sabrina-director-turbo", "work:latest", "qwen2.5:14b", "gemma4:12b", "gemma4-gpu"]:
        try: urllib.request.urlopen(urllib.request.Request(OLLAMA_API, data=json.dumps({"model":m,"keep_alive":0}).encode(), headers={"Content-Type":"application/json"}, method="POST"), timeout=2)
        except Exception: pass
    try: urllib.request.urlopen(urllib.request.Request(COMFY_HTTP+"/free", data=json.dumps({"unload_models":True,"free_memory":True}).encode(), headers={"Content-Type":"application/json"}, method="POST"), timeout=4)
    except Exception: pass
    if torch.cuda.is_available():
        torch.cuda.empty_cache(); torch.cuda.ipc_collect()

def enhance_prompt(idea, mode):
    sys_p = f"Oscar-winning cinematographer. Rewrite this {mode} idea into ONE vivid English prompt using ARRI Alexa 65, 35mm Anamorphic lens, Steadicam motion, volumetric lighting, 24fps, ACES color grading. Output ONLY the English prompt."
    for m in ["sabrina-director-turbo", "work:latest", "qwen2.5:14b", "gemma4-gpu", "gemma4:12b"]:
        try:
            req = urllib.request.Request(OLLAMA_API, data=json.dumps({"model":m,"prompt":f"{sys_p}\nIdea: {idea}","stream":False,"keep_alive":0}).encode(), headers={"Content-Type":"application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=25) as r:
                res = json.loads(r.read().decode()).get("response","").strip()
                if res: return res
        except Exception: continue
    return idea
def build_image_graph(prompt, prefix, aspect="16:9", seed=-1):
    w, h = (1280, 720) if aspect == "16:9" else ((720, 1280) if aspect == "9:16" else (1024, 1024))
    s = seed if seed >= 0 else int.from_bytes(os.urandom(4), "big")
    return {
        "1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": "flux1-dev-Q4_K_S.gguf"}},
        "2": {"class_type": "DualCLIPLoader", "inputs": {"clip_name1": "t5xxl_fp8_e4m3fn.safetensors", "clip_name2": "clip_l.safetensors", "type": "flux", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "ae.safetensors"}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": "", "clip": ["2", 0]}},
        "6": {"class_type": "EmptySD3LatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}},
        "7": {"class_type": "KSampler", "inputs": {"model": ["1", 0], "positive": ["4", 0], "negative": ["5", 0], "latent_image": ["6", 0], "seed": s, "steps": 24, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["7", 0], "vae": ["3", 0]}},
        "10": {"class_type": "UpscaleModelLoader", "inputs": {"model_name": "4x-UltraSharp.pth"}},
        "11": {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["10", 0], "image": ["8", 0]}},
        "12": {"class_type": "ImageScaleBy", "inputs": {"image": ["11", 0], "upscale_method": "lanczos", "scale_by": 0.5}},
        "9": {"class_type": "SaveImage", "inputs": {"images": ["12", 0], "filename_prefix": prefix}}
    }
def build_video_graph(prompt, prefix, img1="", img2="", frames=81, aspect="16:9", seed=-1, use_audio=0):
    w, h = (832, 480) if aspect == "16:9" else ((480, 832) if aspect == "9:16" else (640, 640))
    s = seed if seed >= 0 else int.from_bytes(os.urandom(4), "big")
    ln = min(max(int(frames), 25), 121)
    neg = "worst quality, low quality, blurry, pixelated, mosaic, blocky, jpeg artifacts, distorted, deformed, plastic skin, watermark, text, static, overexposed, solarized"
    g = {
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": "umt5_xxl_fp8_e4m3fn_scaled.safetensors", "type": "wan", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "wan_2.1_vae.safetensors"}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": neg, "clip": ["2", 0]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["7", 0], "vae": ["3", 0]}},
        "14": {"class_type": "RIFE VFI", "inputs": {"ckpt_name": "rife47.pth", "clear_cache_after_n_frames": 10, "multiplier": 2, "fast_mode": True, "ensemble": True, "scale_factor": 1.0, "dtype": "float32", "batch_size": 1, "torch_compile": False, "frames": ["8", 0]}},
        "9": {"class_type": "VHS_VideoCombine", "inputs": {"images": ["14", 0], "frame_rate": 48, "loop_count": 0, "filename_prefix": prefix, "format": "video/h264-mp4", "pix_fmt": "yuv420p", "crf": 14, "save_metadata": True, "trim_to_audio": False, "pingpong": False, "save_output": True}}
    }
    if img1:
        g["1"] = {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": r"HighNoise\Wan2.2-I2V-A14B-HighNoise-Q6_K.gguf"}}
        g["10"] = {"class_type": "wanBlockSwap", "inputs": {"model": ["1", 0], "offload_txt_emb": False, "offload_img_emb": False, "blocks_to_swap": 10}}
        g["12"] = {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": r"LowNoise\Wan2.2-I2V-A14B-LowNoise-Q6_K.gguf"}}
        g["13"] = {"class_type": "wanBlockSwap", "inputs": {"model": ["12", 0], "offload_txt_emb": False, "offload_img_emb": False, "blocks_to_swap": 10}}
        g["20"] = {"class_type": "CLIPVisionLoader", "inputs": {"clip_name": "clip_vision_h.safetensors"}}
        g["21"] = {"class_type": "LoadImage", "inputs": {"image": img1}}
        g["22"] = {"class_type": "CLIPVisionEncode", "inputs": {"clip_vision": ["20", 0], "image": ["21", 0], "crop": "center"}}
        if img2:
            g["24"] = {"class_type": "LoadImage", "inputs": {"image": img2}}
            g["25"] = {"class_type": "CLIPVisionEncode", "inputs": {"clip_vision": ["20", 0], "image": ["24", 0], "crop": "center"}}
            g["23"] = {"class_type": "WanFirstLastFrameToVideo", "inputs": {"positive": ["4", 0], "negative": ["5", 0], "vae": ["3", 0], "width": w, "height": h, "length": ln, "batch_size": 1, "clip_vision_start_image": ["22", 0], "clip_vision_end_image": ["25", 0], "start_image": ["21", 0], "end_image": ["24", 0]}}
        else:
            g["23"] = {"class_type": "WanImageToVideo", "inputs": {"positive": ["4", 0], "negative": ["5", 0], "vae": ["3", 0], "width": w, "height": h, "length": ln, "batch_size": 1, "clip_vision_output": ["22", 0], "start_image": ["21", 0]}}
        g["7"] = {"class_type": "KSampler", "inputs": {"model": ["10", 0], "positive": ["23", 0], "negative": ["23", 1], "latent_image": ["23", 2], "seed": s, "steps": 28, "cfg": 5.5, "sampler_name": "dpmpp_2m", "scheduler": "beta", "denoise": 1.0}}
    else:
        g.update({
            "1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": r"HighNoise\Wan2.2-T2V-A14B-HighNoise-Q4_K_M.gguf"}},
            "10": {"class_type": "wanBlockSwap", "inputs": {"model": ["1", 0], "offload_txt_emb": False, "offload_img_emb": False, "blocks_to_swap": 10}},
            "12": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": r"LowNoise\Wan2.2-T2V-A14B-LowNoise-Q4_K_M.gguf"}},
            "13": {"class_type": "wanBlockSwap", "inputs": {"model": ["12", 0], "offload_txt_emb": False, "offload_img_emb": False, "blocks_to_swap": 10}},
            "6": {"class_type": "EmptyHunyuanLatentVideo", "inputs": {"width": w, "height": h, "length": ln, "batch_size": 1}},
            "30": {"class_type": "KSamplerAdvanced", "inputs": {"model": ["10", 0], "add_noise": "enable", "noise_seed": s, "steps": 28, "cfg": 5.5, "sampler_name": "dpmpp_2m", "scheduler": "beta", "positive": ["4", 0], "negative": ["5", 0], "latent_image": ["6", 0], "start_at_step": 0, "end_at_step": 14, "return_with_leftover_noise": "enable"}},
            "7": {"class_type": "KSamplerAdvanced", "inputs": {"model": ["13", 0], "add_noise": "disable", "noise_seed": s, "steps": 28, "cfg": 5.5, "sampler_name": "dpmpp_2m", "scheduler": "beta", "positive": ["4", 0], "negative": ["5", 0], "latent_image": ["30", 0], "start_at_step": 14, "end_at_step": 28, "return_with_leftover_noise": "disable"}}
        })
    if int(use_audio) == 1 and Path(r"C:\AI_Models\mmaudio\weights\mmaudio_large_44k_v2.pth").exists():
        g["40"] = {"class_type": "MMAudioModelLoader", "inputs": {"mmaudio_model": "mmaudio_large_44k_v2.pth", "base_precision": "fp16"}}
        g["42"] = {"class_type": "MMAudioFeatureUtilsLoader", "inputs": {"vae_model": "v1-44.pth", "synchformer_model": "synchformer_state_dict.pth", "clip_model": "apple_DFN5B-CLIP-ViT-H-14-384_fp16.safetensors", "mode": "44k", "bigvgan_model": "best_netG.pt"}}
        g["41"] = {"class_type": "MMAudioSampler", "inputs": {"mmaudio_model": ["40", 0], "feature_utils": ["42", 0], "images": ["14", 0], "prompt": prompt, "negative_prompt": "noise, distortion, silence", "duration": round(ln / 24.0, 2), "steps": 25, "cfg": 4.5, "seed": s}}
        g["9"]["inputs"]["audio"] = ["41", 0]
    return g
def nvenc_mastering(in_mp4, out_mp4):
    res = subprocess.run([FFMPEG_BIN, "-y", "-i", str(in_mp4), "-vf", "scale=1920:1080:flags=lanczos,unsharp=5:5:0.8:5:5:0.0", "-r", "60", "-c:v", "h264_nvenc", "-rc", "vbr", "-cq", "14", "-b:v", "45M", "-maxrate", "65M", "-pix_fmt", "yuv420p", "-c:a", "copy", str(out_mp4)], capture_output=True)
    if res.returncode != 0 or not out_mp4.exists() or out_mp4.stat().st_size == 0: shutil.copy2(in_mp4, out_mp4)
def extract_last_frame(mp4_path, out_png):
    subprocess.run([FFMPEG_BIN, "-y", "-sseof", "-0.1", "-i", str(mp4_path), "-update", "1", "-q:v", "1", str(out_png)], capture_output=True)
    return out_png.exists() and out_png.stat().st_size > 0

async def cluster_worker():
    prev_last = ""
    while True:
        jid = await TASK_QUEUE.get()
        try:
            with sqlite3.connect(DB_PATH) as c:
                row = c.execute("SELECT mode,idea,enhanced_prompt,input_image,last_image,seed_val,audio_flag FROM jobs WHERE job_id=?", (jid,)).fetchone()
            if not row: continue
            mode, idea, enh_p, img1, img2, seed_val, audio_flag = row
            if not img1 and prev_last and mode == "video":
                with sqlite3.connect(DB_PATH) as c:
                    st = c.execute("SELECT step_info FROM jobs WHERE job_id=?", (jid,)).fetchone()
                if st and str(st[0]).startswith("Авто-сценарий"):
                    img1 = prev_last
            purge_vram()
            update_job(jid, status="Промпт...", progress=10, step_info="Alamut улучшает промпт")
            prompt = enh_p if enh_p else await asyncio.to_thread(enhance_prompt, idea, mode)
            update_job(jid, status="Рендер...", progress=20, step_info="RTX 3060 выполняет граф", enhanced_prompt=prompt)
            cid, prefix = str(uuid.uuid4()), f"EMPIRE_{jid}"
            graph = build_image_graph(prompt, prefix, "16:9", seed_val) if mode == "image" else build_video_graph(prompt, prefix, img1, img2, 81, "16:9", seed_val, audio_flag)
            async with websockets.connect(f"{COMFY_WS}?clientId={urllib.parse.quote(cid)}") as ws:
                req = urllib.request.Request(f"{COMFY_HTTP}/prompt", data=json.dumps({"prompt":graph,"client_id":cid}).encode(), headers={"Content-Type":"application/json"}, method="POST")
                with urllib.request.urlopen(req, timeout=15) as r: pid = json.loads(r.read().decode())["prompt_id"]
                while True:
                    raw = await ws.recv()
                    if isinstance(raw, bytes): continue
                    msg = json.loads(raw)
                    mt, dt = msg.get("type"), msg.get("data", {})
                    if dt.get("prompt_id") and dt.get("prompt_id") != pid: continue
                    if mt == "progress":
                        v, m = dt.get("value", 0), max(dt.get("max", 1), 1)
                        update_job(jid, progress=20 + int((v / m) * 70), step_info=f"Шаг {v}/{m}")
                    elif mt == "executing" and dt.get("node") is None: break
            ext = "*.png" if mode == "image" else "*.mp4"
            files = sorted(COMFY_OUT.rglob(f"{prefix}{ext}"), key=lambda x: x.stat().st_mtime, reverse=True)
            if not files: raise RuntimeError("Файл не найден в output")
            if mode == "image":
                final_p = STUDIO_OUT / files[0].name
                shutil.copy2(files[0], final_p)
            else:
                update_job(jid, status="Мастеринг...", progress=92, step_info="NVENC 1080p 60FPS")
                final_p = STUDIO_OUT / f"EMPIRE_{jid}_1080p60.mp4"
                await asyncio.to_thread(nvenc_mastering, files[0], final_p)
                lp = IN_DIR / f"last_{jid}.png"
                if await asyncio.to_thread(extract_last_frame, final_p, lp):
                    prev_last = lp.name
                try:
                    devs = subprocess.check_output([ADB_BIN, "devices"], timeout=2).decode()
                    if any("\tdevice" in l for l in devs.splitlines()[1:]):
                        subprocess.run([ADB_BIN, "shell", "mkdir", "-p", "/sdcard/Download/AI_Studio_2026"], capture_output=True)
                        subprocess.run([ADB_BIN, "push", str(final_p), f"/sdcard/Download/AI_Studio_2026/{final_p.name}"], capture_output=True)
                        subprocess.run([ADB_BIN, "shell", "am", "broadcast", "-a", "android.intent.action.MEDIA_SCANNER_SCAN_FILE", "-d", f"file:///sdcard/Download/AI_Studio_2026/{final_p.name}"], capture_output=True)
                except Exception:
                    pass
            update_job(jid, status="Готово", progress=100, step_info="Завершено", output_file=str(final_p))
        except Exception as e:
            update_job(jid, status=f"Ошибка: {str(e)[:100]}", progress=0, step_info="Сбой")
        finally:
            purge_vram(); TASK_QUEUE.task_done()
@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db(); w = asyncio.create_task(cluster_worker()); yield; w.cancel()
app = FastAPI(title="EMPIRE STUDIO 2026", lifespan=lifespan)
@app.get("/", response_class=HTMLResponse)
async def root():
    return HTML_PATH.read_text(encoding="utf-8", errors="replace") if HTML_PATH.exists() else "EMPIRE STUDIO 2026"
@app.get("/telemetry")
async def telemetry():
    c_ok, o_ok, px_ok = "OFF", "OFF", "OFF"
    try: urllib.request.urlopen(f"{COMFY_HTTP}/system_stats", timeout=1); c_ok = "ON"
    except Exception: pass
    try: urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=1); o_ok = "ON"
    except Exception: pass
    vu, vt, gu, gt = 0, 12288, "0", "0"
    if torch.cuda.is_available():
        fr, tot = torch.cuda.mem_get_info()
        vt, vu = tot // (1024*1024), (tot - fr) // (1024*1024)
    try:
        devs = subprocess.check_output([ADB_BIN, "devices", "-l"], timeout=2).decode()
        if any("device" in l for l in devs.splitlines()[1:]): px_ok = "PIXEL / USB"
    except Exception: pass
    return {"comfy":c_ok,"ollama":o_ok,"pixel":px_ok,"vram_used":vu,"vram_tot":vt,"gpu":gu,"temp":gt,"queue":TASK_QUEUE.qsize()}
@app.post("/purge")
async def api_purge(): purge_vram(); return {"ok": True}
@app.post("/magic_prompt")
async def api_magic(prompt: str = Form(...)): return {"ok": True, "enhanced": await asyncio.to_thread(enhance_prompt, prompt, "video")}
@app.post("/run")
async def run_job(prompt: str = Form(""), mode: str = Form("video"), seed: int = Form(-1), use_audio: str = Form("0"), file1: UploadFile | None = File(None), file2: UploadFile | None = File(None)):
    jid = uuid.uuid4().hex[:8].upper()
    s1, s2 = "", ""
    if file1 and file1.filename:
        s1 = f"{jid}_A_{Path(file1.filename).name}"
        (IN_DIR / s1).write_bytes(await file1.read())
    if file2 and file2.filename:
        s2 = f"{jid}_B_{Path(file2.filename).name}"
        (IN_DIR / s2).write_bytes(await file2.read())
    with sqlite3.connect(DB_PATH) as c:
        c.execute("INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", (jid, mode, "В очереди", 0, "Ожидание GPU", prompt, "", s1, s2, int(use_audio), seed, "", int(time.time())))
    await TASK_QUEUE.put(jid)
    return {"ok": True, "job_id": jid}
@app.post("/retry/{jid}")
async def retry(jid: str):
    ns = int.from_bytes(os.urandom(4), "big")
    update_job(jid, status="В очереди", progress=0, step_info="Повтор", seed_val=ns)
    await TASK_QUEUE.put(jid); return {"ok": True}
@app.post("/delete/{jid}")
async def delete_j(jid: str):
    with sqlite3.connect(DB_PATH) as c: c.execute("DELETE FROM jobs WHERE job_id=?", (jid,))
    return {"ok": True}
@app.post("/push_pixel/{jid}")
async def push_px(jid: str):
    with sqlite3.connect(DB_PATH) as c: r = c.execute("SELECT output_file FROM jobs WHERE job_id=?", (jid,)).fetchone()
    if not r or not r[0] or not Path(r[0]).exists(): return {"ok": False, "msg": "Файл не найден"}
    src = Path(r[0]); dst = f"/sdcard/Download/AI_Studio_2026/{src.name}"
    subprocess.run([ADB_BIN, "shell", "mkdir", "-p", "/sdcard/Download/AI_Studio_2026"], capture_output=True)
    res = subprocess.run([ADB_BIN, "push", str(src), dst], capture_output=True, text=True)
    return {"ok": res.returncode == 0, "msg": "Отправлено на Pixel" if res.returncode == 0 else res.stderr}
@app.get("/media/{jid}")
async def media(jid: str):
    with sqlite3.connect(DB_PATH) as c: r = c.execute("SELECT output_file FROM jobs WHERE job_id=?", (jid,)).fetchone()
    if not r or not r[0] or not Path(r[0]).exists(): raise HTTPException(404)
    return FileResponse(r[0])
@app.get("/jobs")
async def jobs():
    with sqlite3.connect(DB_PATH) as c:
        c.row_factory = sqlite3.Row
        rows = c.execute("SELECT * FROM jobs ORDER BY created_at DESC LIMIT 30").fetchall()
    out = []
    for r in rows:
        d = dict(r); of = str(d.get("output_file") or "")
        ok = len(of) > 2 and Path(of).is_file()
        d["media_url"] = f"/media/{d['job_id']}" if ok else ""
        d["is_video"] = of.lower().endswith(".mp4") or d.get("mode") in ("video", "i2v")
        out.append(d)
    return out

@app.post("/storyboard")
async def storyboard(prompt: str = Form(...)):
    sys_p = "Split this idea into 4 sequential cinematic video shots in English. Output ONLY 4 lines separated by newline."
    req = urllib.request.Request(OLLAMA_API, data=json.dumps({"model":"sabrina-director-turbo","prompt":f"{sys_p}\nIdea: {prompt}","stream":False}).encode(), headers={"Content-Type":"application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        lines = [l.strip(" -01234.") for l in json.loads(r.read().decode()).get("response","").splitlines() if l.strip()][:4]
    with sqlite3.connect(DB_PATH) as c:
        c.execute("UPDATE jobs SET step_info='Авто-сценарий-старт' WHERE job_id='NONE'")
    for idx, shot in enumerate(lines):
        step_tag = "Авто-сценарий-1" if idx == 0 else step_tag
        jid = uuid.uuid4().hex[:8].upper()
        with sqlite3.connect(DB_PATH) as c:
            c.execute("INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", (jid, "video", "В очереди", 0, step_tag, shot, shot, "", "", 0, -1, "", int(time.time())))
        await TASK_QUEUE.put(jid)
    return {"ok": True, "count": len(lines)}
@app.post("/assemble_movie")
async def assemble_movie():
    with sqlite3.connect(DB_PATH) as c:
        rows = [r[0] for r in c.execute("SELECT output_file FROM jobs WHERE status LIKE 'Готово%' AND output_file LIKE '%.mp4' ORDER BY created_at ASC").fetchall() if r[0] and Path(r[0]).exists()]
    if len(rows) < 2: return {"ok": False, "msg": "Нужно минимум 2 готовых видео"}
    lst = STUDIO_OUT / "concat.txt"
    lst.write_text("\n".join(f"file '{Path(x).as_posix()}'" for x in rows), encoding="utf-8")
    out = STUDIO_OUT / f"EMPIRE_MOVIE_{int(time.time())}.mp4"
    subprocess.run([FFMPEG_BIN, "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out)], capture_output=True)
    return {"ok": out.exists(), "file": str(out)}

@app.post("/add_music/{jid}")
async def add_music(jid: str, audio: UploadFile = File(...)):
    with sqlite3.connect(DB_PATH) as c: r = c.execute("SELECT output_file FROM jobs WHERE job_id=?", (jid,)).fetchone()
    if not r or not r[0] or not Path(r[0]).exists(): return {"ok": False, "msg": "Видео не найдено"}
    vid_p = Path(r[0])
    aud_p = IN_DIR / f"aud_{jid}_{Path(audio.filename).name}"
    aud_p.write_bytes(await audio.read())
    out_p = STUDIO_OUT / f"{vid_p.stem}_MUSIC.mp4"
    res = subprocess.run([FFMPEG_BIN, "-y", "-i", str(vid_p), "-i", str(aud_p), "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "320k", "-shortest", str(out_p)], capture_output=True)
    if res.returncode == 0 and out_p.exists():
        update_job(jid, output_file=str(out_p))
        return {"ok": True, "file": str(out_p)}
    return {"ok": False, "msg": "Ошибка FFmpeg"}
if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=9000)

import inspect; inspect.currentframe().f_code.co_name
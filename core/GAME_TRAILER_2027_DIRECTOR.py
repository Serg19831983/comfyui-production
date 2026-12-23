import asyncio, gc, json, random, shutil, subprocess, uuid
from pathlib import Path
import aiohttp, torch
COMFY_HTTP = "http://127.0.0.1:8188"
COMFY_WS = "ws://127.0.0.1:8188/ws"
IN_DIR = Path(r"C:\AI_Project\ComfyUI\input")
OUT_DIR = Path(r"C:\AI_Project\comfyui-production\output\TRAILER_2027")
FFMPEG = Path(r"C:\AI_Project\bin\ffmpeg.exe")
ADB = Path(r"C:\AI_Project\bin\adb.exe")
OUT_DIR.mkdir(parents=True, exist_ok=True)
# Сюжетные акты игры 2027 года (можно увеличить TOTAL_SCENES до 120 для 10-минутного фильма)
TOTAL_SCENES = 6  # 6 сцен по 5 сек = 30 сек эпического трейлера (ставь 120 для 10 минут)
STORY_ACTS = [
    ("Cinematic AAA game intro 2027, Unreal Engine 5.6 path tracing, aerial drone flying fast through a massive futuristic cyberpunk metropolis at night, volumetric rain, neon holograms, wet reflections, 8k hyper-realistic",
     "camera flying rapidly forward through rain and neon lights, cinematic dynamic motion, smooth 60fps"),
    ("Close-up portrait of a futuristic cybernetic warrior in sleek black carbon-titanium armor standing on a skyscraper edge in rain, glowing cyan visor, sparks flying in wind, ARRI Alexa 65, 35mm anamorphic, dramatic rim light",
     "warrior slowly turning head toward camera, rain drops falling, glowing visor pulsing, subtle heroic breathing"),
    ("Futuristic matte-black hypercar drifting at extreme speed through a glowing neon tunnel, blue plasma exhaust flames, water spray, intense motion blur, raytraced reflections, photorealistic 8k",
     "hypercar speeding rapidly forward, wheels spinning fast, sparks and water splashing, dynamic chase camera"),
    ("Colossal futuristic combat mech walking through smoky ruined sci-fi city at night, glowing red energy core, volumetric god rays, debris floating in air, epic scale, IMAX cinema quality",
     "giant mech taking heavy step forward, smoke billowing, energy core glowing brightly, cinematic camera shake")
]
async def free_vram(session: aiohttp.ClientSession):
    try:
        async with session.post(f"{COMFY_HTTP}/free", json={"unload_models": True, "free_memory": True}, timeout=8) as r:
            await r.read()
    except Exception:
        pass
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
        torch.cuda.ipc_collect()
    gc.collect()
async def run_graph(session: aiohttp.ClientSession, wf: dict) -> dict:
    cid = str(uuid.uuid4())
    async with session.ws_connect(f"{COMFY_WS}?clientId={cid}", heartbeat=30) as ws:
        async with session.post(f"{COMFY_HTTP}/prompt", json={"prompt": wf, "client_id": cid}) as r:
            if r.status != 200:
                raise RuntimeError(f"ComfyUI Error {r.status}: {await r.text()}")
            pid = (await r.json())["prompt_id"]
        async for msg in ws:
            if msg.type == aiohttp.WSMsgType.TEXT:
                ev = json.loads(msg.data)
                if ev.get("data", {}).get("prompt_id") != pid:
                    continue
                if ev.get("type") == "progress":
                    d = ev["data"]
                    print(f"\r   [GPU] Шаг {d['value']}/{d['max']}", end="", flush=True)
                elif ev.get("type") == "execution_error":
                    raise RuntimeError(f"\n[ERROR] {ev['data'].get('exception_message')}")
                elif ev.get("type") == "executing" and ev["data"].get("node") is None:
                    print("")
                    break
    async with session.get(f"{COMFY_HTTP}/history/{pid}") as h:
        return (await h.json()).get(pid, {}).get("outputs", {})
async def produce_trailer():
    subprocess.run([r"C:\AI_Project\ComfyUI\venv_prod\Scripts\python.exe", r"C:\AI_Project\vram_and_audit.py"])
    clip_files = []
    async with aiohttp.ClientSession() as session:
        for idx in range(TOTAL_SCENES):
            img_prompt, vid_prompt = STORY_ACTS[idx % len(STORY_ACTS)]
            print(f"\n🎬 [СЦЕНА {idx+1}/{TOTAL_SCENES}] Генерация ключевого 8K-кадра (Flux.1 Dev)...")
            await free_vram(session)
            # 1. Ключевой кадр Flux.1 Dev Q4_K_S
            flux_wf = {
                "1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": "flux1-dev-Q4_K_S.gguf"}},
                "2": {"class_type": "DualCLIPLoader", "inputs": {"clip_name1": "t5xxl_fp8_e4m3fn.safetensors", "clip_name2": "clip_l.safetensors", "type": "flux"}},
                "3": {"class_type": "VAELoader", "inputs": {"vae_name": "ae.safetensors"}},
                "4": {"class_type": "CLIPTextEncode", "inputs": {"text": img_prompt, "clip": ["2", 0]}},
                "5": {"class_type": "EmptySD3LatentImage", "inputs": {"width": 1024, "height": 576, "batch_size": 1}},
                "6": {"class_type": "KSampler", "inputs": {
                    "seed": random.randint(1, 2**31), "steps": 18, "cfg": 1.0, "sampler_name": "euler",
                    "scheduler": "simple", "denoise": 1.0, "model": ["1", 0], "positive": ["4", 0], "negative": ["4", 0], "latent_image": ["5", 0]
                }},
                "7": {"class_type": "VAEDecode", "inputs": {"samples": ["6", 0], "vae": ["3", 0]}},
                "8": {"class_type": "SaveImage", "inputs": {"filename_prefix": f"SCENE_{idx+1:03d}_KF", "images": ["7", 0]}}
            }
            out1 = await run_graph(session, flux_wf)
            im = next(v["images"][0] for v in out1.values() if "images" in v)
            kf_path = OUT_DIR / f"scene_{idx+1:03d}.png"
            async with session.get(f"{COMFY_HTTP}/view", params={"filename": im["filename"], "subfolder": im.get("subfolder", ""), "type": "output"}) as r:
                kf_path.write_bytes(await r.read())
            shutil.copy2(kf_path, IN_DIR / kf_path.name)
            # 2. Оживление сцены в 81-кадровое видео (Wan 2.1 I2V 14B Q4_K_M + Lightx2v 6 шагов)
            print(f"🎥 [СЦЕНА {idx+1}/{TOTAL_SCENES}] Анимация видеопотока (Wan 14B + Lightx2v)...")
            await free_vram(session)
            wan_wf = {
                "1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": "wan2.1-i2v-14b-480p-Q4_K_M.gguf"}},
                "2": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["1", 0], "lora_name": "Lightx2v\\lightx2v_T2V_14B_cfg_step_distill_v2_lora_rank64_bf16.safetensors", "strength_model": 1.0}},
                "3": {"class_type": "CLIPLoader", "inputs": {"clip_name": "umt5_xxl_fp8_e4m3fn_scaled.safetensors", "type": "wan"}},
                "4": {"class_type": "VAELoader", "inputs": {"vae_name": "wan_2.1_vae.safetensors"}},
                "5": {"class_type": "CLIPVisionLoader", "inputs": {"clip_name": "clip_vision_h.safetensors"}},
                "6": {"class_type": "LoadImage", "inputs": {"image": kf_path.name}},
                "7": {"class_type": "CLIPVisionEncode", "inputs": {"clip_vision": ["5", 0], "image": ["6", 0], "crop": "center"}},
                "8": {"class_type": "CLIPTextEncode", "inputs": {"text": vid_prompt, "clip": ["3", 0]}},
                "9": {"class_type": "CLIPTextEncode", "inputs": {"text": "blurry, low quality, distorted, static, watermark, deformed", "clip": ["3", 0]}},
                "10": {"class_type": "WanImageToVideo", "inputs": {
                    "positive": ["8", 0], "negative": ["9", 0], "vae": ["4", 0], "clip_vision_output": ["7", 0], "start_image": ["6", 0],
                    "width": 832, "height": 480, "length": 81, "batch_size": 1
                }},
                "11": {"class_type": "KSampler", "inputs": {
                    "seed": random.randint(1, 2**31), "steps": 6, "cfg": 1.0, "sampler_name": "uni_pc",
                    "scheduler": "simple", "denoise": 1.0, "model": ["2", 0], "positive": ["10", 0], "negative": ["10", 1], "latent_image": ["10", 2]
                }},
                "12": {"class_type": "VAEDecode", "inputs": {"samples": ["11", 0], "vae": ["4", 0]}},
                "13": {"class_type": "VHS_VideoCombine", "inputs": {
                    "images": ["12", 0], "frame_rate": 24, "loop_count": 0, "filename_prefix": f"SCENE_{idx+1:03d}_VID",
                    "format": "video/h264-mp4", "pix_fmt": "yuv420p", "crf": 17, "save_metadata": True, "pingpong": False, "save_output": True
                }}
            }
            out2 = await run_graph(session, wan_wf)
            vd = next(v["gifs"][0] for v in out2.values() if "gifs" in v)
            clip_mp4 = OUT_DIR / f"clip_{idx+1:03d}.mp4"
            async with session.get(f"{COMFY_HTTP}/view", params={"filename": vd["filename"], "subfolder": vd.get("subfolder", ""), "type": "output"}) as r:
                clip_mp4.write_bytes(await r.read())
            clip_files.append(clip_mp4)
            print(f"✅ Сцена {idx+1} сохранена: {clip_mp4.name}")
    # 3. Бесшовная склейка всех сцен в единый фильм через FFmpeg
    list_txt = OUT_DIR / "concat_list.txt"
    list_txt.write_text("\n".join([f"file '{c.as_posix()}'" for c in clip_files]), encoding="utf-8")
    final_movie = OUT_DIR / f"EMPIRE_GAME_TRAILER_2027_{uuid.uuid4().hex[:4]}.mp4"
    subprocess.run([str(FFMPEG), "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(list_txt), "-c", "copy", str(final_movie)], check=True)
    print(f"\n🏆 ФИЛЬМ СОБРАН: {final_movie}")
    if ADB.exists():
        subprocess.run([str(ADB), "shell", "mkdir -p /sdcard/Download/AI_Studio_2026"], capture_output=True)
        subprocess.run([str(ADB), "push", str(final_movie), f"/sdcard/Download/AI_Studio_2026/{final_movie.name}"], capture_output=True)
        print(f"📱 Доставлено на S24 FE: /sdcard/Download/AI_Studio_2026/{final_movie.name}")
if __name__ == "__main__":
    asyncio.run(produce_trailer())

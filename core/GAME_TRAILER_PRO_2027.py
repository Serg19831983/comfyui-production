import asyncio, gc, json, random, shutil, subprocess, uuid
from pathlib import Path
import aiohttp, torch
COMFY_HTTP = "http://127.0.0.1:8188"
COMFY_WS = "ws://127.0.0.1:8188/ws"
IN_DIR = Path(r"C:\AI_Project\ComfyUI\input")
OUT_DIR = Path(r"C:\AI_Project\comfyui-production\output\TRAILER_PRO_2027")
FFMPEG = Path(r"C:\AI_Project\bin\ffmpeg.exe")
ADB = Path(r"C:\AI_Project\bin\adb.exe")
OUT_DIR.mkdir(parents=True, exist_ok=True)
TOTAL_SCENES = 4
SCENES = [
    ("Cinematic AAA game trailer 2027, Unreal Engine 5.6 path tracing, futuristic cyberpunk supercar drifting on wet neon Tokyo highway at night, volumetric rain, sharp reflections on asphalt, ARRI Alexa 65, 35mm anamorphic lens, f/1.4, 8k",
     "camera tracking low and fast behind drifting hypercar, water spraying from tires, neon lights reflecting sharply, smooth cinematic motion"),
    ("Close-up portrait of a cybernetic warrior in sleek black carbon-titanium armor on a rainy skyscraper rooftop, glowing cyan eyes behind visor, sparks flying in wind, dramatic rim lighting, photorealistic 8k",
     "warrior slowly turning head toward camera, rain drops falling, glowing visor pulsing, subtle camera push-in"),
    ("Colossal futuristic combat mech walking through smoky sci-fi ruins at night, glowing red plasma reactor in chest, volumetric god rays, debris floating, IMAX cinema scale, ultra-detailed",
     "giant mech taking heavy step forward, smoke billowing, glowing core pulsing, steady cinematic camera"),
    ("Futuristic stealth jet flying supersonic through glowing canyon clouds at sunset, golden hour volumetric light, shockwave vapor cone, hyper-realistic 8k CGI",
     "fighter jet banking smoothly through golden clouds, camera following closely, dynamic high-speed flight")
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
                    print(f"\r   [RTX 3060] Шаг {d['value']}/{d['max']}", end="", flush=True)
                elif ev.get("type") == "execution_error":
                    raise RuntimeError(f"\n[ERROR] {ev['data'].get('exception_message')}")
                elif ev.get("type") == "executing" and ev["data"].get("node") is None:
                    print("")
                    break
    async with session.get(f"{COMFY_HTTP}/history/{pid}") as h:
        return (await h.json()).get(pid, {}).get("outputs", {})

async def main():
    subprocess.run([r"C:\AI_Project\ComfyUI\venv_prod\Scripts\python.exe", r"C:\AI_Project\vram_and_audit.py"])
    hd_clips = []
    async with aiohttp.ClientSession() as session:
        for i in range(TOTAL_SCENES):
            img_p, vid_p = SCENES[i % len(SCENES)]
            print(f"\n🎬 [СЦЕНА {i+1}/{TOTAL_SCENES}] 1. Рендер эталонного 8K-кадра (Flux.1 Dev, 24 шага)...")
            await free_vram(session)
            flux_wf = {
                "1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": "flux1-dev-Q4_K_S.gguf"}},
                "2": {"class_type": "DualCLIPLoader", "inputs": {"clip_name1": "t5xxl_fp8_e4m3fn.safetensors", "clip_name2": "clip_l.safetensors", "type": "flux"}},
                "3": {"class_type": "VAELoader", "inputs": {"vae_name": "ae.safetensors"}},
                "4": {"class_type": "CLIPTextEncode", "inputs": {"text": img_p, "clip": ["2", 0]}},
                "5": {"class_type": "EmptySD3LatentImage", "inputs": {"width": 1280, "height": 720, "batch_size": 1}},
                "6": {"class_type": "KSampler", "inputs": {
                    "seed": random.randint(1, 2**31), "steps": 24, "cfg": 1.0, "sampler_name": "euler",
                    "scheduler": "simple", "denoise": 1.0, "model": ["1", 0], "positive": ["4", 0], "negative": ["4", 0], "latent_image": ["5", 0]
                }},
                "7": {"class_type": "VAEDecode", "inputs": {"samples": ["6", 0], "vae": ["3", 0]}},
                "8": {"class_type": "SaveImage", "inputs": {"filename_prefix": f"PRO_SCENE_{i+1:02d}_KF", "images": ["7", 0]}}
            }
            out1 = await run_graph(session, flux_wf)
            im = next(v["images"][0] for v in out1.values() if "images" in v)
            kf = OUT_DIR / f"kf_{i+1:02d}.png"
            async with session.get(f"{COMFY_HTTP}/view", params={"filename": im["filename"], "subfolder": im.get("subfolder", ""), "type": "output"}) as r:
                kf.write_bytes(await r.read())
            shutil.copy2(kf, IN_DIR / kf.name)
            print(f"🎥 [СЦЕНА {i+1}/{TOTAL_SCENES}] 2. Анимация Wan 14B (ModelSamplingSD3 shift=5.0, Euler 10 шагов)...")
            await free_vram(session)
            wan_wf = {
                "1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": "wan2.1-i2v-14b-480p-Q4_K_M.gguf"}},
                "2": {"class_type": "LoraLoaderModelOnly", "inputs": {
                    "model": ["1", 0],
                    "lora_name": "Lightx2v\\lightx2v_T2V_14B_cfg_step_distill_v2_lora_rank64_bf16.safetensors",
                    "strength_model": 0.65
                }},
                "14": {"class_type": "wanBlockSwap", "inputs": {"model": ["1", 0], "offload_txt_emb": False, "offload_img_emb": False, "blocks_to_swap": 10}},
                "3": {"class_type": "CLIPLoader", "inputs": {"clip_name": "umt5_xxl_fp8_e4m3fn_scaled.safetensors", "type": "wan"}},
                "4": {"class_type": "VAELoader", "inputs": {"vae_name": "wan_2.1_vae.safetensors"}},
                "5": {"class_type": "CLIPVisionLoader", "inputs": {"clip_name": "clip_vision_h.safetensors"}},
                "6": {"class_type": "LoadImage", "inputs": {"image": kf.name}},
                "7": {"class_type": "CLIPVisionEncode", "inputs": {"clip_vision": ["5", 0], "image": ["6", 0], "crop": "center"}},
                "8": {"class_type": "CLIPTextEncode", "inputs": {"text": vid_p, "clip": ["3", 0]}},
                "9": {"class_type": "CLIPTextEncode", "inputs": {"text": "blurry, smeared, low quality, distorted, static, watermark, artifacts, jitter", "clip": ["3", 0]}},
                "10": {"class_type": "WanImageToVideo", "inputs": {
                    "positive": ["8", 0], "negative": ["9", 0], "vae": ["4", 0], "clip_vision_output": ["7", 0], "start_image": ["6", 0],
                    "width": 832, "height": 480, "length": 81, "batch_size": 1
                }},
                "11": {"class_type": "KSampler", "inputs": {
                    "seed": random.randint(1, 2**31), "steps": 14, "cfg": 5.0, "sampler_name": "euler",
                    "scheduler": "simple", "denoise": 1.0, "model": ["14", 0], "positive": ["10", 0], "negative": ["10", 1], "latent_image": ["10", 2]
                }},
                "12": {"class_type": "VAEDecode", "inputs": {"samples": ["11", 0], "vae": ["4", 0]}},
                "13": {"class_type": "VHS_VideoCombine", "inputs": {
                    "images": ["12", 0], "frame_rate": 24, "loop_count": 0, "filename_prefix": f"PRO_SCENE_{i+1:02d}_RAW",
                    "format": "video/h264-mp4", "pix_fmt": "yuv420p", "crf": 14, "save_metadata": True, "pingpong": False, "save_output": True
                }}
            }
            out2 = await run_graph(session, wan_wf)
            vd = next(v["gifs"][0] for v in out2.values() if "gifs" in v)
            raw_mp4 = OUT_DIR / f"raw_{i+1:02d}.mp4"
            async with session.get(f"{COMFY_HTTP}/view", params={"filename": vd["filename"], "subfolder": vd.get("subfolder", ""), "type": "output"}) as r:
                raw_mp4.write_bytes(await r.read())
            hd_mp4 = OUT_DIR / f"hd60_{i+1:02d}.mp4"
            ff_cmd = [
                str(FFMPEG), "-y", "-hide_banner", "-loglevel", "error", "-i", str(raw_mp4),
                "-vf", "scale=1280:720:flags=lanczos,unsharp=5:5:0.8:3:3:0.4,fps=60",
                "-c:v", "libx264", "-preset", "medium", "-crf", "15", "-threads", "16", "-pix_fmt", "yuv420p", str(hd_mp4)
            ]
            subprocess.run(ff_cmd, check=True)
            hd_clips.append(hd_mp4)
            print(f"✨ Сцена {i+1} улучшена до 1280x720 60FPS: {hd_mp4.name}")
    list_txt = OUT_DIR / "concat.txt"
    list_txt.write_text("\n".join([f"file '{c.as_posix()}'" for c in hd_clips]), encoding="utf-8")
    final_mp4 = OUT_DIR / f"EMPIRE_PRO_TRAILER_720P60_{uuid.uuid4().hex[:4]}.mp4"
    subprocess.run([str(FFMPEG), "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(list_txt), "-c", "copy", str(final_mp4)], check=True)
    print(f"\n🏆 ГОТОВЫЙ HD 60FPS ТРЕЙЛЕР: {final_mp4}")
    if ADB.exists():
        subprocess.run([str(ADB), "shell", "mkdir -p /sdcard/Download/AI_Studio_2026"], capture_output=True)
        subprocess.run([str(ADB), "push", str(final_mp4), f"/sdcard/Download/AI_Studio_2026/{final_mp4.name}"], capture_output=True)
        print(f"📱 Отправлено на S24 FE: /sdcard/Download/AI_Studio_2026/{final_mp4.name}")
if __name__ == "__main__":
    asyncio.run(main())
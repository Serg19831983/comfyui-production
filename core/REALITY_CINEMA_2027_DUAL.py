import asyncio, gc, json, random, shutil, subprocess, uuid
from pathlib import Path
import aiohttp, torch
COMFY_HTTP = "http://127.0.0.1:8188"
COMFY_WS = "ws://127.0.0.1:8188/ws"
IN_DIR = Path(r"C:\AI_Project\ComfyUI\input")
OUT_DIR = Path(r"C:\AI_Project\comfyui-production\output\REALITY_2027")
FFMPEG = Path(r"C:\AI_Project\bin\ffmpeg.exe")
ADB = Path(r"C:\AI_Project\bin\adb.exe")
PHONES = ["R5CY22GQ2RW", "2B151FDH300HS8"]
OUT_DIR.mkdir(parents=True, exist_ok=True)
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
async def run_wf(session: aiohttp.ClientSession, wf: dict) -> dict:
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
                    print(f"\r   [RTX 3060 CUDA] Шаг {d['value']}/{d['max']}", end="", flush=True)
                elif ev.get("type") == "execution_error":
                    raise RuntimeError(f"\n[ERROR] {ev['data'].get('exception_message')}")
                elif ev.get("type") == "executing" and ev["data"].get("node") is None:
                    print("")
                    break
    async with session.get(f"{COMFY_HTTP}/history/{pid}") as h:
        return (await h.json()).get(pid, {}).get("outputs", {})
async def main():
    subprocess.run([r"C:\AI_Project\ComfyUI\venv_prod\Scripts\python.exe", r"C:\AI_Project\vram_and_audit.py"])
    # Максимально реалистичный кинематографический промпт (без пластика и CGI-мультяшности)
    photo_prompt = (
        "RAW candid cinema still, shot on ARRI Alexa LF, 50mm Panavision Primo lens f/1.4, "
        "a woman in a tailored dark leather trench coat walking along a wet European cobblestone street during golden hour sunset after rain, "
        "natural skin texture with pores and fine details, wind blowing strands of hair, warm sunlight reflecting in puddles and glass shopfronts, "
        "shallow depth of field, natural film grain, true-to-life color grading, 8k photorealistic"
    )
    motion_prompt = (
        "natural realistic walking motion toward camera, hair and coat moving gently in the breeze, "
        "subtle natural head turn and blink, sunlight shimmering on wet cobblestones, smooth steadycam cinema shot"
    )
    async with aiohttp.ClientSession() as session:
        print("\n📸 [ЭТАП 1/3] Генерация фотореалистичного RAW-кадра (Flux.1 Dev Q4_K_S, 28 шагов)...")
        await free_vram(session)
        flux_wf = {
            "1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": "flux1-dev-Q4_K_S.gguf"}},
            "2": {"class_type": "DualCLIPLoader", "inputs": {"clip_name1": "t5xxl_fp8_e4m3fn.safetensors", "clip_name2": "clip_l.safetensors", "type": "flux"}},
            "3": {"class_type": "VAELoader", "inputs": {"vae_name": "ae.safetensors"}},
            "4": {"class_type": "CLIPTextEncode", "inputs": {"text": photo_prompt, "clip": ["2", 0]}},
            "5": {"class_type": "EmptySD3LatentImage", "inputs": {"width": 1280, "height": 720, "batch_size": 1}},
            "6": {"class_type": "KSampler", "inputs": {
                "seed": random.randint(1, 2**31), "steps": 28, "cfg": 1.0, "sampler_name": "euler",
                "scheduler": "simple", "denoise": 1.0, "model": ["1", 0], "positive": ["4", 0], "negative": ["4", 0], "latent_image": ["5", 0]
            }},
            "7": {"class_type": "VAEDecode", "inputs": {"samples": ["6", 0], "vae": ["3", 0]}},
            "8": {"class_type": "SaveImage", "inputs": {"filename_prefix": "REALITY_2027_RAW", "images": ["7", 0]}}
        }
        out1 = await run_wf(session, flux_wf)
        im = next(v["images"][0] for v in out1.values() if "images" in v)
        kf = OUT_DIR / f"reality_kf_{uuid.uuid4().hex[:6]}.png"
        async with session.get(f"{COMFY_HTTP}/view", params={"filename": im["filename"], "subfolder": im.get("subfolder", ""), "type": "output"}) as r:
            kf.write_bytes(await r.read())
        shutil.copy2(kf, IN_DIR / kf.name)
        print("🎥 [ЭТАП 2/3] Оживление на флагманском Wan 2.2 I2V A14B (Q6_K HighNoise -> LowNoise, 16 шагов)...")
        await free_vram(session)
        wan22_wf = {
            "1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": "HighNoise\\Wan2.2-I2V-A14B-HighNoise-Q6_K.gguf"}},
            "2": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": "LowNoise\\Wan2.2-I2V-A14B-LowNoise-Q6_K.gguf"}},
            "14": {"class_type": "wanBlockSwap", "inputs": {"model": ["1", 0], "offload_txt_emb": False, "offload_img_emb": False, "blocks_to_swap": 10}},
            "15": {"class_type": "wanBlockSwap", "inputs": {"model": ["2", 0], "offload_txt_emb": False, "offload_img_emb": False, "blocks_to_swap": 10}},
            "3": {"class_type": "CLIPLoader", "inputs": {"clip_name": "umt5_xxl_fp8_e4m3fn_scaled.safetensors", "type": "wan"}},
            "4": {"class_type": "VAELoader", "inputs": {"vae_name": "wan_2.1_vae.safetensors"}},
            "5": {"class_type": "CLIPVisionLoader", "inputs": {"clip_name": "clip_vision_h.safetensors"}},
            "6": {"class_type": "LoadImage", "inputs": {"image": kf.name}},
            "7": {"class_type": "CLIPVisionEncode", "inputs": {"clip_vision": ["5", 0], "image": ["6", 0], "crop": "center"}},
            "8": {"class_type": "CLIPTextEncode", "inputs": {"text": motion_prompt, "clip": ["3", 0]}},
            "9": {"class_type": "CLIPTextEncode", "inputs": {"text": "CGI, 3d render, plastic skin, blurry, distorted face, warped hands, low resolution, flicker, jitter, oversaturated", "clip": ["3", 0]}},
            "10": {"class_type": "WanImageToVideo", "inputs": {
                "positive": ["8", 0], "negative": ["9", 0], "vae": ["4", 0], "clip_vision_output": ["7", 0], "start_image": ["6", 0],
                "width": 832, "height": 480, "length": 81, "batch_size": 1
            }},
            "11": {"class_type": "KSamplerAdvanced", "inputs": {
                "add_noise": "enable", "noise_seed": random.randint(1, 2**31), "steps": 16, "cfg": 5.0,
                "sampler_name": "euler", "scheduler": "simple", "start_at_step": 0, "end_at_step": 8,
                "return_with_leftover_noise": "enable", "model": ["14", 0], "positive": ["10", 0], "negative": ["10", 1], "latent_image": ["10", 2]
            }},
            "16": {"class_type": "KSamplerAdvanced", "inputs": {
                "add_noise": "disable", "noise_seed": 0, "steps": 16, "cfg": 5.0,
                "sampler_name": "euler", "scheduler": "simple", "start_at_step": 8, "end_at_step": 10000,
                "return_with_leftover_noise": "disable", "model": ["15", 0], "positive": ["10", 0], "negative": ["10", 1], "latent_image": ["11", 0]
            }},
            "12": {"class_type": "VAEDecode", "inputs": {"samples": ["16", 0], "vae": ["4", 0]}},
            "13": {"class_type": "VHS_VideoCombine", "inputs": {
                "images": ["12", 0], "frame_rate": 24, "loop_count": 0, "filename_prefix": "REALITY_WAN22_RAW",
                "format": "video/h264-mp4", "pix_fmt": "yuv420p", "crf": 14, "save_metadata": True, "pingpong": False, "save_output": True
            }}
        }
        out2 = await run_wf(session, wan22_wf)
        vd = next(v["gifs"][0] for v in out2.values() if "gifs" in v)
        raw_mp4 = OUT_DIR / f"wan22_raw_{uuid.uuid4().hex[:6]}.mp4"
        async with session.get(f"{COMFY_HTTP}/view", params={"filename": vd["filename"], "subfolder": vd.get("subfolder", ""), "type": "output"}) as r:
            raw_mp4.write_bytes(await r.read())
        print("✨ [ЭТАП 3/3] Кино-мастеринг 1280x720 HD 60FPS + доставка на S24 FE и Pixel 7 Pro...")
        final_mp4 = OUT_DIR / f"EMPIRE_REALITY_720P60_{uuid.uuid4().hex[:4]}.mp4"
        subprocess.run([
            str(FFMPEG), "-y", "-hide_banner", "-loglevel", "error", "-i", str(raw_mp4),
            "-vf", "scale=1280:720:flags=lanczos,unsharp=5:5:0.75:3:3:0.35,minterpolate=fps=60:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1",
            "-c:v", "libx264", "-preset", "medium", "-crf", "15", "-threads", "16", "-pix_fmt", "yuv420p", str(final_mp4)
        ], check=True)
        print(f"🏆 ГОТОВО: {final_mp4}")
        for serial in PHONES:
            subprocess.run([str(ADB), "-s", serial, "shell", "mkdir -p /sdcard/Download/AI_Studio_2026"], capture_output=True)
            res = subprocess.run([str(ADB), "-s", serial, "push", str(final_mp4), f"/sdcard/Download/AI_Studio_2026/{final_mp4.name}"], capture_output=True)
            if res.returncode == 0:
                print(f"📱 Доставлено на {serial}: /sdcard/Download/AI_Studio_2026/{final_mp4.name}")
if __name__ == "__main__":
    asyncio.run(main())
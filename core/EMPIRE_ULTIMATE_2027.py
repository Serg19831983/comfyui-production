import asyncio, json, random, subprocess, uuid
from pathlib import Path
import aiohttp
COMFY_HTTP = "http://127.0.0.1:8188"
COMFY_WS = "ws://127.0.0.1:8188/ws"
OUT_DIR = Path(r"C:\AI_Project\comfyui-production\output")
ADB = Path(r"C:\AI_Project\bin\adb.exe")
OUT_DIR.mkdir(parents=True, exist_ok=True)
async def generate_master_frame(prompt_text: str):
    # 1. Выгружаем sabrina-2027 (keep_alive=0) и чистим 12 ГБ VRAM
    subprocess.run([r"C:\AI_Project\ComfyUI\venv_prod\Scripts\python.exe", r"C:\AI_Project\vram_and_audit.py"], check=True)
    # 2. Точный граф под твои реальные файлы в C:\AI_Models
    wf = {
        "1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": "flux1-dev-Q4_K_S.gguf"}},
        "2": {"class_type": "DualCLIPLoader", "inputs": {"clip_name1": "t5xxl_fp8_e4m3fn.safetensors", "clip_name2": "clip_l.safetensors", "type": "flux"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "ae.safetensors"}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt_text, "clip": ["2", 0]}},
        "5": {"class_type": "EmptySD3LatentImage", "inputs": {"width": 1280, "height": 720, "batch_size": 1}},
        "6": {"class_type": "KSampler", "inputs": {
            "seed": random.randint(1, 2**31), "steps": 22, "cfg": 1.0,
            "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0,
            "model": ["1", 0], "positive": ["4", 0], "negative": ["4", 0], "latent_image": ["5", 0]
        }},
        "7": {"class_type": "VAEDecode", "inputs": {"samples": ["6", 0], "vae": ["3", 0]}},
        "8": {"class_type": "SaveImage", "inputs": {"filename_prefix": "EMPIRE_2027_MASTER", "images": ["7", 0]}}
    }
    cid = str(uuid.uuid4())
    async with aiohttp.ClientSession() as session:
        async with session.ws_connect(f"{COMFY_WS}?clientId={cid}", heartbeat=30) as ws:
            async with session.post(f"{COMFY_HTTP}/prompt", json={"prompt": wf, "client_id": cid}) as r:
                if r.status != 200:
                    raise RuntimeError(f"ComfyUI HTTP {r.status}: {await r.text()}")
                pid = (await r.json())["prompt_id"]
                print(f"[RTX 3060 RENDER] Flux.1 Dev Q4_K_S запущен (ID: {pid})")
            async for msg in ws:
                if msg.type == aiohttp.WSMsgType.TEXT:
                    ev = json.loads(msg.data)
                    if ev.get("data", {}).get("prompt_id") != pid:
                        continue
                    if ev.get("type") == "progress":
                        d = ev["data"]
                        print(f"\r[PROGRESS] Шаг {d['value']} / {d['max']}", end="", flush=True)
                    elif ev.get("type") == "execution_error":
                        raise RuntimeError(f"\n[ERROR] {ev['data'].get('exception_message')}")
                    elif ev.get("type") == "executing" and ev["data"].get("node") is None:
                        print("\n[DONE] Кадр готов!")
                        break
        async with session.get(f"{COMFY_HTTP}/history/{pid}") as h:
            outs = (await h.json()).get(pid, {}).get("outputs", {})
            img_info = next(v["images"][0] for v in outs.values() if "images" in v)
        local_png = OUT_DIR / f"EMPIRE_2027_{uuid.uuid4().hex[:6]}.png"
        async with session.get(f"{COMFY_HTTP}/view", params={"filename": img_info["filename"], "subfolder": img_info.get("subfolder", ""), "type": "output"}) as r:
            local_png.write_bytes(await r.read())
        print(f"[SAVED] {local_png}")
        if ADB.exists():
            subprocess.run([str(ADB), "shell", "mkdir -p /sdcard/Download/AI_Studio_2026"], capture_output=True)
            subprocess.run([str(ADB), "push", str(local_png), f"/sdcard/Download/AI_Studio_2026/{local_png.name}"], capture_output=True)
            print(f"[S24 FE DELIVERY] Отправлено в телефон: /sdcard/Download/AI_Studio_2026/{local_png.name}")
if __name__ == "__main__":
    prompt = "Ultra-realistic cinematic film still 8k, futuristic cyberpunk supercar drifting on wet neon street at night, volumetric rain, raytraced reflections on asphalt, dramatic rim light, shot on ARRI Alexa 65, 35mm anamorphic lens, f/1.4, hyper-detailed"
    asyncio.run(generate_master_frame(prompt))

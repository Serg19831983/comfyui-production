import asyncio, json, random, shutil, subprocess, urllib.request, uuid
from pathlib import Path
import aiohttp
COMFY_HTTP = "http://127.0.0.1:8188"
COMFY_WS = "ws://127.0.0.1:8188/ws"
IN_DIR = Path(r"C:\AI_Project\ComfyUI\input")
OUT_DIR = Path(r"C:\AI_Project\comfyui-production\output")
ADB = Path(r"C:\AI_Project\bin\adb.exe")
OUT_DIR.mkdir(parents=True, exist_ok=True)
def get_models():
    with urllib.request.urlopen(f"{COMFY_HTTP}/object_info", timeout=10) as r:
        info = json.loads(r.read().decode())
    unets = info.get("UNETLoader", {}).get("input", {}).get("required", {}).get("unet_name", [[]])[0]
    ggufs = info.get("UnetLoaderGGUF", {}).get("input", {}).get("required", {}).get("unet_name", [[]])[0]
    vaes = info.get("VAELoader", {}).get("input", {}).get("required", {}).get("vae_name", [[]])[0]
    clips = info.get("DualCLIPLoader", {}).get("input", {}).get("required", {}).get("clip_name1", [[]])[0]
    return {"unet": unets, "gguf": ggufs, "vae": vaes, "clip": clips}
async def run_prompt(session: aiohttp.ClientSession, wf: dict) -> dict:
    cid = str(uuid.uuid4())
    async with session.ws_connect(f"{COMFY_WS}?clientId={cid}", heartbeat=30) as ws:
        async with session.post(f"{COMFY_HTTP}/prompt", json={"prompt": wf, "client_id": cid}) as r:
            if r.status != 200:
                raise RuntimeError(f"ComfyUI Error {r.status}: {await r.text()}")
            pid = (await r.json())["prompt_id"]
            print(f"[RENDER 2027] Задача запущена на RTX 3060 (ID: {pid})...")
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
                    print("\n[DONE] Рендер завершён!")
                    break
    async with session.get(f"{COMFY_HTTP}/history/{pid}") as h:
        return (await h.json()).get(pid, {}).get("outputs", {})
async def main():
    # 1. Вызов жесткой гигиены памяти перед стартом
    subprocess.run([r"C:\AI_Project\ComfyUI\venv_prod\Scripts\python.exe", r"C:\AI_Project\vram_and_audit.py"])
    models = get_models()
    print("[MODELS FOUND]", {k: v[:2] for k, v in models.items() if v})
    # Автовыбор лучшего доступного чекпоинта/UNET для ключевого кадра (Flux / SDXL)
    all_unets = models["gguf"] + models["unet"]
    flux_model = next((m for m in all_unets if "flux" in m.lower()), all_unets[0] if all_unets else "")
    flux_vae = next((v for v in models["vae"] if "ae" in v.lower() or "flux" in v.lower()), models["vae"][0] if models["vae"] else "")
    t5 = next((c for c in models["clip"] if "t5" in c.lower()), models["clip"][0] if models["clip"] else "")
    clip_l = next((c for c in models["clip"] if "clip_l" in c.lower()), models["clip"][-1] if models["clip"] else "")
    if not flux_model:
        raise RuntimeError("В C:\\AI_Models не найдены модели UNET/GGUF. Запусти ComfyUI через COMFY_SAGE_TURBO.bat!")
    use_gguf = flux_model in models["gguf"]
    loader_type = "UnetLoaderGGUF" if use_gguf else "UNETLoader"
    loader_inputs = {"unet_name": flux_model} if use_gguf else {"unet_name": flux_model, "weight_dtype": "fp8_e4m3fn"}
    prompt_text = (
        "Cinematic ultra-realistic 8k film still, futuristic cyberpunk luxury supercar drifting on wet neon street at night, "
        "volumetric rain, raytraced reflections on asphalt, dramatic rim lighting, shot on ARRI Alexa 65, 35mm anamorphic lens, f/1.4, hyper-detailed"
    )
    flux_wf = {
        "1": {"class_type": loader_type, "inputs": loader_inputs},
        "2": {"class_type": "DualCLIPLoader", "inputs": {"clip_name1": t5, "clip_name2": clip_l, "type": "flux"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": flux_vae}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt_text, "clip": ["2", 0]}},
        "5": {"class_type": "EmptySD3LatentImage", "inputs": {"width": 1280, "height": 720, "batch_size": 1}},
        "6": {"class_type": "KSampler", "inputs": {
            "seed": random.randint(1, 2**31), "steps": 20, "cfg": 1.0, "sampler_name": "euler",
            "scheduler": "simple", "denoise": 1.0, "model": ["1", 0], "positive": ["4", 0], "negative": ["4", 0], "latent_image": ["5", 0]
        }},
        "7": {"class_type": "VAEDecode", "inputs": {"samples": ["6", 0], "vae": ["3", 0]}},
        "8": {"class_type": "SaveImage", "inputs": {"filename_prefix": "EMPIRE_2027_KEYFRAME", "images": ["7", 0]}}
    }
    async with aiohttp.ClientSession() as session:
        outs = await run_prompt(session, flux_wf)
        img_info = next(v["images"][0] for v in outs.values() if "images" in v)
        out_png = OUT_DIR / f"EMPIRE_2027_{uuid.uuid4().hex[:6]}.png"
        async with session.get(f"{COMFY_HTTP}/view", params={"filename": img_info["filename"], "subfolder": img_info.get("subfolder", ""), "type": "output"}) as r:
            out_png.write_bytes(await r.read())
        print(f"[SAVED] Эталонный кадр 1280x720: {out_png}")
        if ADB.exists():
            subprocess.run([str(ADB), "shell", "mkdir -p /sdcard/Download/AI_Studio_2026"], capture_output=True)
            subprocess.run([str(ADB), "push", str(out_png), f"/sdcard/Download/AI_Studio_2026/{out_png.name}"], capture_output=True)
            print(f"[S24 FE] Доставлено в телефон: /sdcard/Download/AI_Studio_2026/{out_png.name}")
if __name__ == "__main__":
    asyncio.run(main())

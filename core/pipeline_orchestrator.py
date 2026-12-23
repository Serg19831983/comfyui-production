import asyncio, hashlib, json, shutil, subprocess, uuid
from pathlib import Path
from typing import Any, Dict, Optional
import aiohttp, torch
COMFY_HTTP, COMFY_WS, OLLAMA_HTTP = "http://127.0.0.1:8188", "ws://127.0.0.1:8188/ws", "http://127.0.0.1:11434"
IN_DIR, OUT_DIR = Path(r"C:\AI_Project\ComfyUI\input"), Path(r"C:\AI_Project\comfyui-production\output")
FFPROBE, ADB = Path(r"C:\AI_Project\bin\ffprobe.exe"), Path(r"C:\AI_Project\bin\adb.exe")
OUT_DIR.mkdir(parents=True, exist_ok=True)
class MemoryBarrier:
    @staticmethod
    def free_gb() -> float:
        return (torch.cuda.mem_get_info()[0] / (1024**3)) if torch.cuda.is_available() else 0.0
    @classmethod
    async def purge(cls, s: aiohttp.ClientSession, min_gb: float = 10.0) -> float:
        try:
            async with s.post(f"{COMFY_HTTP}/free", json={"unload_models": True, "free_memory": True}, timeout=8) as r: await r.read()
        except Exception: pass
        try:
            async with s.get(f"{OLLAMA_HTTP}/api/ps", timeout=4) as r:
                if r.status == 200:
                    for m in (await r.json()).get("models", []):
                        if m.get("name"):
                            async with s.post(f"{OLLAMA_HTTP}/api/generate", json={"model": m["name"], "keep_alive": 0}, timeout=8) as r2: await r2.read()
        except Exception: pass
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
            torch.cuda.ipc_collect()
        await asyncio.sleep(0.5)
        gb = cls.free_gb()
        print(f"[VRAM BARRIER] Свободно: {gb:.2f} ГБ (Порог >= {min_gb:.2f} ГБ)")
        if gb < min_gb: raise RuntimeError(f"Мало VRAM: {gb:.2f} ГБ")
        return gb
class EmpireOrchestrator:
    async def run_wf(self, s: aiohttp.ClientSession, wf: Dict[str, Any]) -> Dict[str, Any]:
        cid = str(uuid.uuid4())
        async with s.ws_connect(f"{COMFY_WS}?clientId={cid}", heartbeat=30) as ws:
            async with s.post(f"{COMFY_HTTP}/prompt", json={"prompt": wf, "client_id": cid}) as r:
                pid = (await r.json())["prompt_id"]
            async for msg in ws:
                if msg.type == aiohttp.WSMsgType.TEXT:
                    ev = json.loads(msg.data)
                    ed = ev.get("data", {})
                    if ed.get("prompt_id") != pid: continue
                    if ev.get("type") == "execution_error":
                        err = ed.get("exception_message", "Error")
                        raise torch.cuda.OutOfMemoryError(err) if "out of memory" in err.lower() else RuntimeError(err)
                    if ev.get("type") == "executing" and ed.get("node") is None: break
        async with s.get(f"{COMFY_HTTP}/history/{pid}") as h:
            return (await h.json()).get(pid, {}).get("outputs", {})
    async def cascade(self, flux_wf: Dict[str, Any], wan_wf: Dict[str, Any], post_wf: Optional[Dict[str, Any]] = None) -> Path:
        async with aiohttp.ClientSession() as s:
            await MemoryBarrier.purge(s, 8.0)
            o1 = await self.run_wf(s, flux_wf)
            im = next(v["images"][0] for v in o1.values() if "images" in v)
            kf = OUT_DIR / f"kf_{uuid.uuid4().hex[:6]}.png"
            async with s.get(f"{COMFY_HTTP}/view", params={"filename": im["filename"], "subfolder": im.get("subfolder", ""), "type": "output"}) as r:
                kf.write_bytes(await r.read())
            shutil.copy2(kf, IN_DIR / kf.name)
            swap, o2 = 10, {}
            for _ in range(2):
                try:
                    await MemoryBarrier.purge(s, 10.0)
                    w = json.loads(json.dumps(wan_wf))
                    for n in w.values():
                        inp = n.get("inputs", {})
                        for k in ("blocks_to_swap", "wanBlockSwap", "block_swap"):
                            if k in inp: inp[k] = swap
                        if n.get("class_type") == "LoadImage": inp["image"] = kf.name
                    o2 = await self.run_wf(s, w)
                    break
                except torch.cuda.OutOfMemoryError:
                    swap = 14
            vd = next(v["gifs"][0] for v in o2.values() if "gifs" in v)
            mp4 = OUT_DIR / f"EMPIRE_{uuid.uuid4().hex[:6]}.mp4"
            async with s.get(f"{COMFY_HTTP}/view", params={"filename": vd["filename"], "subfolder": vd.get("subfolder", ""), "type": "output"}) as r:
                mp4.write_bytes(await r.read())
            if ADB.exists():
                subprocess.run([str(ADB), "shell", "mkdir -p /sdcard/Download/AI_Studio_2026"], capture_output=True)
                subprocess.run([str(ADB), "push", str(mp4), f"/sdcard/Download/AI_Studio_2026/{mp4.name}"], capture_output=True)
            return mp4
if __name__ == "__main__":
    async def boot_check():
        async with aiohttp.ClientSession() as s:
            gb = await MemoryBarrier.purge(s, 8.0)
            dev = subprocess.run([str(ADB), "devices"], capture_output=True, text=True).stdout.strip().splitlines()[-1] if ADB.exists() else "No ADB"
            print(f"🚀 EMPIRE ORCHESTRATOR READY | VRAM: {gb:.2f} ГБ | USB: {dev}")
    asyncio.run(boot_check())
import subprocess, urllib.request, json, time
from pathlib import Path
ADB = r"C:\AI_Project\bin\adb.exe"
FFMPEG = r"C:\AI_Project\bin\ffmpeg.exe"
HUB = "http://localhost:9000"
UPSCALE_IN = Path(r"C:\AI_Project\comfyui-production\output\UPSCALE_IN")
UPSCALE_OUT = Path(r"C:\AI_Project\comfyui-production\output\UPSCALE_4K_60FPS")
UPSCALE_IN.mkdir(parents=True, exist_ok=True)
UPSCALE_OUT.mkdir(parents=True, exist_ok=True)
def sync_mobile_nodes():
    out = subprocess.check_output([ADB, "devices"], text=True, stderr=subprocess.DEVNULL)
    nodes = [line.split("\t")[0] for line in out.splitlines() if "\tdevice" in line]
    for dev in nodes:
        for port in (11434, 8188, 9000, 9090):
            subprocess.run([ADB, "-s", dev, "reverse", f"tcp:{port}", f"tcp:{port}"], capture_output=True)
        subprocess.run([ADB, "-s", dev, "forward", "tcp:8022", "tcp:8022"], capture_output=True)
    return nodes
def batch_upscale_4k():
    files = list(UPSCALE_IN.glob("*.mp4"))
    for vid in files:
        dst = UPSCALE_OUT / f"4K60_{vid.name}"
        if dst.exists(): continue
        cmd = [FFMPEG, "-y", "-i", str(vid), "-vf", "scale=3840:2160:flags=lanczos,unsharp=5:5:1.0:5:5:0.0", "-r", "60", "-c:v", "libx264", "-preset", "fast", "-crf", "15", "-pix_fmt", "yuv420p", str(dst)]
        subprocess.run(cmd, check=True, capture_output=True)
        for dev in sync_mobile_nodes():
            subprocess.run([ADB, "-s", dev, "push", str(dst), f"/sdcard/Download/AI_Studio_2026/{dst.name}"], capture_output=True)
if __name__ == "__main__":
    nodes = sync_mobile_nodes()
    batch_upscale_4k()
    t = json.loads(urllib.request.urlopen(f"{HUB}/telemetry", timeout=5).read().decode())
    print(f"[FARM ONLINE] Active Nodes: PC + {nodes} | ComfyUI: {t.get('comfy')} | VRAM: {t.get('vram_used')}/{t.get('vram_tot')} MB")
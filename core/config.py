import os
from pathlib import Path
def _load_env():
    env_f = Path(__file__).resolve().parent.parent / ".env"
    if env_f.exists():
        for line in env_f.read_text(encoding="utf-8-sig").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1); os.environ.setdefault(k.strip(), v.strip())
_load_env()
HOST, COMFY_PORT, OLLAMA_PORT, HUB_PORT = os.getenv("HUB_HOST", "127.0.0.1"), os.getenv("COMFY_PORT", "8188"), os.getenv("OLLAMA_PORT", "11434"), int(os.getenv("HUB_PORT", "9000"))
COMFY_DIR, STUDIO_DIR = Path(os.getenv("COMFY_DIR", r"C:\AI_Project\ComfyUI")), Path(os.getenv("STUDIO_DIR", r"C:\AI_Project\comfyui-production"))
IN_DIR, COMFY_OUT, STUDIO_OUT = COMFY_DIR / "input", COMFY_DIR / "output", STUDIO_DIR / "output"
DB_PATH, HTML_PATH = STUDIO_DIR / "data" / "studio_jobs.db", STUDIO_DIR / "core" / "index.html"
FFMPEG_BIN = os.getenv("FFMPEG_BIN", r"C:\AI_Project\bin\ffmpeg.exe") if Path(os.getenv("FFMPEG_BIN", r"C:\AI_Project\bin\ffmpeg.exe")).exists() else "ffmpeg"
ADB_BIN = os.getenv("ADB_BIN", r"C:\AI_Project\bin\adb.exe") if Path(os.getenv("ADB_BIN", r"C:\AI_Project\bin\adb.exe")).exists() else "adb"
COMFY_HTTP, COMFY_WS, OLLAMA_API, OLLAMA_TAGS = f"http://{HOST}:{COMFY_PORT}", f"ws://{HOST}:{COMFY_PORT}/ws", f"http://{HOST}:{OLLAMA_PORT}/api/generate", f"http://{HOST}:{OLLAMA_PORT}/api/tags"
OLLAMA_MODELS = ["sabrina-director", "gemma4-gpu", "gemma4:12b", "qwen2.5:14b", "work:latest"]
FAL_KEY, FAL_IMAGE_MODEL, FAL_VIDEO_MODEL = os.getenv("FAL_KEY", ""), os.getenv("FAL_IMAGE_MODEL", "fal-ai/flux-pro/v1.1-ultra"), os.getenv("FAL_VIDEO_MODEL", "fal-ai/minimax/hailuo-02/standard/text-to-video")
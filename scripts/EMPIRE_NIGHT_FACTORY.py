import time, json, urllib.request, subprocess
from pathlib import Path
from EMPIRE_AUTONOMOUS_SHOWRUNNER import run_pipeline, init_db
OLLAMA = "http://localhost:11434/api/generate"
ADB = r"C:\AI_Project\bin\adb.exe"
QUEUE_FILE = Path(r"C:\AI_Project\comfyui-production\data\night_themes.json")
DEFAULT_THEMES = [
    "Bioluminescent crystalline snow leopard leaping across floating obsidian waterfalls above golden sunrise clouds, IMAX 70mm, 8k",
    "Colossal ancient mechanical leviathan emerging from an emerald bioluminescent ocean trench under aurora borealis, 8k",
    "Hyper-detailed cyber-botanical sanctuary inside a glass dome on a frozen exoplanet, glowing flora and liquid gold rivers, 8k"
]
if not QUEUE_FILE.exists():
    QUEUE_FILE.write_text(json.dumps(DEFAULT_THEMES, ensure_ascii=False, indent=2), encoding="utf-8")
def get_next_theme():
    themes = json.loads(QUEUE_FILE.read_text(encoding="utf-8"))
    if themes:
        t = themes.pop(0)
        QUEUE_FILE.write_text(json.dumps(themes, ensure_ascii=False, indent=2), encoding="utf-8")
        return t
    req = urllib.request.Request(
        OLLAMA,
        data=json.dumps({
            "model": "sabrina-director-turbo",
            "prompt": "Generate ONE unique, breathtaking IMAX 70mm visual concept (nature + mythical creature or sci-fi architecture) in 1 sentence in English. Output ONLY the concept.",
            "stream": False,
            "keep_alive": 0
        }).encode("utf-8"),
        headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8")).get("response", "").strip()
if __name__ == "__main__":
    init_db()
    while True:
        try:
            theme = get_next_theme()
            if theme:
                run_pipeline(theme)
                subprocess.run([ADB, "shell", "am", "broadcast", "-a", "android.intent.action.MEDIA_SCANNER_SCAN_FILE", "-d", "file:///sdcard/Download/AI_Studio_2026"], capture_output=True)
        except Exception:
            time.sleep(15)
        time.sleep(10)
import urllib.request, urllib.parse, json, time, os
from pathlib import Path
HUB = "http://localhost:9000"
ENV_FILE = Path(r"C:\AI_Project\comfyui-production\.env")
def get_token():
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("TELEGRAM_BOT_TOKEN=") or line.startswith("TG_TOKEN="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return os.environ.get("TELEGRAM_BOT_TOKEN", "")
TOKEN = get_token()
API = f"https://telegram.org{TOKEN}"
def tg_call(method, data=None):
    req = urllib.request.Request(f"{API}/{method}", data=urllib.parse.urlencode(data).encode() if data else None)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())
def send_video(chat_id, video_path, caption=""):
    b = "----EmpireTgBoundary"
    p = Path(video_path)
    body = b"".join([
        f"--{b}\r\nContent-Disposition: form-data; name=\"chat_id\"\r\n\r\n{chat_id}\r\n".encode(),
        f"--{b}\r\nContent-Disposition: form-data; name=\"caption\"\r\n\r\n{caption}\r\n".encode(),
        f"--{b}\r\nContent-Disposition: form-data; name=\"video\"; filename=\"{p.name}\"\r\nContent-Type: video/mp4\r\n\r\n".encode(),
        p.read_bytes(),
        f"\r\n--{b}--\r\n".encode()
    ])
    req = urllib.request.Request(f"{API}/sendVideo", data=body, headers={"Content-Type": f"multipart/form-data; boundary={b}"})
    urllib.request.urlopen(req, timeout=120)
def poll():
    if not TOKEN:
        print("[ВНИМАНИЕ] Укажите TELEGRAM_BOT_TOKEN=ваш_токен в C:\\AI_Project\\comfyui-production\\.env")
        return
    print("=== TELEGRAM-ШЛЮЗ AI CINEMA SAAS ЗАПУЩЕН ===", flush=True)
    offset = 0
    while True:
        try:
            updates = tg_call("getUpdates", {"offset": offset, "timeout": 20}).get("result", [])
            for u in updates:
                offset = u["update_id"] + 1
                msg = u.get("message", {})
                cid = msg.get("chat", {}).get("id")
                txt = msg.get("text", "").strip()
                if not cid or not txt: continue
                if txt == "/status":
                    t = json.loads(urllib.request.urlopen(f"{HUB}/telemetry", timeout=5).read().decode())
                    tg_call("sendMessage", {"chat_id": cid, "text": f"GPU: {t.get('gpu')}% | VRAM: {t.get('vram_used')}/{t.get('vram_tot')} MB | Очередь: {t.get('queue')}"})
                elif txt.startswith("/render "):
                    prompt = txt[8:].strip()
                    res = json.loads(urllib.request.urlopen(urllib.request.Request(f"{HUB}/run", data=urllib.parse.urlencode({"prompt": prompt, "mode": "video", "use_audio": "1"}).encode(), method="POST"), timeout=15).read().decode())
                    jid = res["job_id"]
                    tg_call("sendMessage", {"chat_id": cid, "text": f"Принято в рендер RTX 3060! ID: {jid}"})
                    while True:
                        jobs = json.loads(urllib.request.urlopen(f"{HUB}/jobs", timeout=10).read().decode())
                        j = next((x for x in jobs if x.get("job_id") == jid), None)
                        if j and j.get("status") == "Готово":
                            send_video(cid, j["output_file"], f"Готово! {prompt[:60]}")
                            break
                        if j and "Ошибка" in str(j.get("status", "")):
                            tg_call("sendMessage", {"chat_id": cid, "text": f"Сбой: {j.get('status')}"})
                            break
                        time.sleep(4)
                else:
                    tg_call("sendMessage", {"chat_id": cid, "text": "Команды:\n/status - статус RTX 3060\n/render <описание> - создать 1080p видео со звуком"})
        except Exception:
            time.sleep(5)
if __name__ == "__main__":
    poll()
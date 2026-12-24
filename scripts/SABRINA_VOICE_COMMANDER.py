import urllib.request, urllib.parse, json, subprocess, os
from pathlib import Path
HUB = "http://localhost:9000"
OLLAMA = "http://localhost:11434/api/generate"
def speak(text):
    safe = text.replace('"', "'")
    ps = f'Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.Speak("{safe}")'
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True)
def dispatch_voice_cmd(cmd_text):
    q = cmd_text.lower()
    if any(k in q for k in ("статус", "проверь", "телеметрия")):
        t = json.loads(urllib.request.urlopen(f"{HUB}/telemetry", timeout=5).read().decode())
        msg = f"Студия в норме. Комфи {t.get('comfy')}, память {t.get('vram_used')} мегабайт, в очереди {t.get('queue')} задач."
        print(msg); speak(msg)
    elif any(k in q for k in ("рендер", "видео", "сними", "создай")):
        urllib.request.urlopen(urllib.request.Request(f"{HUB}/run", data=urllib.parse.urlencode({"prompt": cmd_text, "mode": "video", "use_audio": "1"}).encode(), method="POST"), timeout=15)
        msg = "Принято. Запускаю рендер видео на RTX 3060."
        print(msg); speak(msg)
    elif any(k in q for k in ("очисти", "сброс", "память")):
        urllib.request.urlopen(urllib.request.Request(f"{HUB}/purge", method="POST"), timeout=10)
        msg = "Видеопамять полностью очищена."
        print(msg); speak(msg)
    else:
        req = urllib.request.Request(OLLAMA, data=json.dumps({"model": "sabrina-2027:latest", "prompt": f"Ответь кратко (1 предложение) как ИИ-ассистент Сабрина: {cmd_text}", "stream": False, "keep_alive": 0}).encode(), headers={"Content-Type": "application/json"})
        ans = json.loads(urllib.request.urlopen(req, timeout=30).read().decode()).get("response", "").strip()
        print(ans); speak(ans)
if __name__ == "__main__":
    print("=== ГОЛОСОВОЙ МОСТ САБРИНЫ АКТИВЕН (введите команду или 'выход') ===")
    speak("Голосовой мост Сабрины готов к работе.")
    while True:
        c = input("Команда > ").strip()
        if c.lower() in ("выход", "exit", "quit"): break
        if c: dispatch_voice_cmd(c)
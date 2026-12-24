import io, os, json, time, uuid, base64, tempfile, subprocess, urllib.request, asyncio
import numpy as np, sounddevice as sd, scipy.io.wavfile as wav
import edge_tts, pygame
from PIL import ImageGrab
from faster_whisper import WhisperModel
GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = "gemini-2.5-flash"
LOCAL_MODEL = "qwen2.5:14b"
whisper = WhisperModel("base", device="cpu", compute_type="int8", cpu_threads=8)
pygame.mixer.init(frequency=24000)
HALLUCINATIONS = ("редактор субтитров", "корректор а.", "продолжение следует", "субтитры создавал", "дима торжок")
SYSTEM_PROMPT = (
    "Ты - EMPIRE APEX VOICE AGENT, главный AI-инженер Сергея на ПК DESKTOP-RIBA570 (Ryzen 7 3700X, 48GB RAM, RTX 3060 12GB). "
    "Пути: ядро C:\\AI_Project\\comfyui-production, хаб C:\\Users\\serg111\\Desktop\\AI_Projects_Hub, "
    "ComfyUI Python C:\\AI_Project\\ComfyUI\\venv_prod\\Scripts\\python.exe, ADB C:\\AI_Project\\bin\\adb.exe. "
    "Отвечай живо, умно и кратко (2-3 предложения), без markdown и спецсимволов. "
    "Для проверки файлов или выполнения задач на ПК выводи ТОЛЬКО строку: EXEC: <одна_строка_powershell>. "
    "Используй последовательные шаги EXEC, чтобы реально выполнить всю задачу и создать файлы на диске. "
    "Никогда не запускай notepad/GUI. В конце ответа задавай один конкретный вопрос."
)
history = []
def speak(text: str):
    clean = text.replace("*", "").replace("#", "").replace("`", "").strip()
    if not clean:
        return
    print(f"\n[AI]: {clean}")
    tmp = os.path.join(tempfile.gettempdir(), f"ai_{uuid.uuid4().hex[:8]}.mp3")
    async def _tts():
        await edge_tts.Communicate(clean, "ru-RU-SvetlanaNeural", rate="+15%").save(tmp)
    asyncio.run(_tts())
    pygame.mixer.music.load(tmp)
    pygame.mixer.music.play()
    while pygame.mixer.music.get_busy():
        time.sleep(0.05)
    pygame.mixer.music.unload()
    if os.path.exists(tmp):
        os.remove(tmp)
def listen(fs=16000) -> str:
    print("[СЛУШАЮ...]")
    chunks, silent = [], 0
    with sd.InputStream(samplerate=fs, channels=1, dtype="int16") as stream:
        while True:
            data, _ = stream.read(int(fs * 0.25))
            if np.abs(data).mean() > 500:
                chunks.append(data)
                silent = 0
            elif chunks:
                chunks.append(data)
                silent += 1
                if silent >= 3:
                    break
    if len(chunks) < 2:
        return ""
    buf = io.BytesIO()
    wav.write(buf, fs, np.concatenate(chunks, axis=0))
    buf.seek(0)
    segs, _ = whisper.transcribe(buf, language="ru", beam_size=1, vad_filter=True)
    text = " ".join(s.text for s in segs).strip()
    return "" if any(b in text.lower() for b in HALLUCINATIONS) else text
def call_llm() -> str:
    t0 = time.time()
    if GEMINI_KEY:
        try:
            url = "https://googleapis.com" + GEMINI_MODEL + ":generateContent?key=" + GEMINI_KEY
            contents = [{"role": ("model" if m["role"] == "assistant" else "user"), "parts": [{"text": m["content"]}]} for m in history]
            payload = {
                "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
                "contents": contents,
                "generationConfig": {"temperature": 0.2}
            }
            req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                ans = json.loads(r.read().decode("utf-8"))["candidates"][0]["content"]["parts"][0]["text"]
                print(f"[GEMINI OK: {time.time()-t0:.2f}s]")
                return ans
        except Exception as e:
            print(f"[FALLBACK -> OLLAMA]: {e}")
    msgs = [{"role": "system", "content": SYSTEM_PROMPT}] + history
    req = urllib.request.Request("http://localhost:11434/api/chat", data=json.dumps({"model": LOCAL_MODEL, "messages": msgs, "stream": False}).encode("utf-8"), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.loads(r.read().decode("utf-8")).get("message", {}).get("content", "")
def ask_brain(user_text: str) -> str:
    history.append({"role": "user", "content": user_text})
    if len(history) > 30:
        del history[:2]
    for step in range(25):
        reply = call_llm()
        history.append({"role": "assistant", "content": reply})
        if "EXEC:" in reply:
            cmd_part = reply.split("EXEC:", 1)[1].strip().splitlines()[0]
            print(f"[ШАГ {step+1} EXEC]: {cmd_part}")
            try:
                res = subprocess.run(["powershell", "-NoProfile", "-Command", cmd_part], capture_output=True, encoding="utf-8", errors="replace", timeout=90)
                out = (res.stdout or res.stderr or "Выполнено.").strip()
            except Exception as e:
                out = f"Ошибка: {e}"
            print(f"[OUT]: {out[:300]}")
            history.append({"role": "user", "content": f"Результат шага {step+1}:\n{out[:2500]}\nПродолжай следующий шаг миссии через EXEC: или, если ВСЕ 5 пунктов реально выполнены и файл APEX_MISSION_REPORT.txt записан на диск, коротко доложи голосом."})
            continue
        return reply
    return "Цикл из 25 шагов завершён. Что делаем дальше?"
if __name__ == "__main__":
    auto_task = (
        "Выполни большую автономную инженерную миссию шаг за шагом через EXEC: "
        "1) Проверь все .py файлы в C:\\AI_Project\\comfyui-production через ast.parse() в C:\\AI_Project\\ComfyUI\\venv_prod\\Scripts\\python.exe и проверь отсутствие UTF-8 BOM. "
        "2) Прочитай структуру C:\\AI_Project\\comfyui-production\\core\\hub.py и C:\\AI_Project\\comfyui-production\\core\\vision_critic.py, сделай бэкап hub.py.bak_auto и встрой вызов inspect_frame в hub.py с проверкой ast.parse. "
        "3) Сними реальные данные через nvidia-smi, проверь свободное место на диске C и порты 11434, 8188, 9000. "
        "4) Создай движок ранжирования C:\\Users\\serg111\\Desktop\\AI_Projects_Hub\\1_DealRadar_Adaptive_Ranking\\core\\engine.py с расчётом NDCG@10 по 14 признакам и прогони тест на 500 синтетических объявлениях. "
        "5) Запиши подробный итоговый отчёт со всеми реальными цифрами в C:\\Users\\serg111\\Desktop\\APEX_MISSION_REPORT.txt, убедись через Test-Path что файл существует, и только после этого коротко доложи голосом."
    )
    speak("Прямой канал Gemini восстановлен. Запускаю автономную миссию на 25 шагов.")
    speak(ask_brain(auto_task))
    while True:
        cmd = listen()
        if not cmd:
            continue
        print(f"[ВЫ]: {cmd}")
        speak(ask_brain(cmd))
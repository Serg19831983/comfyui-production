import urllib.request, urllib.parse, json, time, os, shutil, subprocess, base64, sqlite3
from pathlib import Path
HUB = "http://localhost:9000"
OLLAMA = "http://localhost:11434/api/generate"
FFMPEG = r"C:\AI_Project\bin\ffmpeg.exe"
ADB = r"C:\AI_Project\bin\adb.exe"
OUT = Path(r"C:\AI_Project\comfyui-production\output\AUTONOMOUS_SHOWRUNNER")
DB_PATH = OUT / "showrunner_memory.db"
OUT.mkdir(parents=True, exist_ok=True)
def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("CREATE TABLE IF NOT EXISTS episodes (id INTEGER PRIMARY KEY AUTOINCREMENT, concept TEXT, video_path TEXT, status TEXT, created_at DATETIME DEFAULT CURRENT_TIMESTAMP)")
    conn.commit()
    return conn
def llm_call(prompt, model="sabrina-director-turbo", images=None, keep_alive=0):
    payload = {"model": model, "prompt": prompt, "stream": False, "keep_alive": keep_alive}
    if images:
        payload["images"] = images
    req = urllib.request.Request(OLLAMA, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.loads(r.read().decode("utf-8")).get("response", "").strip()
def generate_screenplay(theme):
    sys_prompt = (
        f"You are an IMAX 70mm film director. Create a 6-shot continuous one-take sci-fi/nature masterpiece screenplay on theme: '{theme}'. "
        "Output ONLY valid JSON array of 6 objects with keys: 'seed_prompt' (used only for shot 1, ultra-detailed ARRI Alexa 65 8k photorealistic) and 'motion_prompt' (camera movement, physics, lighting, 24fps). No markdown."
    )
    raw = llm_call(sys_prompt, model="sabrina-director-turbo", keep_alive=0)
    start, end = raw.find("["), raw.rfind("]") + 1
    return json.loads(raw[start:end])
def vision_audit(img_path):
    b64 = base64.b64encode(Path(img_path).read_bytes()).decode("utf-8")
    res = llm_call("Inspect this frame for severe anatomical distortion, blur, or corruption. Reply ONLY 'PASS' or 'FAIL'.", model="gemma4-gpu", images=[b64], keep_alive=0)
    return "FAIL" not in res.upper()
def wait_job(jid):
    while True:
        with urllib.request.urlopen(f"{HUB}/jobs", timeout=15) as r:
            for j in json.loads(r.read().decode("utf-8")):
                if j.get("job_id") == jid:
                    st = str(j.get("status", ""))
                    if st == "Готово":
                        return j.get("output_file")
                    if "Ошибка" in st:
                        raise RuntimeError(st)
        time.sleep(3)
def run_pipeline(theme="Cyber-Bioluminescent Leviathan ascending from an abyssal volcanic ocean trench into a stormy neon-lit future metropolis"):
    conn = init_db()
    shots = generate_screenplay(theme)
    ep_id = int(time.time())
    ep_dir = OUT / f"EP_{ep_id}"
    ep_dir.mkdir(parents=True, exist_ok=True)
    final_mp4 = Path(rf"C:\Users\serg111\Desktop\EMPIRE_SHOWRUNNER_{ep_id}.mp4")
    for attempt in range(3):
        r1 = urllib.request.Request(f"{HUB}/run", data=urllib.parse.urlencode({"prompt": shots[0]["seed_prompt"], "mode": "image"}).encode("utf-8"), method="POST")
        cur_img = Path(wait_job(json.loads(urllib.request.urlopen(r1, timeout=20).read().decode("utf-8"))["job_id"]))
        if vision_audit(cur_img):
            break
    parts = []
    for idx, shot in enumerate(shots, 1):
        dst = ep_dir / f"shot_{idx:02d}.mp4"
        for attempt in range(3):
            try:
                b = "----ShowrunnerBoundary"
                body = b"".join([
                    f"--{b}\r\nContent-Disposition: form-data; name=\"mode\"\r\n\r\nvideo\r\n".encode("utf-8"),
                    f"--{b}\r\nContent-Disposition: form-data; name=\"prompt\"\r\n\r\n{shot['motion_prompt']}\r\n".encode("utf-8"),
                    f"--{b}\r\nContent-Disposition: form-data; name=\"use_audio\"\r\n\r\n1\r\n".encode("utf-8"),
                    f"--{b}\r\nContent-Disposition: form-data; name=\"file1\"; filename=\"{cur_img.name}\"\r\nContent-Type: image/png\r\n\r\n".encode("utf-8"),
                    cur_img.read_bytes(),
                    f"\r\n--{b}--\r\n".encode("utf-8")
                ])
                r2 = urllib.request.Request(f"{HUB}/run", data=body, method="POST", headers={"Content-Type": f"multipart/form-data; boundary={b}"})
                vid = Path(wait_job(json.loads(urllib.request.urlopen(r2, timeout=30).read().decode("utf-8"))["job_id"]))
                shutil.copy2(vid, dst)
                nxt = ep_dir / f"frame_{idx:02d}.png"
                subprocess.run([FFMPEG, "-y", "-sseof", "-0.08", "-i", str(dst), "-update", "1", "-q:v", "1", str(nxt)], capture_output=True)
                if nxt.exists() and vision_audit(nxt):
                    cur_img = nxt
                    parts.append(dst)
                    break
            except Exception:
                time.sleep(5)
    lst = ep_dir / "concat.txt"
    lst.write_text("\n".join(f"file '{p.as_posix()}'" for p in parts), encoding="utf-8")
    subprocess.run([FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c:v", "libx264", "-preset", "fast", "-crf", "16", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "320k", str(final_mp4)], check=True)
    subprocess.run([ADB, "push", str(final_mp4), f"/sdcard/Download/AI_Studio_2026/{final_mp4.name}"], capture_output=True)
    conn.execute("INSERT INTO episodes (concept, video_path, status) VALUES (?, ?, ?)", (theme, str(final_mp4), "COMPLETED"))
    conn.commit()
    os.startfile(final_mp4)
if __name__ == "__main__":
    run_pipeline()
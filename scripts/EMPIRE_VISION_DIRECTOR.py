import urllib.request, urllib.parse, json, time, os, shutil, subprocess, base64
from pathlib import Path
HUB, OLLAMA = "http://localhost:9000", "http://localhost:11434/api/generate"
FFMPEG, ADB = r"C:\AI_Project\bin\ffmpeg.exe", r"C:\AI_Project\bin\adb.exe"
OUT, FINAL = Path(r"C:\AI_Project\comfyui-production\output\VISION_IMAX_60S"), Path(r"C:\Users\serg111\Desktop\VISION_IMAX_60S.mp4")
OUT.mkdir(parents=True, exist_ok=True)
SEED_IMG = "IMAX 70mm aerial sunrise over untouched paradise valley above clouds, mythical snow-white ermine-leopard creature with iridescent crystal fur and liquid gold eyes on wet black obsidian cliff, volumetric god rays, ARRI Alexa 65, 8k"
SHOTS = [
    "Slow drone push-in through golden mist onto the crystal-furred white creature, wind rippling its luminous fur, waterfalls cascading, 24fps",
    "Extreme close-up on the creature liquid gold eyes dilating in sunrise light, sparkling dew drops trembling on whiskers, f/1.2, 24fps",
    "Smooth low-angle Steadicam tracking shot as the white creature leaps gracefully over a crystal turquoise mountain stream with rainbow water splashes, 24fps",
    "Grand sweeping orbital pan around colossal basalt pillars with glowing pink and sapphire blossoms above clouds as the creature strides along the ridge, 24fps",
    "Gentle tilt from a mirror volcanic lake reflection up to blazing golden-violet aurora clouds as the white creature lifts its head from drinking, 24fps",
    "Monumental crane pull-back revealing the entire Eden valley at twilight-gold hour, glowing mist rivers, the creature standing proud as first stars ignite, 24fps"
]
def vision_qc(img_path):
    b64 = base64.b64encode(Path(img_path).read_bytes()).decode()
    data = json.dumps({"model": "gemma4-gpu", "prompt": "Analyze image for severe artifacts, deformed anatomy, or blur. Reply ONLY PASS or FAIL.", "images": [b64], "stream": False, "keep_alive": 0}).encode()
    try:
        res = json.loads(urllib.request.urlopen(urllib.request.Request(OLLAMA, data=data, headers={"Content-Type": "application/json"}), timeout=30).read().decode())
        return "FAIL" not in res.get("response", "PASS").upper()
    except Exception: return True
def wait_j(jid):
    while True:
        with urllib.request.urlopen(f"{HUB}/jobs") as r:
            for j in json.loads(r.read().decode()):
                if j.get("job_id") == jid:
                    st = str(j.get("status", ""))
                    if st == "Готово": return j.get("output_file")
                    if st.startswith("Ошибка"): raise RuntimeError(st)
        time.sleep(3)
for _ in range(3):
    r1 = urllib.request.Request(f"{HUB}/run", data=urllib.parse.urlencode({"prompt": SEED_IMG, "mode": "image"}).encode(), method="POST")
    cur_img = Path(wait_j(json.loads(urllib.request.urlopen(r1).read().decode())["job_id"]))
    if vision_qc(cur_img): break
parts = []
for i, pv in enumerate(SHOTS, 1):
    b = "----EmpireVision"
    body = b"".join([f"--{b}\r\nContent-Disposition: form-data; name=\"mode\"\r\n\r\nvideo\r\n--{b}\r\nContent-Disposition: form-data; name=\"prompt\"\r\n\r\n{pv}\r\n--{b}\r\nContent-Disposition: form-data; name=\"use_audio\"\r\n\r\n1\r\n--{b}\r\nContent-Disposition: form-data; name=\"file1\"; filename=\"{cur_img.name}\"\r\nContent-Type: image/png\r\n\r\n".encode(), cur_img.read_bytes(), f"\r\n--{b}--\r\n".encode()])
    r2 = urllib.request.Request(f"{HUB}/run", data=body, method="POST", headers={"Content-Type": f"multipart/form-data; boundary={b}"})
    vid = Path(wait_j(json.loads(urllib.request.urlopen(r2).read().decode())["job_id"]))
    dst = OUT / f"shot_{i:02d}.mp4"; shutil.copy2(vid, dst); parts.append(dst)
    nxt = OUT / f"frame_{i:02d}.png"
    subprocess.run([FFMPEG, "-y", "-sseof", "-0.08", "-i", str(dst), "-update", "1", "-q:v", "1", str(nxt)], capture_output=True)
    if nxt.exists() and vision_qc(nxt): cur_img = nxt
lst = OUT / "concat.txt"; lst.write_text("\n".join(f"file '{p.as_posix()}'" for p in parts), encoding="utf-8")
subprocess.run([FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(FINAL)], check=True)
subprocess.run([ADB, "push", str(FINAL), f"/sdcard/Download/AI_Studio_2026/{FINAL.name}"], capture_output=True)
os.startfile(FINAL)
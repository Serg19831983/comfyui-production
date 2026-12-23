import urllib.request, urllib.parse, json, time, os, shutil, subprocess
from pathlib import Path
HUB = "http://localhost:9000"
FFMPEG = r"C:\AI_Project\bin\ffmpeg.exe"
ADB = r"C:\AI_Project\bin\adb.exe"
OUT = Path(r"C:\AI_Project\comfyui-production\output\EDEN_60S")
FINAL = Path(r"C:\Users\serg111\Desktop\EDEN_IMAX_60S_MASTER.mp4")
OUT.mkdir(parents=True, exist_ok=True)
SCENES = [
    ("IMAX 70mm aerial sunrise over untouched paradise valley above clouds, twin colossal waterfalls, turquoise crater lake, volumetric god rays, ARRI Alexa 65, 8k", "Slow drone push-in through golden mist and sunbeams, waterfalls cascading in slow motion, 24fps"),
    ("Macro close-up inside glacial crystal cavern, mythical snow-white ermine-leopard creature asleep, iridescent crystal fur patterns, subsurface scattering, 8k", "Slow camera push-in, creature breathing gently, frost melting into water droplets in sunrise light, 24fps"),
    ("Ultra-macro portrait of mythical white creature opening liquid molten gold eyes, cornea reflecting waterfalls and sunrise, dew drops on whiskers, f/1.2, 8k", "Slow motion eyelid opening, pupils dilating in golden sunbeams, single dew drop falling, 24fps"),
    ("Low-angle shot on wet black obsidian rocks with emerald moss, snow-white crystal-furred creature stepping into golden sunbeams, reflections on puddles, 8k", "Smooth Steadicam tracking shot as the creature walks gracefully across wet obsidian stones, 24fps"),
    ("High-speed shot of agile snow-white mythical creature mid-leap over crystal turquoise mountain stream, thousands of water droplets suspended with rainbow caustics, 8k", "Ultra-smooth slow-motion tracking shot following the creature leap over rushing water, 24fps"),
    ("Panoramic shot of colossal basalt pillars draped in silver trees with glowing pink and sapphire blossoms above clouds, white creature walking on mossy ridge, 8k", "Grand sweeping orbital camera pan, glowing blossom petals drifting past lens, 24fps"),
    ("Twilight-dawn meadow filled with translucent bioluminescent glass flowers, snow-white creature standing among glowing flora, swirling golden pollen, 8k", "Dynamic low tracking shot gliding through glowing flowers, luminous pollen swirling, 24fps"),
    ("Mirror-still volcanic crater lake at dusk, flawless reflection of blazing golden and violet aurora clouds, white creature drinking at water edge, 8k", "Gentle upward camera tilt from water ripples to blazing aurora sky as creature lifts head, 24fps"),
    ("Medium shot of mythical white creature resting on ancient giant cedar branch over sea of sunlit clouds, wind ruffling luminous snow-white fur, 8k", "Slow Steadicam arc around cedar branch, soft wind rippling fur and needles, 24fps"),
    ("Monumental natural stone arch across misty canyon framed by twin roaring waterfalls and sunbeams, white creature silhouetted proudly at the peak, 8k", "Grand sweeping crane-orbit shot ascending toward the stone arch through sunbeams, 24fps"),
    ("Extreme macro slow-motion shot of luminous prismatic dewdrop falling from crystal leaf onto raised paw of snow-white creature, wet fur texture, 8k", "Hyper-smooth slow-motion shot as glowing drop touches paw and scatters rainbow water sparks, 24fps"),
    ("Final majestic wide shot at deep twilight-gold hour, glowing mist in Eden valley, liquid gold sunset rivers, white creature on cliff as first stars ignite, 8k", "Steady monumental wide shot with gentle wind, mist flowing through valley as stars twinkle, 24fps")
]
def wait_job(jid):
    while True:
        with urllib.request.urlopen(f"{HUB}/jobs") as r:
            for j in json.loads(r.read().decode()):
                if j.get("job_id") == jid:
                    st = str(j.get("status", ""))
                    if "Готово" in st or "done" in st.lower(): return j.get("output_file")
                    if "Ошибка" in st or "error" in st.lower(): raise RuntimeError(str(j))
        time.sleep(3)
parts = []
for i, (pi, pv) in enumerate(SCENES, 1):
    print(f"[{i}/12] 1/2: Кадр (Flux.1 Dev)...", flush=True)
    r1 = urllib.request.Request(f"{HUB}/run", data=urllib.parse.urlencode({"prompt": pi, "mode": "image"}).encode(), method="POST", headers={"Content-Type": "application/x-www-form-urlencoded"})
    img = Path(wait_job(json.loads(urllib.request.urlopen(r1).read().decode())["job_id"]))
    print(f"[{i}/12] 2/2: Видео Wan 2.2 + 1080p NVENC + Звук MMAudio...", flush=True)
    b = "----EmpireBound"
    body = b"".join([f"--{b}\r\nContent-Disposition: form-data; name=\"mode\"\r\n\r\nvideo\r\n--{b}\r\nContent-Disposition: form-data; name=\"prompt\"\r\n\r\n{pv}\r\n--{b}\r\nContent-Disposition: form-data; name=\"audio\"\r\n\r\n1\r\n--{b}\r\nContent-Disposition: form-data; name=\"file1\"; filename=\"{img.name}\"\r\nContent-Type: image/png\r\n\r\n".encode(), img.read_bytes(), f"\r\n--{b}--\r\n".encode()])
    r2 = urllib.request.Request(f"{HUB}/run", data=body, method="POST", headers={"Content-Type": f"multipart/form-data; boundary={b}"})
    vid = Path(wait_job(json.loads(urllib.request.urlopen(r2).read().decode())["job_id"]))
    dst = OUT / f"scene_{i:02d}.mp4"
    shutil.copy2(vid, dst)
    parts.append(dst)
lst = OUT / "concat.txt"
lst.write_text("\n".join(f"file '{p}'" for p in parts), encoding="ascii")
subprocess.run([FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(FINAL)], check=True)
subprocess.run([ADB, "shell", "mkdir -p /sdcard/Download/EMPIRE_OUT"], capture_output=True)
subprocess.run([ADB, "push", str(FINAL), f"/sdcard/Download/EMPIRE_OUT/{FINAL.name}"], capture_output=True)
print(f"\nГОТОВО! Фильм сохранён: {FINAL}", flush=True)
os.startfile(FINAL)
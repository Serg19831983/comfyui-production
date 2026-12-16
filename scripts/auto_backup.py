import shutil, datetime, pathlib
ts = datetime.datetime.now().strftime("%Y%m%d_%H%M")
dst = pathlib.Path(r"C:\AI_Project\comfyui-production\snapshots") / f"backup_{ts}"
dst.mkdir(parents=True, exist_ok=True)
for src in [r"C:\AI_Project\comfyui-production\data\studio_jobs.db", r"C:\AI_Project\comfyui-production\core\hub.py"]:
    p = pathlib.Path(src)
    if p.exists(): shutil.copy2(p, dst / p.name)
print(f"[SNAPSHOT OK]: {dst}")
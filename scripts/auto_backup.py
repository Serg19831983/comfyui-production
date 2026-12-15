import shutil, datetime, pathlib
ts = datetime.datetime.now().strftime("%Y%m%d_%H%M")
dst = pathlib.Path(r"C:\AI_Project\comfyui-production\snapshots") / f"backup_{ts}"
dst.mkdir(parents=True, exist_ok=True)
db = pathlib.Path(r"C:\AI_Project\comfyui-production\data\studio_jobs.db")
if db.exists(): shutil.copy2(db, dst / "studio_jobs.db")
hub = pathlib.Path(r"C:\AI_Project\comfyui-production\core\hub.py")
if hub.exists(): shutil.copy2(hub, dst / "hub.py")
print(f"[SNAPSHOT SAVED]: {dst}")
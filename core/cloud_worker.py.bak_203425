import json, time, urllib.request
from pathlib import Path
from core.config import FAL_IMAGE_MODEL, FAL_KEY, FAL_VIDEO_MODEL, STUDIO_OUT
def run_fal_cloud(prompt: str, mode: str, job_id: str, progress_cb=None) -> Path:
    if not FAL_KEY: raise RuntimeError("Не задан FAL_KEY в файле .env")
    url = f"https://fal.run{FAL_IMAGE_MODEL if mode == 'image' else FAL_VIDEO_MODEL}"
    headers = {"Authorization": f"Key {FAL_KEY}", "Content-Type": "application/json"}
    req = urllib.request.Request(url, data=json.dumps({"prompt": prompt}).encode("utf-8"), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=20) as r: res = json.loads(r.read().decode("utf-8"))
    for step in range(120):
        time.sleep(2.5)
        st = json.loads(urllib.request.urlopen(urllib.request.Request(res["status_url"], headers=headers), timeout=10).read().decode("utf-8"))
        if progress_cb: progress_cb(min(25 + step, 90), f"Cloud fal.ai: {st.get('status', 'IN_PROGRESS')}")
        if st.get("status") == "COMPLETED": break
        if st.get("status") == "FAILED": raise RuntimeError(f"Cloud Error: {st}")
    out = json.loads(urllib.request.urlopen(urllib.request.Request(res["response_url"], headers=headers), timeout=20).read().decode("utf-8"))
    m_url = out.get("video", {}).get("url") or (out.get("images") or [{}])[0].get("url")
    if not m_url: raise RuntimeError("Cloud fal.ai не вернул ссылку")
    dst = STUDIO_OUT / f"CLOUD_{job_id}{'.png' if mode == 'image' else '.mp4'}"
    urllib.request.urlretrieve(m_url, dst); return dst
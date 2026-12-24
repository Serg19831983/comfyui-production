import base64, json, urllib.error, urllib.request
def inspect_frame(image_path: str, prompt_goal: str, model: str = "gemma4-gpu") -> dict:
    try:
        with open(image_path, "rb") as f:
            img_b64 = base64.b64encode(f.read()).decode("utf-8")
    except FileNotFoundError:
        return {"pass": False, "score": 0, "reason": "image_not_found"}
    payload = {
        "model": model,
        "prompt": f"Strict film QC audit for: '{prompt_goal}'. Check anatomy, focus, artifacts. Reply ONLY JSON: {{\"pass\": true, \"score\": 8, \"reason\": \"ok\"}}",
        "images": [img_b64], "format": "json", "stream": False, "keep_alive": 0,
        "options": {"temperature": 0.1, "num_ctx": 4096}
    }
    req = urllib.request.Request("http://localhost:11434/api/generate", data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = json.loads(resp.read().decode("utf-8")).get("response", "{}")
        s, e = raw.find("{"), raw.rfind("}") + 1
        if s != -1 and e > s:
            d = json.loads(raw[s:e])
            return {"pass": bool(d.get("pass", False)), "score": int(d.get("score", 0)), "reason": str(d.get("reason", "unknown"))}
    except Exception as err:
        return {"pass": False, "score": 0, "reason": f"critic_error: {err}"}
    return {"pass": False, "score": 0, "reason": "invalid_vlm_json"}
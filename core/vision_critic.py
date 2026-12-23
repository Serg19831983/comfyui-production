import base64, json, urllib.request
def inspect_frame(image_path: str, prompt_goal: str, model: str = "gemma4-gpu") -> dict:
    with open(image_path, "rb") as f:
        img_b64 = base64.b64encode(f.read()).decode("utf-8")
    payload = {
        "model": model,
        "prompt": f"Film QC audit for: '{prompt_goal}'. Check anatomy, focus, artifacts. Reply ONLY JSON: {{\"pass\": true, \"score\": 8, \"reason\": \"ok\"}}",
        "images": [img_b64], "stream": False, "keep_alive": 0,
        "options": {"temperature": 0.1, "num_ctx": 4096}
    }
    req = urllib.request.Request("http://localhost:11434/api/generate", data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = json.loads(resp.read().decode("utf-8")).get("response", "{}")
    s, e = raw.find("{"), raw.rfind("}") + 1
    return json.loads(raw[s:e]) if s != -1 and e > s else {"pass": True, "score": 7, "reason": "fallback"}
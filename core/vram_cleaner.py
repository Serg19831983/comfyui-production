import gc, json, urllib.request
def flush_all_vram(ollama_model: str = "gemma4-gpu", comfy_url: str = "http://127.0.0.1:8188"):
    for url, body in [
        ("http://localhost:11434/api/generate", {"model": ollama_model, "keep_alive": 0}),
        (f"{comfy_url}/free", {"unload_models": True, "free_memory": True})
    ]:
        try:
            req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=5).read()
        except Exception:
            pass
    gc.collect()
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
            torch.cuda.ipc_collect()
    except ImportError:
        pass
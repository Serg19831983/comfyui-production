import shutil, urllib.request
from pathlib import Path

for p in [
    Path(r"C:\AI_Models\unet\flux1-dev-bnb-nf4.safetensors"),
    Path(r"C:\AI_Models\diffusion_models\qwen_image_fp8_e4m3fn.safetensors"),
]:
    if p.exists():
        p.unlink()
        print(f"[CLEAN] {p.name}")

tea = Path(r"C:\AI_Project\ComfyUI\custom_nodes\ComfyUI-TeaCache")
if tea.exists():
    shutil.rmtree(tea, ignore_errors=True)
    print("[CLEAN] ComfyUI-TeaCache")

hf = "https://" + "huggingface.co/"
downloads = [
    (hf + "Isi99999/Frame-Interpolation/resolve/main/rife47.pth", Path(r"C:\AI_Project\ComfyUI\custom_nodes\ComfyUI-Frame-Interpolation\ckpts\rife\rife47.pth")),
    (hf + "kijai/MMAudio_safetensors/resolve/main/mmaudio_large_44k_v2_fp16.safetensors", Path(r"C:\AI_Models\mmaudio\mmaudio_large_44k_v2_fp16.safetensors")),
    (hf + "kijai/MMAudio_safetensors/resolve/main/mmaudio_vae_44k_fp16.safetensors", Path(r"C:\AI_Models\mmaudio\mmaudio_vae_44k_fp16.safetensors")),
    (hf + "kijai/MMAudio_safetensors/resolve/main/mmaudio_synchformer_fp16.safetensors", Path(r"C:\AI_Models\mmaudio\mmaudio_synchformer_fp16.safetensors")),
    (hf + "kijai/MMAudio_safetensors/resolve/main/apple_DFN5B-CLIP-ViT-H-14-384_fp16.safetensors", Path(r"C:\AI_Models\mmaudio\apple_DFN5B-CLIP-ViT-H-14-384_fp16.safetensors")),
]

for url, dst in downloads:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() and dst.stat().st_size > 1_000_000:
        print(f"[OK] {dst.name}")
        continue
    print(f"[DL] {dst.name}...")
    urllib.request.urlretrieve(url, dst)
    print(f"[DONE] {dst.name} ({dst.stat().st_size / 1e6:.1f} MB)")

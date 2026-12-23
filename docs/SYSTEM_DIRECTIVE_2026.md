# SYSTEM DIRECTIVE: EMPIRE STUDIO 2026 [NODE: DESKTOP-RIBA570]
- GPU: RTX 3060 12GB (Ampere sm_86, Driver 560.81, CUDA 12.6) | CPU: Ryzen 7 3700X | RAM: 48GB
- Canonical Python: C:\AI_Project\ComfyUI\venv_prod\Scripts\python.exe
- Services: 8188 (ComfyUI --fp32-vae --use-sage-attention --reserve-vram 1.5), 9000 (Hub), 8501 (Aider), 11434 (Ollama)
- Edge ADB Devices: Google Pixel 7 Pro / Samsung Galaxy S24 FE (SM-S721U1) -> /sdcard/Download/AI_Studio_2026
- Laws: Never --fp16-vae/--fast. Always wanBlockSwap (10..12) for 14B. RIFE 4.7 (float32) -> NVENC 1080p60 CQ 14.
- Protocol: INSPECT -> PATCH -> VERIFY. Max 25 lines per PS block via $env:TEMP\step.py (UTF-8 no BOM), ast.parse() check, full HTTPError tracebacks.

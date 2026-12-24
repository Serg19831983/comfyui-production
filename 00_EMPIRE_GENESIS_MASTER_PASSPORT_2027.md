# 🏛️ ГЕНЕРАЛЬНЫЙ МАСТЕР-ПАСПОРТ И АРХИТЕКТУРНЫЙ МАНИФЕСТ
## ПРОЕКТ: EMPIRE STUDIO / SABRINA OS v2027.1 (SOVEREIGN DISTRIBUTED AI)
**Узел-координатор:** DESKTOP-RIBA570 | **Дата фиксации:** 24.12.2026 | **Статус:** PRODUCTION BASELINE (0 ERRORS)
## 1. АППАРАТНЫЙ ФУНДАМЕНТ И ОКРУЖЕНИЕ
* **CPU / RAM:** AMD Ryzen 7 3700X (8 ядер / 16 потоков) + 48 GB DDR4 RAM (L2-пул для выгрузки слоёв).
* **GPU / CUDA:** NVIDIA GeForce RTX 3060 (12 GB GDDR6, Ampere sm_86, Driver 560.81, CUDA 12.6, PyTorch 2.14.1+cu126).
* **Канонический Python:** C:\AI_Project\ComfyUI\venv_prod\Scripts\python.exe (PYTHONUTF8=1, expandable_segments:True).
* **Мобильные узлы:** Samsung Galaxy S24 FE (SM-S721U1, Android 17 / One UI 9.0, 120Hz Lock, Termux + Shizuku RISH UID 2000) + Google Pixel 7 Pro.
## 2. ИНЖЕНЕРНЫЕ ПРОРЫВЫ КЛАСТЕРА
* **14B MoE в 12 ГБ VRAM (Zero-OOM):** Каскад Flux.1 Dev (Q4_K_S) -> Wan 2.2 MoE 14B (HighNoise + LowNoise Q6_K/Q4_K_M) с wanBlockSwap (blocks_to_swap=10), --fp32-vae и --use-sage-attention.
* **Бесшовное однодублевое кино (One-Take + Vision QC):** Покадровая сшивка (-sseof -0.08) с ИИ-критиком кадров (sabrina-2027 / gemma4-gpu) и авто-перегенерацией брака.
* **Автономный мастеринг 1080p 60FPS:** RIFE 4.7 (float32, batch_size=1) -> MMAudio V2 (large_44k_v2) -> FFmpeg libx264 (CRF 16, yuv420p) с авто-доставкой на смартфон.
* **Автономная фабрика 24/7:** EMPIRE_NIGHT_FACTORY + EMPIRE_AUTONOMOUS_SHOWRUNNER + Mobile Dashboard (localhost:9090).
## 3. ТОПОЛОГИЯ 8 МОСТОВ КЛАСТЕРА
1) 127.0.0.1:11434 - Ollama LLM (sabrina-2027:latest, gemma4-gpu, qwen2.5:14b)
2) 127.0.0.1:8188  - ComfyUI Production Engine (--fp32-vae --use-sage-attention --reserve-vram 1.5)
3) 127.0.0.1:9000  - Empire Studio Hub (FastAPI + SQLite WAL studio_jobs.db)
4) 127.0.0.1:9090  - Mobile Factory Dashboard (управление очередью и GPU с телефона)
5) 127.0.0.1:8501  - Aider Autonomous Web UI (venv_agents, запускается по требованию)
6) 127.0.0.1:7861  - Alamut JSON-RPC Bridge (C:\AI_Animation_Dashboard)
7) USB/Wi-Fi ADB   - Reverse (11434, 8188, 9000, 9090, 8501), SSH Forward 8022, доставка в /sdcard/Download/AI_Studio_2026
8) GitHub SSH      - Репозиторий Serg19831983/comfyui-production (ключ ed25519 DESKTOP-RIBA570)
## 4. ЖЕЛЕЗНЫЕ ИНВАРИАНТЫ ДЛЯ ВСЕХ БУДУЩИХ ИИ-СЕССИЙ
* Запрещено: системный Python310, --fp16-vae, ModelSamplingSD3 поверх GGUF, кодировка UTF-8 с BOM.
* Обязательно: keep_alive=0 в Ollama перед рендером, кодек libx264 (-crf 16 -pix_fmt yuv420p), адреса через localhost.
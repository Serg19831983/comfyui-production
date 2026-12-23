# 🏛️ ЕДИНЫЙ ГРАНД-МАСТЕР-ПАСПОРТ КЛАСТЕРА EMPIRE STUDIO / SABRINA 2027
**Статус:** ПРОДАКШН-ЭТАЛОН (VERIFIED & CLEAN) | **Дата фиксации:** 23.12.2026 23:56 | **Узел:** DESKTOP-RIBA570
## 1. АППАРАТНЫЙ ФУНДАМЕНТ И ОКРУЖЕНИЕ
* **Процессор и память:** AMD Ryzen 7 3700X (8 ядер / 16 потоков) | 48 GB DDR4 RAM.
* **Видеокарта и CUDA:** NVIDIA GeForce RTX 3060 (12 GB GDDR6, Ampere sm_86, Driver 560.81, CUDA 12.6, PyTorch 2.14.1+cu126).
* **Каноническая среда Python:** `C:\AI_Project\ComfyUI\venv_prod\Scripts\python.exe` (системный Python и старые venv запрещены).
* **Мобильные терминалы:** Samsung Galaxy S24 FE (`SM-S721U1`, Android 17 / One UI 9.0, 120Hz Lock) + Google Pixel 7 Pro (`Node-B`).
## 2. РЕЕСТР ВСЕХ МОСТОВ КЛАСТЕРА (7 ШЛЮЗОВ)
1. **Мост №1 - Ollama LLM (`127.0.0.1:11434`):** Мозг и режиссура (`sabrina-2027`, `sabrina-director-turbo`, `gemma4-gpu`, `qwen2.5:14b`).
2. **Мост №2 - ComfyUI Production (`127.0.0.1:8188`):** Графический движок (`--fp32-vae --use-sage-attention --reserve-vram 1.5`).
3. **Мост №3 - Empire Studio Hub (`127.0.0.1:9000`):** Главный FastAPI-оркестратор (`core\hub.py` + `data\studio_jobs.db`).
4. **Мост №4 - Aider Web UI (`127.0.0.1:8501`):** Автономный ИИ-программист (`venv_agents\Scripts\aider.exe`).
5. **Мост №5 - Alamut JSON-RPC (`127.0.0.1:7861`):** Шлюз веб-дашборда `C:\AI_Animation_Dashboard`.
6. **Мост №6 - ADB Reverse/Forward (`C:\AI_Project\bin\adb.exe`):** Проброс портов `11434, 8188, 9000, 8501` на смартфоны + `scrcpy`.
7. **Мост №7 - GitHub & SSH (`Serg19831983`):** Ключ `ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIO5pOrTkEB1R/CQcAw7H2sW/FgFWF+NrZ1EjURmrJj8T` + проброс SSH `8022` в Termux.
## 3. ЖЕЛЕЗНЫЕ ИНВАРИАНТЫ RTX 3060 12GB (ПРАВИЛА БЕЗ СБОЕВ)
* **Точность и внимание:** Строго `--fp32-vae` и `--use-sage-attention` (`--fp16-vae` и `ModelSamplingSD3` поверх GGUF запрещены).
* **Разгрузка 14B моделей:** Обязательная нода `wanBlockSwap` (`blocks_to_swap=10`) перед сэмплером (`dpmpp_2m`, `beta`, `steps=28`, `cfg=5.5`).
* **Интерполяция и звук:** `RIFE 4.7` строго `dtype="float32"`, `batch_size=1`, `torch_compile=False` -> `MMAudio V2` (`mmaudio_large_44k_v2.pth`).
* **Гигиена VRAM:** Перед каждым рендером обязателен вызов `purge_vram()` (`keep_alive=0` в Ollama + `/free` в ComfyUI + `torch.cuda.empty_cache()`).
* **Мастеринг:** `FFmpeg h264_nvenc` (`1920x1080`, `60 FPS`, `CQ 14`, битрейт `45M-65M`).
## 4. БАНК МОДЕЛЕЙ (C:\AI_Models) И КАТАЛОГИ ПРОЕКТА
* **Модели:** `flux1-dev-Q4_K_S.gguf`, `Wan2.2-I2V-A14B` (`Q6_K` High/Low), `Wan2.2-T2V-A14B` (`Q4_K_M`), `Lightx2v LoRA`, `MMAudio V2`, `4x-UltraSharp.pth`, `rife47.pth`.
* **Боевое ядро:** `C:\AI_Project\comfyui-production` (все 11 файлов ядра очищены от UTF-8 BOM, синтаксис проверен `ast.parse()`).
* **Единый выход ПК:** `C:\AI_Project\comfyui-production\output` | **Единый выход смартфона:** `/sdcard/Download/AI_Studio_2026`.
* **Холодный карантин легаси:** `C:\_COLD_VAULT_LEGACY` и `C:\AI_Project\_COLD_LEGACY_ARCHIVE` (7864 старых дампа изолированы).
## 5. ИТОГОВЫЙ СТАТУС ЗАКРЫТИЯ ДНЯ (23.12.2026)
* [x] Все 4 рабочих моста (`11434`, `8188`, `9000`, `8501`) проверены и синхронизированы.
* [x] Вычищены все паразитные сигнатуры `UTF-8 BOM` (счётчик ошибок кодировки = `0`).
* [x] Унифицированы пути вывода ПК и доставки на S24 FE / Pixel 7 Pro.
* [x] Сформирован стерильный контур для переноса на любой новый ПК (`comfyui-production` + `C:\AI_Models`).
## 6. АРХИТЕКТУРНЫЕ ПРОРЫВЫ И ИНЖЕНЕРНЫЕ ДОСТИЖЕНИЯ (GLOBAL BENCHMARK)
* **Локальный кино-рендер 14B MoE в 12 ГБ VRAM:** Реализован двухэтапный каскад `Flux.1 Dev Q4_K_S` -> `Wan 2.2 MoE 14B (HighNoise + LowNoise Q6_K/Q4_K_M)` с динамической выгрузкой блоков (`wanBlockSwap=10`), `FP32 VAE` и `SageAttention` на RTX 3060 12GB без единого сбоя Out-Of-Memory.
* **Полный автономный аудиовизуальный мастеринг 1080p 60FPS:** Интегрирован сквозной конвейер интерполяции кадров (`RIFE 4.7 float32`), генерации синхронизированного пространственного звука (`MMAudio V2 large_44k_v2`) и аппаратного кодирования `FFmpeg h264_nvenc` (`CQ 14`, 45-65 Мбит/с) в один клик.
* **Единый оркестратор очереди с нулевой потерей контекста:** Разработан FastAPI-хаб `EMPIRE STUDIO 2026` (`core\hub.py` + SQLite WAL `studio_jobs.db`) с автоматической режиссурой промптов через LLM (`sabrina-director-turbo` / `gemma4-gpu`), покадровой сшивкой сцен и мгновенной авто-доставкой готовых фильмов на смартфон по USB ADB.
* **Мобильный суперкомпьютер на Samsung S24 FE (Android 17 / One UI 9.0) и Pixel 7 Pro:** Настроено привилегированное окружение Termux + Shizuku (`RISH`), жёсткая фиксация 120 Гц, AOT-компиляция системных пакетов (`speed`), аппаратное ускорение `Termux-X11 + VirGL` и локальный запуск LLM прямо на смартфоне.
* **Распределённая 7-мостовая топология и автономные ИИ-агенты:** Объединены вычислительные мощности ПК, мобильных узлов и облачных репозиториев (`GitHub SSH ed25519`, `Aider Web UI 8501`, `gemma_agent.py` с прямым исполнением PowerShell-инструментов и строгой гигиеной VRAM `keep_alive=0`).
* **Абсолютная портативность и стерильность кода:** Создан переносимый эталон кластера (`comfyui-production` + `C:\AI_Models`), полностью очищенный от `UTF-8 BOM` и легаси-дубликатов, готовый к развёртыванию на любом новом ПК за считанные минуты.
@echo off
chcp 65001 >nul
title EMPIRE STUDIO / SABRINA OS 2027 - COMMAND CENTER
set PY=C:\AI_Project\ComfyUI\venv_prod\Scripts\python.exe
set DIR=C:\AI_Project\comfyui-production
:MENU
cls
echo ============================================================================
echo        EMPIRE STUDIO / SABRINA OS v2027.1 - ЕДИНЫЙ КОМАНДНЫЙ ЦЕНТР
echo ============================================================================
echo  [1] ГОЛОСОВОЙ КОМАНДИР САБРИНЫ (Hands-Free Voice + LLM + Рендер)
echo  [2] TELEGRAM-ШЛЮЗ AI CINEMA SAAS (Удалённый рендер с телефона)
echo  [3] DEALRADAR ADAPTIVE RANKING (ИИ-поиск выгодных лотов OLX UA)
echo  [4] ENTERPRISE FARM + 4K АПСКЕЙЛЕР (Синхронизация S24 FE / Pixel + 4K60)
echo  [5] МОБИЛЬНЫЙ ДАШБОРД ФАБРИКИ 24/7 (Открыть http://localhost:9090)
echo  [6] ДИРЕКТОР КОРОТКОМЕТРАЖЕК (Автономный рендер с Vision-критиком)
echo  [7] СИНХРОНИЗАЦИЯ И ЗАЩИТА GITHUB (Commit + Push в main)
echo  [8] АВАРИЙНАЯ ОЧИСТКА VRAM (Выгрузка Ollama + Сброс ComfyUI)
echo  [0] ВЫХОД
echo ============================================================================
set /p ch=Выберите модуль [0-8]: 
if "%ch%"=="1" start "SABRINA VOICE" "%PY%" "%DIR%\scripts\SABRINA_VOICE_COMMANDER.py" & goto MENU
if "%ch%"=="2" start "EMPIRE TG SAAS" "%PY%" "%DIR%\scripts\EMPIRE_TELEGRAM_GATEWAY.py" & goto MENU
if "%ch%"=="3" start "DEALRADAR AI" "%PY%" "%DIR%\scripts\EMPIRE_DEALRADAR_SCANNER.py" & goto MENU
if "%ch%"=="4" "%PY%" "%DIR%\scripts\EMPIRE_ENTERPRISE_FARM.py" & pause & goto MENU
if "%ch%"=="5" start http://localhost:9090 & goto MENU
if "%ch%"=="6" start "EMPIRE VISION DIRECTOR" "%PY%" "%DIR%\scripts\EMPIRE_VISION_DIRECTOR.py" & goto MENU
if "%ch%"=="7" cd /d "%DIR%" & git add . & git commit -m "Sync from Command Center" & git push -u origin main & pause & goto MENU
if "%ch%"=="8" curl -s -X POST http://localhost:9000/purge & echo. & echo [OK] VRAM очищена! & pause & goto MENU
if "%ch%"=="0" exit
goto MENU
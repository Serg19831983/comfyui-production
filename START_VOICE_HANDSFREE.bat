@echo off
title SABRINA VOICE HANDSFREE BRIDGE
cd /d C:\AI_Project\comfyui-production
start "" /min ollama serve
timeout /t 3 /nobreak >nul
:loop
C:\AI_Project\comfyui-production\venv_voice\Scripts\python.exe C:\AI_Project\comfyui-production\core\voice_bridge.py
timeout /t 2 /nobreak >nul
goto loop
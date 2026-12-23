#!/data/data/com.termux/files/usr/bin/bash
clear
echo "=== EMPIRE STUDIO 2027 [S24 FE REMOTE] ==="
echo "1. Статус RTX 3060 и мостов"
echo "2. Запустить шедевр (1080p60 + MMAudio V2)"
echo "3. Очистить VRAM (Ollama + ComfyUI)"
read -p "Выбор [1-3]: " c
case $c in
  1) curl -s http://127.0.0 | python3 -m json.tool ;;
  2) read -p "Промпт: " p; curl -s -X POST http://127.0.0 -d "prompt=$p&mode=video&use_audio=1" ;;
  3) curl -s -X POST http://127.0.0 ;;
esac
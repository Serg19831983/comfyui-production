Set-Location "C:\AI_Project\comfyui-production"
$env:PYTORCH_CUDA_ALLOC_CONF = "expandable_segments:True"
if (-not (Get-NetTCPConnection -LocalPort 11434 -State Listen -EA 0)) { Start-Process "ollama" "serve" -WindowStyle Hidden }
if (-not (Get-NetTCPConnection -LocalPort 8188 -State Listen -EA 0)) {
    Start-Process "C:\AI_Project\ComfyUI\venv_prod\Scripts\python.exe" "main.py --listen 127.0.0.1 --port 8188 --fp32-vae --use-sage-attention --reserve-vram 1.5" -WorkingDirectory "C:\AI_Project\ComfyUI" -WindowStyle Minimized
}
if (-not (Get-NetTCPConnection -LocalPort 9000 -State Listen -EA 0)) {
    Start-Process "C:\AI_Project\ComfyUI\venv_prod\Scripts\python.exe" "core\hub.py" -WorkingDirectory "C:\AI_Project\comfyui-production" -WindowStyle Minimized
}
if (-not (Get-NetTCPConnection -LocalPort 8501 -State Listen -EA 0)) {
    Start-Process "C:\AI_Project\venv_agents\Scripts\aider.exe" "--gui --port 8501 --no-browser" -WorkingDirectory "C:\AI_Project" -WindowStyle Minimized
}
$devs = (& "C:\AI_Project\bin\adb.exe" devices) | Select-String "\tdevice$" | ForEach-Object { ($_ -split "\t")[0] }
foreach ($d in $devs) {
    foreach ($p in @(11434, 8188, 9000, 8501)) { & "C:\AI_Project\bin\adb.exe" -s $d reverse "tcp:$p" "tcp:$p" | Out-Null }
    & "C:\AI_Project\bin\adb.exe" -s $d forward tcp:8022 tcp:8022 | Out-Null
}
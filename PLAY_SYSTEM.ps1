$ErrorActionPreference = "SilentlyContinue"
$Comfy = "C:\AI_Project\ComfyUI"
$Repo  = "C:\AI_Project\comfyui-production"
$Py    = "$Comfy\venv_prod\Scripts\python.exe"
$env:PATH = "C:\AI_Project\bin;" + $env:PATH
$env:PYTORCH_CUDA_ALLOC_CONF = "expandable_segments:True,max_split_size_mb:512"
function Test-Port([int]$p) {
    $c = New-Object System.Net.Sockets.TcpClient
    try {
        $ar = $c.BeginConnect("127.0.0.1", $p, $null, $null)
        if ($ar.AsyncWaitHandle.WaitOne(500, $false) -and $c.Connected) { $c.EndConnect($ar); $c.Close(); return $true }
        $c.Close(); return $false
    } catch { return $false }
}
while ($true) {
    if (-not (Test-Port 8188)) {
        Start-Process $Py @("$Comfy\main.py","--listen","127.0.0.1","--port","8188","--fp32-vae","--use-sage-attention","--reserve-vram","1.5") -WorkingDirectory $Comfy -WindowStyle Minimized
        Start-Sleep 8
    }
    if (-not (Test-Port 9000)) {
        Start-Process $Py @("$Repo\core\hub.py") -WorkingDirectory $Repo -WindowStyle Minimized
        Start-Sleep 3
    }
    Start-Sleep 5
}

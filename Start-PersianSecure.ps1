$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$runtime = Join-Path $PSScriptRoot '.runtime'
New-Item -ItemType Directory -Path $runtime -Force | Out-Null
$python = Join-Path $PSScriptRoot 'backend\.venv\Scripts\python.exe'
$node = Join-Path $runtime 'node.exe'
if (!(Test-Path $node)) { $node = (Get-Command node.exe -ErrorAction Stop).Source }
$packages = Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Packages'
function Find-Program($name, $package) {
    $command = Get-Command $name -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    $file = Get-ChildItem $packages -Directory -Filter "$package*" | Get-ChildItem -Recurse -Filter $name -File | Select-Object -First 1
    if (!$file) { throw "Missing prerequisite: $name" }
    return $file.FullName
}
$redis = Find-Program 'redis-server.exe' 'taizod1024.redis-windows-fork'
$media = Find-Program 'mediamtx.exe' 'bluenviron.mediamtx'
$ffmpeg = Join-Path $runtime 'ffmpeg.exe'
try { $ffmpeg = Find-Program 'ffmpeg.exe' 'Gyan.FFmpeg' } catch { if (!(Test-Path $ffmpeg)) { throw } }
$env:Path = "$(Split-Path $ffmpeg);$env:Path"
$env:POSTGRES_HOST = ' '
$env:REDIS_URL = 'redis://127.0.0.1:6379/0'
$env:DJANGO_ALLOWED_HOSTS = 'localhost,127.0.0.1'
$env:MEDIAMTX_API_URL = 'http://127.0.0.1:9997'
$env:MEDIAMTX_RTSP_HOST = '127.0.0.1'
$env:RECORDINGS_DIR = (Join-Path $PSScriptRoot 'recordings').Replace('\','/')
New-Item $env:RECORDINGS_DIR -ItemType Directory -Force | Out-Null
function Start-ServiceProcess($name,$exe,$arguments,$directory) {
    Start-Process -FilePath $exe -ArgumentList $arguments -WorkingDirectory $directory -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $runtime "$name.log") -RedirectStandardError (Join-Path $runtime "$name.error.log")
}
foreach ($port in 6379,9997,8000,5173) {
    if (Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue |
        Where-Object OwningProcess -gt 0) { throw "Port $port is already in use." }
}
# An explicit local setting overrides the compose .env values.
$env:DJANGO_SETTINGS_MODULE = 'config.settings_windows'
$env:LIVE_ANALYTICS_ENABLED = 'true'
$env:MTX_RTMP = 'no'
$env:MTX_SRT = 'no'
$env:MTX_MOQ = 'no'
$env:MTX_APIADDRESS = '127.0.0.1:9997'
$env:MTX_RTSPADDRESS = '127.0.0.1:8554'
$env:MTX_HLSADDRESS = '127.0.0.1:8888'
$env:MTX_WEBRTCADDRESS = '127.0.0.1:8889'
$env:MTX_WEBRTCLOCALUDPADDRESS = '127.0.0.1:8189'
$env:MTX_WEBRTCADDITIONALHOSTS = '127.0.0.1'
$children = @()
try {
    $children += Start-ServiceProcess redis $redis '--bind 127.0.0.1 --port 6379' $runtime
    $children += Start-ServiceProcess media $media 'media_server\mediamtx.yml' $PSScriptRoot
    & $python backend/manage.py migrate --noinput
    if ($LASTEXITCODE) { throw 'Database migrations failed.' }
    & $python backend/manage.py seed_demo
    if ($LASTEXITCODE) { throw 'Database initialization failed.' }
    & $python backend/manage.py shell -c "from apps.cameras.tasks import resync_all_paths; resync_all_paths()"
    $backend = Join-Path $PSScriptRoot 'backend'
    $children += Start-ServiceProcess backend $python '-m uvicorn config.asgi:application --host 127.0.0.1 --port 8000' $backend
    $children += Start-ServiceProcess worker $python '-m celery -A config worker --pool solo -l info' $backend
    $children += Start-ServiceProcess beat $python '-m celery -A config beat -l info' $backend
    $children += Start-ServiceProcess analytics $python '-u manage.py run_live_analytics' $backend
    $children += Start-ServiceProcess frontend $node 'node_modules/vite/bin/vite.js --host 127.0.0.1 --strictPort' (Join-Path $PSScriptRoot 'frontend')
    $demo = & $python backend/manage.py shell -c "from django.conf import settings; print(settings.VMS_DEMO_MODE)"
    if ($demo -eq 'True') {
        $children += Start-ServiceProcess test-video $ffmpeg '-v warning -re -f lavfi -i testsrc2=size=640x360:rate=15 -c:v libx264 -preset ultrafast -tune zerolatency -g 30 -pix_fmt yuv420p -f rtsp -rtsp_transport tcp rtsp://127.0.0.1:8554/test_video' $runtime
    }
    Write-Output 'PersianSecure: http://127.0.0.1:5173/'
    while ($true) {
        foreach ($child in $children) {
            if ($child.HasExited) { throw "A process exited. See $runtime for logs." }
        }
        Start-Sleep -Seconds 2
    }
} finally {
    foreach ($child in $children) { Stop-Process -Id $child.Id -ErrorAction SilentlyContinue }
}

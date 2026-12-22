# Installs Animora Studio inside this folder (Windows 10/11). Nothing outside the folder is changed. Safe to run again.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
Set-Location (Join-Path $PSScriptRoot '..')
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$version = '0.11.32'
if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64') { $t = 'aarch64-pc-windows-msvc'; $sum = 'a7427ea0440bb826b6716d1837ff3d173b8e7d496cb09ee8f456b4e023a2fdcd' }
else { $t = 'x86_64-pc-windows-msvc'; $sum = 'acfde570451cfdb8689fa159a138ee805ba4e241c466432750302c86254b0984' }
function Step($cmd, [string[]]$list) { & $cmd @list; if ($LASTEXITCODE) { throw "This step failed: $cmd $($list -join ' ')" } }
$free = [math]::Floor((Get-Item .).PSDrive.Free / 1GB)
if (-not (Test-Path .venv) -and $free -lt 8) { throw "The installation needs about 4 GB, plus room for films. Only $free GB is free. Please free at least 8 GB first." }
New-Item -ItemType Directory -Force .tools | Out-Null
$env:UV_CACHE_DIR = "$PWD\.tools\cache"; $env:UV_PYTHON_INSTALL_DIR = "$PWD\.tools\python"; $env:UV_NO_CONFIG = '1'; $env:UV_PYTHON_INSTALL_BIN = '0'; $env:UV_PYTHON_INSTALL_REGISTRY = '0'
$uv = ".tools\uv-$version.exe"
if (-not (Test-Path $uv)) {
  Write-Host '1/4  Getting the installer tool'
  Invoke-WebRequest -UseBasicParsing "https://github.com/astral-sh/uv/releases/download/$version/uv-$t.zip" -OutFile .tools\uv.zip
  if ((Get-FileHash .tools\uv.zip -Algorithm SHA256).Hash.ToLower() -ne $sum) { Remove-Item .tools\uv.zip; throw 'The download is damaged (wrong checksum). Please run the installer again.' }
  Expand-Archive .tools\uv.zip .tools\uv -Force
  Move-Item .tools\uv\uv.exe $uv; Remove-Item -Recurse .tools\uv, .tools\uv.zip
}
Write-Host '2/4  Python 3.13 (kept inside this folder)'
Step $uv @('python', 'install', '3.13')
if (-not (Test-Path .venv\Scripts\python.exe)) { Step $uv @('venv', '.venv', '--python', '3.13', '--managed-python') }
Write-Host '3/4  Engines: drawing, Blender, voices, FFmpeg (about 1 GB)'
Step $uv @('pip', 'sync', 'requirements.txt', '--python', '.venv\Scripts\python.exe', '--require-hashes', '--only-binary', ':all:')
Remove-Item -Recurse -Force .tools\cache -ErrorAction SilentlyContinue
Write-Host '4/4  Voices, lip sync and a test render'
Step .venv\Scripts\python.exe (@('scripts\setup.py') + $args)

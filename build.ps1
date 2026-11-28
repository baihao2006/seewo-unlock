# build.ps1 -- package unlock.py into a single windowed exe with PyInstaller.
# Output: dist\SeewoUnlock.exe
#
# Usage:  powershell -ExecutionPolicy Bypass -File .\build.ps1 [-Console] [-Clean]
[CmdletBinding()]
param(
    [switch]$Console,
    [switch]$Clean
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Definition
Set-Location $root

if (-not (Test-Path "assets\app.ico")) {
    python tools\make_icon.py
    if ($LASTEXITCODE -ne 0) { throw "icon generation failed" }
}

if ($Clean) {
    Remove-Item -Recurse -Force build, dist -ErrorAction SilentlyContinue
    Remove-Item -Force SeewoUnlock.spec -ErrorAction SilentlyContinue
}

$modeFlag = "--noconsole"
if ($Console) { $modeFlag = "--console" }

$pyArgs = @(
    "-m", "PyInstaller",
    "--noconfirm", "--onefile", $modeFlag,
    "--name", "SeewoUnlock",
    "--icon", "assets\app.ico",
    "--hidden-import", "pystray._win32",
    "--hidden-import", "PIL.ImageDraw",
    "--hidden-import", "PIL.Image",
    "--exclude-module", "tkinter",
    "--exclude-module", "unittest",
    "unlock.py"
)

& python @pyArgs
if ($LASTEXITCODE -ne 0) { throw ("PyInstaller failed, exit code " + $LASTEXITCODE) }

$exe = Join-Path $root "dist\SeewoUnlock.exe"
$fi = Get-Item $exe
Write-Host ("OK  {0}  ({1:N0} bytes)" -f $fi.FullName, $fi.Length)
Write-Host "Next: run as administrator   .\dist\SeewoUnlock.exe --install"
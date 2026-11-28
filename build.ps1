# build.ps1 -- package unlock.py into a single windowed exe with PyInstaller.
# Output: dist\SeewoUnlock.exe
#
# Usage:  powershell -ExecutionPolicy Bypass -File .\build.ps1 [-Console] [-Clean] [-RegenIcon]
[CmdletBinding()]
param(
    [switch]$Console,
    [switch]$Clean,
    [switch]$RegenIcon
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Definition
Set-Location $root

if ($RegenIcon -or -not (Test-Path "assets\app.ico")) {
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
    "--add-data", "assets\app.ico;assets",
    "--hidden-import", "pystray._win32",
    "--hidden-import", "PIL.ImageDraw",
    "--hidden-import", "PIL.Image",
    "--hidden-import", "PIL.ImageFilter",
    "--hidden-import", "PIL.ImageEnhance",
    "--hidden-import", "PIL.ImageChops",
    "--hidden-import", "PIL.ImageTk",
    "--hidden-import", "seewo_unlock.ui",
    "--hidden-import", "seewo_unlock.ui.app",
    "--hidden-import", "seewo_unlock.ui.glass",
    "--hidden-import", "seewo_unlock.ui.icon",
    "--hidden-import", "seewo_unlock.ui.renderer",
    "--hidden-import", "seewo_unlock.ui.widgets",
    "--exclude-module", "unittest",
    "--exclude-module", "numpy",
    "--exclude-module", "scipy",
    "--exclude-module", "pandas",
    "--exclude-module", "matplotlib",
    "--exclude-module", "lxml",
    "--exclude-module", "yaml",
    "--exclude-module", "aiohttp",
    "--exclude-module", "flask",
    "--exclude-module", "pypdf",
    "--exclude-module", "fitz",
    "--exclude-module", "pptx",
    "--exclude-module", "requests",
    "--exclude-module", "urllib3",
    "--exclude-module", "bs4",
    "unlock.py"
)

& python @pyArgs
if ($LASTEXITCODE -ne 0) { throw ("PyInstaller failed, exit code " + $LASTEXITCODE) }

$exe = Join-Path $root "dist\SeewoUnlock.exe"
$fi = Get-Item $exe
Write-Host ("OK  {0}  ({1:N0} bytes)" -f $fi.FullName, $fi.Length)
Write-Host "Next: run as administrator   .\dist\SeewoUnlock.exe --install"
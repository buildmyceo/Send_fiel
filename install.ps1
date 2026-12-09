# QRDrop Installer for Windows (PowerShell)
# Installs QRDrop to %LOCALAPPDATA%\QRDrop and registers the global `send` command.

$ErrorActionPreference = "Stop"

$InstallDir = if ($env:QRDROP_HOME) { $env:QRDROP_HOME } else { Join-Path $env:LOCALAPPDATA "QRDrop" }
$BinDir = Join-Path $InstallDir "bin"
$Repo = if ($env:QRDROP_REPO) { $env:QRDROP_REPO } else { "buildmyceo/Send_fiel" }
$Branch = if ($env:QRDROP_BRANCH) { $env:QRDROP_BRANCH } else { "main" }
$DownloadUrl = if ($env:QRDROP_DOWNLOAD_URL) { $env:QRDROP_DOWNLOAD_URL } else { "https://github.com/$Repo/archive/refs/heads/$Branch.zip" }

function Show-WelcomeBanner {
    $art = @(
        '  ____  _____ _   _ ____         _____ ___ _____ _     ',
        ' / ___|| ____| \ | |  _ \       |  ___|_ _| ____| |    ',
        ' \___ \|  _| |  \| | | | |      | |_   | ||  _| | |    ',
        '  ___) | |___| |\  | |_| |      |  _|  | || |___| |___ ',
        ' |____/|_____|_| \_|____/ _____ |_|   |___|_____|_____|',
        '                         |_____|                       '
    )
    $colors = @("Cyan", "Blue", "Magenta", "Yellow", "Green", "Cyan", "Magenta")

    if ([Console]::IsOutputRedirected) {
        Write-Host ""
        Write-Host "  W E L C O M E   T O"
        foreach ($line in $art) { Write-Host $line }
        Write-Host ""
        return
    }

    $top = $Host.UI.RawUI.CursorPosition.Y
    Write-Host ""
    $startY = $Host.UI.RawUI.CursorPosition.Y
    for ($frame = 0; $frame -lt 8; $frame++) {
        try {
            $Host.UI.RawUI.CursorPosition = New-Object System.Management.Automation.Host.Coordinates(0, $startY)
        } catch {}
        Write-Host ("  W E L C O M E   T O") -ForegroundColor $colors[$frame % $colors.Length]
        for ($i = 0; $i -lt $art.Length; $i++) {
            Write-Host $art[$i] -ForegroundColor $colors[($i + $frame) % $colors.Length]
        }
        Start-Sleep -Milliseconds 75
    }
    Write-Host ""
}

Show-WelcomeBanner
Write-Host "==> Installing Send_fiel (QRDrop)..." -ForegroundColor Cyan

$HasPy = (Get-Command py -ErrorAction SilentlyContinue) -or (Get-Command python -ErrorAction SilentlyContinue)
if (-not $HasPy) {
    Write-Error "Python 3 is required. Download it from https://www.python.org/downloads/ and check 'Add Python to PATH'."
    exit 1
}

$SrcDir = $null
if ($PSScriptRoot -and (Test-Path (Join-Path $PSScriptRoot "qrdrop.py"))) {
    $SrcDir = $PSScriptRoot
}

$TmpDir = $null
try {
    if (-not $SrcDir) {
        $TmpDir = Join-Path ([System.IO.Path]::GetTempPath()) ("qrdrop_" + [guid]::NewGuid().ToString("N"))
        New-Item -ItemType Directory -Path $TmpDir | Out-Null
        $ZipPath = Join-Path $TmpDir "qrdrop.zip"
        $ExtractDir = Join-Path $TmpDir "extracted"
        Write-Host "==> Downloading QRDrop from GitHub ($DownloadUrl)..." -ForegroundColor Cyan
        Invoke-WebRequest -Uri $DownloadUrl -OutFile $ZipPath -UseBasicParsing
        Expand-Archive -Path $ZipPath -DestinationPath $ExtractDir -Force
        if (Test-Path (Join-Path $ExtractDir "qrdrop.py")) {
            $SrcDir = $ExtractDir
        } else {
            $Found = Get-ChildItem -Path $ExtractDir -Filter "qrdrop.py" -Recurse | Select-Object -First 1
            if ($Found) { $SrcDir = $Found.DirectoryName }
        }
        if (-not $SrcDir) {
            Write-Error "Downloaded archive did not contain qrdrop.py."
            exit 1
        }
    }

    if (Test-Path $InstallDir) { Remove-Item -Path $InstallDir -Recurse -Force }
    New-Item -ItemType Directory -Path $InstallDir | Out-Null
    New-Item -ItemType Directory -Path $BinDir | Out-Null

    Copy-Item (Join-Path $SrcDir "qrdrop.py") $InstallDir -Force
    Copy-Item (Join-Path $SrcDir "qr_gen.py") $InstallDir -Force
    Copy-Item (Join-Path $SrcDir "web") (Join-Path $InstallDir "web") -Recurse -Force

    $SendCmd = @"
@echo off
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 "%~dp0..\qrdrop.py" %*
  exit /b %errorlevel%
)
python "%~dp0..\qrdrop.py" %*
"@
    Set-Content -Path (Join-Path $BinDir "send.cmd") -Value $SendCmd -Encoding ASCII

    $UserPath = [Environment]::GetEnvironmentVariable("Path", "User")
    if (-not $UserPath) { $UserPath = "" }
    $Parts = $UserPath -split ";" | Where-Object { $_ -ne "" }
    if ($Parts -notcontains $BinDir) {
        $NewPath = ($Parts + $BinDir) -join ";"
        [Environment]::SetEnvironmentVariable("Path", $NewPath, "User")
        $env:Path = "$env:Path;$BinDir"
    }

    Write-Host ""
    Write-Host "Welcome to Send_fiel — installed successfully!" -ForegroundColor Green
    Write-Host "  Installed to : $InstallDir"
    Write-Host "  Command      : $BinDir\send.cmd"
    Write-Host ""
    Write-Host "Open a new terminal and type 'send' anytime!"
}
finally {
    if ($TmpDir -and (Test-Path $TmpDir)) {
        Remove-Item -Path $TmpDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}

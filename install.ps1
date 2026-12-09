# Send_file (QRDrop) Installer for Windows (PowerShell)
# Installs Send_file to %LOCALAPPDATA%\QRDrop, finds or downloads the latest
# Python 3 runtime (bypassing the Microsoft Store stub), and registers `send`.

$ErrorActionPreference = "Stop"
try {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
} catch {}

$InstallDir = if ($env:QRDROP_HOME) { $env:QRDROP_HOME } else { Join-Path $env:LOCALAPPDATA "QRDrop" }
$BinDir = Join-Path $InstallDir "bin"
$RuntimeDir = Join-Path $InstallDir "runtime"
$Repo = if ($env:QRDROP_REPO) { $env:QRDROP_REPO } else { "buildmyceo/Send_fiel" }
$Branch = if ($env:QRDROP_BRANCH) { $env:QRDROP_BRANCH } else { "main" }
$DownloadUrl = if ($env:QRDROP_DOWNLOAD_URL) { $env:QRDROP_DOWNLOAD_URL } else { "https://github.com/$Repo/archive/refs/heads/$Branch.zip" }

function Show-WelcomeBanner {
    $art = @(
        '  ____  _____ _   _ ____         _____ ___ _     _____ ',
        ' / ___|| ____| \ | |  _ \       |  ___|_ _| |   | ____|',
        ' \___ \|  _| |  \| | | | |      | |_   | || |   |  _|  ',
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

function Test-RealPython {
    param(
        [string]$ExePath,
        [string[]]$ExtraArgs = @()
    )
    if (-not $ExePath) { return $null }
    if ($ExePath -like "*\Microsoft\WindowsApps\*") { return $null }
    if (-not (Test-Path $ExePath)) { return $null }

    $prevPref = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $allArgs = $ExtraArgs + @("-c", "import sys, http.server, zipfile; assert sys.version_info >= (3, 8); print(sys.executable)")
        $out = & $ExePath @allArgs 2>$null
        if ($LASTEXITCODE -eq 0 -and $out) {
            $resolved = ($out | Select-Object -Last 1).ToString().Trim()
            if ($resolved -and (Test-Path $resolved) -and ($resolved -notlike "*\Microsoft\WindowsApps\*")) {
                return $resolved
            }
        }
    } catch {
    } finally {
        $ErrorActionPreference = $prevPref
    }
    return $null
}

function Find-RealPython {
    param([string]$LocalRuntimeDir)

    # 1. Previously downloaded portable runtime
    $bundled = Join-Path $LocalRuntimeDir "python.exe"
    $ok = Test-RealPython $bundled
    if ($ok) { return $ok }

    # 2. Windows Python Launcher (py -3)
    $pyCmd = Get-Command py -ErrorAction SilentlyContinue
    if ($pyCmd -and $pyCmd.Source) {
        $ok = Test-RealPython $pyCmd.Source @("-3")
        if ($ok) { return $ok }
    }

    # 3. Real python / python3 executables on PATH (never WindowsApps store stub)
    foreach ($name in @("python3", "python")) {
        $cmds = Get-Command $name -All -ErrorAction SilentlyContinue
        foreach ($cmd in $cmds) {
            if ($cmd.Source) {
                $ok = Test-RealPython $cmd.Source
                if ($ok) { return $ok }
            }
        }
    }

    # 4. Standard Windows Python installation directories (even when not on PATH)
    $patterns = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Python\Python3*\python.exe"),
        (Join-Path $env:ProgramFiles "Python3*\python.exe"),
        "C:\Python3*\python.exe",
        (Join-Path $env:USERPROFILE "miniconda3\python.exe"),
        (Join-Path $env:USERPROFILE "anaconda3\python.exe"),
        (Join-Path $env:USERPROFILE "scoop\apps\python\current\python.exe")
    )
    if (${env:ProgramFiles(x86)}) {
        $patterns += (Join-Path ${env:ProgramFiles(x86)} "Python3*\python.exe")
    }
    foreach ($pat in $patterns) {
        $foundExes = Get-ChildItem -Path $pat -ErrorAction SilentlyContinue | Sort-Object FullName -Descending
        foreach ($item in $foundExes) {
            $ok = Test-RealPython $item.FullName
            if ($ok) { return $ok }
        }
    }
    return $null
}

function Get-LatestPythonVersion {
    $fallback = "3.15.3"
    try {
        $resp = Invoke-WebRequest -Uri "https://www.python.org/downloads/windows/" -UseBasicParsing -TimeoutSec 10
        if ($resp.Content -match "Latest Python 3 Release - Python (3\.\d+\.\d+)") {
            return $Matches[1]
        }
    } catch {}
    return $fallback
}

function Install-LatestPortablePython {
    param(
        [string]$TargetRuntimeDir,
        [string]$TempRoot
    )
    $arch = "amd64"
    if ($env:PROCESSOR_ARCHITECTURE -eq "ARM64") {
        $arch = "arm64"
    } elseif (-not [Environment]::Is64BitOperatingSystem) {
        $arch = "win32"
    }

    $pyVer = Get-LatestPythonVersion
    $pyUrl = "https://www.python.org/ftp/python/$pyVer/python-$pyVer-embed-$arch.zip"
    $pyZip = Join-Path $TempRoot "python-embed.zip"

    Write-Host "==> Python 3 not found. Downloading latest Python $pyVer ($arch)..." -ForegroundColor Yellow
    try {
        Invoke-WebRequest -Uri $pyUrl -OutFile $pyZip -UseBasicParsing
    } catch {
        $pyVer = "3.15.3"
        $pyUrl = "https://www.python.org/ftp/python/$pyVer/python-$pyVer-embed-$arch.zip"
        Invoke-WebRequest -Uri $pyUrl -OutFile $pyZip -UseBasicParsing
    }

    if (Test-Path $TargetRuntimeDir) {
        Remove-Item -Path $TargetRuntimeDir -Recurse -Force
    }
    New-Item -ItemType Directory -Path $TargetRuntimeDir -Force | Out-Null
    Expand-Archive -Path $pyZip -DestinationPath $TargetRuntimeDir -Force

    # Configure ._pth for ANY Python version so runtime\python.exe can import qr_gen.py in parent folder
    $pthFiles = Get-ChildItem -Path $TargetRuntimeDir -Filter "python*._pth" -ErrorAction SilentlyContinue
    foreach ($pf in $pthFiles) {
        $content = Get-Content -Path $pf.FullName -Raw
        if ($content -notmatch "(?m)^\.\.$") {
            Add-Content -Path $pf.FullName -Value ".." -Encoding ASCII
        }
    }

    $exe = Join-Path $TargetRuntimeDir "python.exe"
    $ok = Test-RealPython $exe
    if (-not $ok) {
        throw "Portable Python $pyVer setup failed at $exe"
    }
    Write-Host "==> Python $pyVer runtime ready!" -ForegroundColor Green
    return $ok
}

Show-WelcomeBanner
Write-Host "==> Installing Send_file..." -ForegroundColor Cyan

$SrcDir = $null
if ($PSScriptRoot -and (Test-Path (Join-Path $PSScriptRoot "qrdrop.py"))) {
    $SrcDir = $PSScriptRoot
}

$TmpDir = Join-Path ([System.IO.Path]::GetTempPath()) ("qrdrop_" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $TmpDir | Out-Null

try {
    if (-not $SrcDir) {
        $ZipPath = Join-Path $TmpDir "qrdrop.zip"
        $ExtractDir = Join-Path $TmpDir "extracted"
        Write-Host "==> Downloading Send_file from GitHub ($DownloadUrl)..." -ForegroundColor Cyan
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

    New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null
    New-Item -ItemType Directory -Path $BinDir -Force | Out-Null

    Copy-Item (Join-Path $SrcDir "qrdrop.py") $InstallDir -Force
    Copy-Item (Join-Path $SrcDir "qr_gen.py") $InstallDir -Force
    $WebDest = Join-Path $InstallDir "web"
    if (Test-Path $WebDest) { Remove-Item -Path $WebDest -Recurse -Force }
    Copy-Item (Join-Path $SrcDir "web") $WebDest -Recurse -Force

    $PythonExe = Find-RealPython -LocalRuntimeDir $RuntimeDir
    if (-not $PythonExe) {
        $PythonExe = Install-LatestPortablePython -TargetRuntimeDir $RuntimeDir -TempRoot $TmpDir
    }

    $SendCmd = @"
@echo off
if exist "$PythonExe" (
  "$PythonExe" "%~dp0..\qrdrop.py" %*
  exit /b %errorlevel%
)
if exist "%~dp0..\runtime\python.exe" (
  "%~dp0..\runtime\python.exe" "%~dp0..\qrdrop.py" %*
  exit /b %errorlevel%
)
where py >nul 2>nul && (
  py -3 "%~dp0..\qrdrop.py" %*
  exit /b %errorlevel%
)
echo Python runtime missing. Re-run Send_file install.ps1 to download Python automatically.
exit /b 1
"@
    Set-Content -Path (Join-Path $BinDir "send.cmd") -Value $SendCmd -Encoding ASCII

    $UserPath = [Environment]::GetEnvironmentVariable("Path", "User")
    if (-not $UserPath) { $UserPath = "" }
    $Parts = $UserPath -split ";" | Where-Object { $_ -ne "" }
    if ($Parts -notcontains $BinDir) {
        $NewPath = ($Parts + $BinDir) -join ";"
        [Environment]::SetEnvironmentVariable("Path", $NewPath, "User")
    }
    if (($env:Path -split ";") -notcontains $BinDir) {
        $env:Path = "$env:Path;$BinDir"
    }

    Write-Host ""
    Write-Host "Welcome to Send_file — installed successfully!" -ForegroundColor Green
    Write-Host "  Installed to : $InstallDir"
    Write-Host "  Python       : $PythonExe"
    Write-Host "  Command      : $BinDir\send.cmd"
    Write-Host ""
    Write-Host "Open a new terminal and type: send"
}
finally {
    if ($TmpDir -and (Test-Path $TmpDir)) {
        Remove-Item -Path $TmpDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}

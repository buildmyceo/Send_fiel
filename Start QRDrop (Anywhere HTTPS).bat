@echo off
cd /d "%~dp0"
if exist "%LOCALAPPDATA%\QRDrop\runtime\python.exe" (
  "%LOCALAPPDATA%\QRDrop\runtime\python.exe" qrdrop.py --tunnel %*
  goto :end
)
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 -c "import sys" >nul 2>nul
  if %errorlevel%==0 (
    py -3 qrdrop.py --tunnel %*
    goto :end
  )
)
for /f "delims=" %%P in ('where python 2^>nul') do (
  echo %%P | findstr /I "WindowsApps" >nul
  if errorlevel 1 (
    "%%P" -c "import sys; raise SystemExit(0 if sys.version_info >= (3,8) else 1)" >nul 2>nul
    if not errorlevel 1 (
      "%%P" qrdrop.py --tunnel %*
      goto :end
    )
  )
)
echo Python 3 not found. Installing latest Python runtime via install.ps1...
powershell -ExecutionPolicy Bypass -File "%~dp0install.ps1"
if exist "%LOCALAPPDATA%\QRDrop\runtime\python.exe" (
  "%LOCALAPPDATA%\QRDrop\runtime\python.exe" qrdrop.py --tunnel %*
  goto :end
)
pause
:end

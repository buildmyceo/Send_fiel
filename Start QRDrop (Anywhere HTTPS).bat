@echo off
cd /d "%~dp0"
if exist "%LOCALAPPDATA%\QRDrop\runtime\python.exe" (
  "%LOCALAPPDATA%\QRDrop\runtime\python.exe" qrdrop.py --tunnel %*
  goto :end
)
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 qrdrop.py --tunnel %*
  goto :end
)
python -c "import sys; raise SystemExit(0 if sys.version_info >= (3,8) else 1)" >nul 2>nul
if %errorlevel%==0 (
  python qrdrop.py --tunnel %*
  goto :end
)
echo Python 3 was not found. Run install.ps1 once to set up Python automatically.
pause
:end

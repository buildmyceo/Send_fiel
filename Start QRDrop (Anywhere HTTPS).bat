@echo off
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 qrdrop.py --tunnel %*
  goto :end
)
where python >nul 2>nul
if %errorlevel%==0 (
  python qrdrop.py --tunnel %*
  goto :end
)
echo Python 3 is required. Download it from https://www.python.org/downloads/
pause
:end

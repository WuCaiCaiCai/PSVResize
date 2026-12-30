@echo off
setlocal
cd /d "%~dp0"

where python >nul 2>nul
if %errorlevel%==0 (
    python psv_resize.py
) else (
    py -3 psv_resize.py
)

echo.
pause

@echo off
chcp 65001 >nul
cd /d "%~dp0"
python vr04_screen_rec.py
echo.
pause

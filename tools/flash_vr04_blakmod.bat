@echo off
title BlakMod VR04 HD — Safe Dual-Bank Firmware Flasher
echo ============================================================
echo   fpvOS BlakMod Edition — BetaFPV VR04 HD (non-Pro)
echo   Safe Bank 2 Installer (Stock Bank 1 stays untouched)
echo ============================================================
echo.

set "SCRIPT_DIR=%~dp0"
set "FWU=%SCRIPT_DIR%fpvos-vr04-hd-2026.11.beta1-blakmod.fwu"
if not exist "%FWU%" set "FWU=%SCRIPT_DIR%..\fpvos-vr04-hd-2026.11.beta1-blakmod.fwu"

if not exist "%FWU%" (
    echo [ERROR] Could not find fpvos-vr04-hd-2026.11.beta1-blakmod.fwu!
    echo Download it from GitHub Releases and place it next to this .bat file.
    echo.
    pause
    exit /b 1
)

python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python 3 is not installed or not in PATH.
    echo Install Python 3 from https://www.python.org/downloads/ (check "Add Python to PATH").
    echo.
    pause
    exit /b 1
)

python -c "import serial" >nul 2>&1
if errorlevel 1 (
    echo Installing pyserial...
    python -m pip install --quiet pyserial
)

echo Firmware: %FWU%
echo Make sure your BetaFPV VR04 HD goggles are powered ON, running fpvOS,
echo and connected via USB-C data cable.
echo.
pause

python "%SCRIPT_DIR%client_win.py" --board p1-gnd install "%FWU%"
echo.
if errorlevel 1 (
    echo [FAILED] Flashing returned an error. Check USB cable / COM port and retry.
) else (
    echo [OK] Flashing & boot verification complete!
    echo Wait 5 seconds, then you can safely unplug the USB cable.
)
echo.
pause

@echo off
cd /d "%~dp0"
echo FormFit - webcam + Bluetooth. Stand 2-3 m from the laptop.
venv\Scripts\python.exe run_all.py --show
pause

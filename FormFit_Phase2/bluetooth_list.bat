@echo off
cd /d "%~dp0"
echo Keep your phone Bluetooth settings screen open...
venv\Scripts\python.exe bluetooth_service.py --list
pause

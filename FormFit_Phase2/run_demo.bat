@echo off
cd /d "%~dp0"
echo FormFit demo - simulated user, no camera needed
venv\Scripts\python.exe run_all.py --sim
pause

@echo off
cd /d "%~dp0"
python setup.py || py setup.py
pause

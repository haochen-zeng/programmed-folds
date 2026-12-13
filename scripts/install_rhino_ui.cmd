@echo off
python "%~dp0install_rhino_ui.py" %*
if errorlevel 1 pause

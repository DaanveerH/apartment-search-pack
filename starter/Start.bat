@echo off
rem Double-click on Windows. Close the window to stop.
cd /d "%~dp0\.."
py -3 starter\start.py %*
if errorlevel 1 pause

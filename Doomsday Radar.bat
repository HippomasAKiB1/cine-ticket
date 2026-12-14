@echo off
cd /d "%~dp0"
where pythonw >nul 2>nul && (start "" pythonw app.py) || (start "" pyw app.py)

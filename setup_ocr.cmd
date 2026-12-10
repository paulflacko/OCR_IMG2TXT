@echo off
rem Einmalig: eigene Python-Umgebung anlegen und Pakete installieren (braucht Internet).
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3.12 -m venv .venv 2>nul || python -m venv .venv
)
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 ( echo Installation fehlgeschlagen. & pause & exit /b 1 )
echo Fertig. Start mit OCR.cmd
pause

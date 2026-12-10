@echo off
rem Einmalig: Python-Umgebung anlegen, Pakete und alle Sprachmodelle laden (braucht Internet).
rem Danach laeuft das Programm komplett offline.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3.12 -m venv .venv 2>nul || python -m venv .venv
)
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 ( echo Installation fehlgeschlagen. & pause & exit /b 1 )
".venv\Scripts\python.exe" ocr_engines.py --download-models
if errorlevel 1 ( echo Sprachmodelle konnten nicht geladen werden. & pause & exit /b 1 )
echo Fertig. Start mit OCR.cmd
pause

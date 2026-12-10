@echo off
rem Startet das OCR-Fenster. Mit Dateien/Ordnern als Argument (oder per Drag auf diese Datei) werden sie gleich geladen.
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" call setup_ocr.cmd
start "" ".venv\Scripts\pythonw.exe" "%~dp0ocr_app.py" --gui %*

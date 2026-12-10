# Bild-zu-Text (OCR, offline)

Liest Text aus **BMP-, PNG- und JPEG-Bildern**. Funktioniert über ein Fenster oder über die Kommandozeile. Die Erkennung läuft komplett auf dem Rechner, ohne Internet.

## Einrichten (einmalig, braucht Internet)

`setup_ocr.cmd` doppelklicken. Das Skript legt im Ordner eine eigene Python-Umgebung (`.venv`) an und installiert die Pakete aus `requirements.txt`. Voraussetzung sind Windows 10/11 und Python 3.12.

## Benutzen

**Fenster:** `OCR.cmd` doppelklicken.

- Mit **Bilder öffnen…** (Strg+O) oder **Ordner öffnen…** Bilder laden. Bilder lassen sich auch ins Fenster ziehen oder auf `OCR.cmd` ziehen.
- Die Erkennung startet sofort im Hintergrund. In der Liste steht `[OK]`, sobald ein Bild fertig ist, und `[!]` bei einem Fehler.
- Klicke links auf ein Bild, um rechts seinen Text zu sehen. Der Text lässt sich bearbeiten.
- **Text kopieren** legt den Text in die Zwischenablage. **Text speichern…** (Strg+S) speichert den Text des gezeigten Bildes. **Alle Texte speichern…** schreibt alle Bilder in eine Datei, jeweils mit dem Dateinamen als Überschrift.
- **Erkennung** wechseln und dann **Neu erkennen** klicken, um es mit der anderen Erkennung zu versuchen.

**Kommandozeile:**

```
.venv\Scripts\python ocr_app.py bild.png
.venv\Scripts\python ocr_app.py C:\Scans --out ergebnis.txt
.venv\Scripts\python ocr_app.py foto.jpg --engine rapid
```

## Welche Erkennung?

| | Windows-OCR (Standard) | RapidOCR |
|---|---|---|
| Geschwindigkeit | ca. 0,02 s pro Bild | ca. 3 s beim Start, danach etwa 1 s pro Bild |
| Sprachen | wie in Windows installiert (hier: Deutsch) | lateinische Schrift (auch Umlaute), Englisch, Chinesisch |
| Stärken | Bildschirmfotos, saubere Scans | Fotos, schräger oder gedrehter Text, Sonderzeichen (z. B. `°C`) |

Weitere Windows-Sprachen kommen über *Einstellungen > Zeit und Sprache > Sprache* dazu.

## Tests

```
.venv\Scripts\python -m pip install pytest
.venv\Scripts\python -m pytest tests
```

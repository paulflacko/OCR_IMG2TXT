# OCR_IMG2TXT – Bild-zu-Text (offline)

Liest Text aus **BMP-, PNG- und JPEG-Bildern**. Bedienung über ein Fenster oder die Kommandozeile. Die Erkennung läuft komplett auf dem Rechner, ohne Internet.

*English: Offline OCR for BMP/PNG/JPEG images with a Windows GUI and a command line. Interface in 13 languages, recognition in Latin, Cyrillic, Greek, Arabic, Chinese, Japanese, Korean, Devanagari, Thai, Tamil and Telugu script. Run `setup_ocr.cmd` once, then `OCR.cmd`. A browser version for phones and other computers runs at **https://paulflacko.github.io/OCR_IMG2TXT/**.*

## Web-Version für unterwegs

**https://paulflacko.github.io/OCR_IMG2TXT/** läuft im Browser auf Handy, Tablet und jedem Computer, ganz ohne Installation.

- Die Erkennung läuft mit [Tesseract.js](https://github.com/naptha/tesseract.js) **auf dem Gerät**. Die Bilder werden nicht hochgeladen.
- Bilder wählen, auf dem Handy direkt **fotografieren**, ins Fenster ziehen oder mit Strg+V einfügen.
- Über 50 Textsprachen, auch mehrere gleichzeitig (z. B. Deutsch + Englisch, Serbisch latinica + ćirilica). Die Sprachdaten (ca. 1–2 MB pro Sprache) werden beim ersten Gebrauch geladen und im Browser gespeichert.
- Nach dem ersten Gebrauch funktioniert die Seite auch **offline**. Auf dem Handy über *Zum Startbildschirm hinzufügen* wie eine App nutzbar.
- Dieselben 13 Oberflächensprachen wie die Desktop-Version (Texte aus `locales/`).

Die Desktop-Version mit RapidOCR ist bei Fotos und schwierigen Bildern meist genauer. Die Web-Version ist für unterwegs gedacht.

Die Anwendung liegt fertig in `web/`. Unter *Settings > Pages > Source* funktionieren beide Einstellungen: Bei **GitHub Actions** veröffentlicht `.github/workflows/web-check.yml` die Seite bei jedem Push. Bei **Deploy from a branch** (`main`, `/ (root)`) veröffentlicht GitHub den Zweig direkt. Die `index.html` im Hauptordner leitet auf `web/` weiter.

Nach Änderungen an `locales/`, `i18n.py` oder Dateien in `web/` einmal `web/build.py` ausführen und alles mit einchecken. Das Skript aktualisiert `web/locales/`, `web/vendor/` (Tesseract.js mit geprüfter Prüfsumme) und `web/sw.js`. Ob das passiert ist, prüfen `tests/test_web.py` und der Workflow `.github/workflows/web-check.yml`. Lokal ausprobieren:

```
.venv\Scripts\python web\build.py
.venv\Scripts\python -m http.server -d web 8000
```

Danach http://localhost:8000 öffnen.

## Einrichten (einmalig, braucht Internet)

`setup_ocr.cmd` doppelklicken. Das Skript legt eine eigene Python-Umgebung (`.venv`) an, installiert die Pakete aus `requirements.txt` und lädt alle Sprachmodelle, zusammen etwa 100 MB. Danach läuft alles offline. Voraussetzung sind Windows 10/11 und Python 3.12.

## Benutzen

**Fenster:** `OCR.cmd` doppelklicken.

- Mit **Bilder öffnen…** (Strg+O) oder **Ordner öffnen…** Bilder laden. Bilder lassen sich auch ins Fenster ziehen oder auf `OCR.cmd` ziehen.
- Oben **Erkennung** und **Textsprache** wählen. Die Erkennung läuft im Hintergrund, in der Liste steht `[OK]` oder bei einem Fehler `[!]`.
- Klicke links auf ein Bild, um rechts seinen Text zu sehen. Der Text lässt sich bearbeiten, kopieren und speichern. **Alle Texte speichern…** schreibt alle Bilder in eine Datei.
- Nach einem Wechsel der Erkennung oder Textsprache **Neu erkennen** klicken.
- **Ansicht > Sprache der Oberfläche:** Deutsch, English, Español, Français, Italiano, Polski, Português, Русский, Српски (ћирилица), Srpski (latinica), Türkçe, Українська, 简体中文.
- **Ansicht > Schriftart…:** Schriftart und Größe für den erkannten Text, mit Vorschau in allen Schriften.

Die Einstellungen werden pro Benutzer in `%APPDATA%\Bild-zu-Text-OCR\settings.json` gespeichert.

**Kommandozeile:**

```
.venv\Scripts\python ocr_app.py bild.png
.venv\Scripts\python ocr_app.py C:\Scans --out ergebnis.txt
.venv\Scripts\python ocr_app.py foto.jpg --engine rapid --lang cyrillic
.venv\Scripts\python ocr_app.py --list-languages
```

## Erkennungen und Textsprachen

| | Windows-OCR (Standard) | RapidOCR |
|---|---|---|
| Geschwindigkeit | ca. 0,02 s pro Bild | ca. 1–3 s pro Bild |
| Sprachen | nur die in Windows installierten OCR-Sprachen | alle Schriften in der Tabelle unten |
| Stärken | Bildschirmfotos, saubere Scans | Fotos, viele Schriften, Sonderzeichen (z. B. `°C`) |

**Wichtig:** Windows-OCR erkennt zuverlässig nur Sprachen, die in Windows als OCR-Sprache installiert sind. Mit dem deutschen Paket liest es zum Beispiel französische Akzente falsch („Où“ wird zu „Oü“). Für andere Sprachen also RapidOCR nehmen, oder die Sprache in Windows hinzufügen: *Einstellungen > Zeit und Sprache > Sprache*.

RapidOCR-Textsprachen (`--lang`):

| Code | Schrift | Beispiele |
|---|---|---|
| `multi` | Lateinisch, Chinesisch, Japanisch | Deutsch, Englisch, Serbisch latinica, Kroatisch, Französisch, Spanisch … |
| `cyrillic` | Kyrillisch | Serbisch ćirilica, Russisch, Ukrainisch, Bulgarisch … |
| `el` | Griechisch | |
| `arabic` | Arabisch | |
| `korean` | Koreanisch | |
| `devanagari` | Devanagari | Hindi, Marathi … |
| `th` | Thai | |
| `ta` | Tamil | |
| `te` | Telugu | |

Wähle die Textsprache passend zur Schrift im Bild. `multi` kann kein Kyrillisch lesen.

**Bekannte Grenzen:** Bei Telugu fehlt bei manchen zusammengesetzten Zeichen gelegentlich ein Bestandteil. RapidOCR verschluckt in seltenen Fällen ein Leerzeichen.

## Neue Oberflächensprache hinzufügen

Eine Datei in `locales/` kopieren, zum Beispiel `en.json` nach `nl.json`, alle Texte übersetzen und `_name` setzen. Die Sprache erscheint dann automatisch im Menü. `tests/test_i18n.py` prüft, dass alle Schlüssel und Platzhalter vorhanden sind. Die Übersetzungen außer Deutsch und Englisch sind maschinennah erstellt. Hinweise von Muttersprachlern sind willkommen.

## Tests

```
.venv\Scripts\python -m pip install pytest
.venv\Scripts\python -m pytest tests
```

Die Testbilder in `tests/fixtures` erzeugt `tests/make_fixtures.ps1` mit Windows-Schriften neu.

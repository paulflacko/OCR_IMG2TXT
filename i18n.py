"""Übersetzungen der Oberfläche.

Jede Sprache ist eine Datei locales/<code>.json mit denselben Schlüsseln.
Neue Sprache: eine vorhandene Datei kopieren, übersetzen, "_name" setzen -
sie erscheint dann automatisch im Menü (tests/test_i18n.py prüft die Schlüssel).

Serbisch ćirilica wird aus sr-Latn erzeugt (die serbische Transliteration ist
eindeutig), damit beide Fassungen nie auseinanderlaufen.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

LOCALE_DIR = Path(__file__).resolve().parent / "locales"
FALLBACK = "en"


def _load_locales() -> dict[str, dict[str, str]]:
    data = {}
    for f in sorted(LOCALE_DIR.glob("*.json")):
        data[f.stem] = json.loads(f.read_text(encoding="utf-8"))
    if "sr-Latn" in data:
        data["sr-Cyrl"] = {k: to_cyrillic(v) for k, v in data["sr-Latn"].items()}
        data["sr-Cyrl"]["_name"] = "Српски (ћирилица)"
    return data


# --- Serbisch latinica -> ćirilica ------------------------------------------
_DIGRAPHS = {"lj": "љ", "nj": "њ", "dž": "џ", "Lj": "Љ", "Nj": "Њ", "Dž": "Џ", "LJ": "Љ", "NJ": "Њ", "DŽ": "Џ"}
_SINGLE = dict(zip(
    "abvgdđežzijklmnoprstćufhcčšABVGDĐEŽZIJKLMNOPRSTĆUFHCČŠ",
    "абвгдђежзијклмнопрстћуфхцчшАБВГДЂЕЖЗИЈКЛМНОПРСТЋУФХЦЧШ",
))
# Nicht transliterieren: Platzhalter, Dateinamen, Fachbegriffe, Tastenkürzel
_PROTECT = re.compile(
    r"\{[^}]*\}|setup_ocr\.cmd|tkinterdnd2|Windows|RapidOCR|OCR|UTF-8|BMP|PNG|JPEG|"
    r"Ctrl\+[OV]|sr-Latn-RS|rapid|windows|\.txt"
)


def to_cyrillic(text: str) -> str:
    out, pos = [], 0
    for m in _PROTECT.finditer(text):
        out.append(_translit(text[pos:m.start()]))
        out.append(m.group(0))
        pos = m.end()
    out.append(_translit(text[pos:]))
    return "".join(out)


def _translit(s: str) -> str:
    res, i = [], 0
    while i < len(s):
        two = s[i:i + 2]
        if two in _DIGRAPHS:
            res.append(_DIGRAPHS[two])
            i += 2
        else:
            res.append(_SINGLE.get(s[i], s[i]))
            i += 1
    return "".join(res)


LOCALES = _load_locales()
# Reihenfolge im Menü: Deutsch, Englisch, dann alphabetisch nach Code
UI_LANGUAGES = {code: LOCALES[code]["_name"]
                for code in sorted(LOCALES, key=lambda c: (c not in ("de", "en"), c != "de", c))}


# --- aktuelle Sprache ------------------------------------------------------
_PRIMARY = {0x07: "de", 0x09: "en", 0x0C: "fr", 0x0A: "es", 0x10: "it", 0x16: "pt",
            0x15: "pl", 0x1F: "tr", 0x19: "ru", 0x22: "uk", 0x04: "zh-Hans"}


def system_language() -> str:
    """Sprache der Windows-Oberfläche -> passender Code (sonst Englisch)."""
    try:
        import ctypes
        langid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
    except Exception:
        return FALLBACK
    primary, sub = langid & 0x3FF, langid >> 10
    if primary == 0x1A:  # Serbisch/Kroatisch/Bosnisch
        code = "sr-Cyrl" if sub in (0x03, 0x07, 0x0A, 0x0C) else "sr-Latn"
    else:
        code = _PRIMARY.get(primary, FALLBACK)
    return code if code in LOCALES else FALLBACK


_current = {"lang": None}


def set_language(lang: str) -> None:
    if lang not in LOCALES:
        raise ValueError(lang)
    _current["lang"] = lang


def get_language() -> str:
    if _current["lang"] is None:
        lang = load_settings().get("ui_lang") or system_language()
        _current["lang"] = lang if lang in LOCALES else FALLBACK
    return _current["lang"]


def tr(key: str, **kwargs) -> str:
    text = LOCALES[get_language()].get(key) or LOCALES[FALLBACK][key]
    return text.format(**kwargs) if kwargs else text


# --- Einstellungen (pro Benutzer) -------------------------------------------
def settings_path() -> Path:
    base = os.environ.get("OCR_SETTINGS_DIR") or os.path.join(
        os.environ.get("APPDATA", str(Path.home())), "Bild-zu-Text-OCR")
    return Path(base) / "settings.json"


def load_settings() -> dict:
    try:
        return json.loads(settings_path().read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_settings(**values) -> None:
    data = load_settings()
    data.update(values)
    p = settings_path()
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass  # Einstellungen sind nur Komfort

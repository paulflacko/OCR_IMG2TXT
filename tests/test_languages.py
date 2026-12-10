"""Texterkennung in allen Schriften (Testbilder von Windows gezeichnet, siehe make_fixtures.ps1)."""
import difflib
from pathlib import Path

import pytest

import ocr_engines as oe

F = Path(__file__).parent / "fixtures"
RAPID = {
    "de": "multi", "en": "multi", "sr_latn": "multi", "fr": "multi", "zh": "multi", "ja": "multi",
    "sr_cyrl": "cyrillic", "ru": "cyrillic", "el": "el", "ko": "korean", "ar": "arabic",
    "hi": "devanagari", "th": "th", "ta": "ta", "te": "te",
}
# Telugu: das Modell verliert bei Ligaturen gelegentlich einen Bestandteil (ప్ర -> ప)
MIN_SIMILARITY = {"te": 0.9}


def expected(key):
    return (F / f"{key}.txt").read_text(encoding="utf-8").splitlines()


def norm(lines):
    return [" ".join(x.split()) for x in lines]


@pytest.mark.parametrize("key,lang", RAPID.items())
def test_rapid_scripts(key, lang):
    got = norm(oe.recognize_file(F / f"{key}.png", "rapid", lang).lines)
    if key in MIN_SIMILARITY:
        ratio = difflib.SequenceMatcher(None, "\n".join(got), "\n".join(expected(key))).ratio()
        assert ratio >= MIN_SIMILARITY[key], got
    else:
        assert got == expected(key)


def test_windows_installed_language():
    # Windows-OCR erkennt zuverlässig nur in installierten Windows-Sprachen
    # (hier Deutsch); andere Sprachen -> RapidOCR (siehe README).
    assert norm(oe.recognize_file(F / "de.png", "windows", "de-DE").lines) == expected("de")


def test_windows_unknown_language_raises():
    with pytest.raises(RuntimeError):
        oe.WindowsOcrEngine("xx-XX")


def test_multi_model_cannot_read_cyrillic():
    # Darum braucht Kyrillisch die eigene Textsprache
    got = oe.recognize_file(F / "sr_cyrl.png", "rapid", "multi").text
    assert "Добар" not in got


def test_all_rapid_models_present():
    missing = [l for l in oe.RAPID_LANGS if not oe.rapid_model_file(l).exists()]
    assert not missing, "python ocr_engines.py --download-models"


def test_missing_model_raises_instead_of_download(monkeypatch, tmp_path):
    monkeypatch.setattr(oe, "rapid_model_file", lambda lang: tmp_path / "fehlt.onnx")
    with pytest.raises(RuntimeError, match="setup_ocr.cmd"):
        oe.RapidOcrEngine("el")


def test_language_lists():
    assert oe.list_languages("rapid") == oe.RAPID_LANGS
    assert "de-DE" in oe.list_languages("windows")
    assert all(oe.language_label("rapid", c) for c in oe.RAPID_LANGS)

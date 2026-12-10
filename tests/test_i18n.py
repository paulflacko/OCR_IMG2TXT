import json
import re
from pathlib import Path

import pytest

import i18n

LOCALES = sorted(i18n.LOCALES)
REF = i18n.LOCALES["en"]


def placeholders(s):
    return sorted(re.findall(r"\{(\w+)\}", s))


def test_expected_languages_present():
    for code in ["de", "en", "sr-Latn", "sr-Cyrl", "fr", "es", "it", "pt", "pl", "tr", "ru", "uk", "zh-Hans"]:
        assert code in i18n.UI_LANGUAGES


@pytest.mark.parametrize("code", LOCALES)
def test_same_keys_and_placeholders(code):
    loc = i18n.LOCALES[code]
    assert set(loc) == set(REF), set(loc) ^ set(REF)
    for key in REF:
        assert placeholders(loc[key]) == placeholders(REF[key]), key
        assert loc[key].strip(), key


@pytest.mark.parametrize("code", LOCALES)
def test_every_text_formats(code):
    i18n.set_language(code)
    try:
        for key in REF:
            if key.startswith("_"):
                continue
            kwargs = {p: "X" for p in placeholders(REF[key])}
            assert i18n.tr(key, **kwargs)
    finally:
        i18n.set_language("de")


def test_locale_files_are_valid_utf8_json():
    for f in i18n.LOCALE_DIR.glob("*.json"):
        json.loads(f.read_text(encoding="utf-8"))


def test_cyrillic_transliteration():
    assert i18n.to_cyrillic("Ljubav i njiva, džep, Đurđevdan") == "Љубав и њива, џеп, Ђурђевдан"
    # Platzhalter und Fachbegriffe bleiben
    assert i18n.to_cyrillic("Greška: {error} u OCR, BMP i Windows") == "Грешка: {error} у OCR, BMP и Windows"
    assert i18n.LOCALES["sr-Cyrl"]["app_title"] == "Слика у текст (OCR, офлајн)"


def test_settings_roundtrip():
    i18n.save_settings(ui_lang="sr-Cyrl")
    assert i18n.load_settings()["ui_lang"] == "sr-Cyrl"
    i18n.save_settings(ui_lang="de")

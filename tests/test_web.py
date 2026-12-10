"""Prüft den Build der Web-Version (web/build.py).

Beim ersten Lauf lädt der Build tesseract.js von npm (danach aus .cache/npm).
Die Erkennung im Browser selbst wird nicht hier, sondern manuell im Browser getestet.
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "web"))
import build  # noqa: E402

import i18n  # noqa: E402


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    try:
        return build.build(tmp_path_factory.mktemp("site"))
    except OSError as err:  # kein Netz und noch nichts zwischengespeichert
        pytest.skip(f"npm nicht erreichbar: {err}")


def test_page_files(site):
    for name in build.PAGE_FILES + [".nojekyll"]:
        assert (site / name).is_file(), name


def test_locales_include_serbian_cyrillic(site):
    index = json.loads((site / "locales" / "index.json").read_text(encoding="utf-8"))
    assert list(index) == list(i18n.UI_LANGUAGES)
    cyr = json.loads((site / "locales" / "sr-Cyrl.json").read_text(encoding="utf-8"))
    assert cyr["web_choose"] == "Изабери слике"
    assert "Ctrl+V" in cyr["web_drop"]


def test_vendor_files(site):
    for files in (f for _, _, f in build.PACKAGES.values()):
        for target in files.values():
            assert (site / "vendor" / target).stat().st_size > 0, target


def test_service_worker_filled_in(site):
    sw = (site / "sw.js").read_text(encoding="utf-8")
    assert "__BUILD__" not in sw and "__FILES__" not in sw
    shell = json.loads(sw.split("const SHELL = ", 1)[1].split(";", 1)[0])
    for rel in shell:
        assert rel == "./" or (site / rel).is_file(), rel
    assert "vendor/worker.min.js" in shell


def test_page_references_exist(site):
    html = (site / "index.html").read_text(encoding="utf-8")
    for ref in ["style.css", "app.js", "vendor/tesseract.min.js", "manifest.webmanifest", "icon.svg"]:
        assert f'"{ref}"' in html and (site / ref).is_file(), ref


def test_every_i18n_key_used_by_web_exists():
    import re
    used = set(re.findall(r'data-i18n(?:-placeholder|-label)?="(\w+)"', (ROOT / "web" / "index.html").read_text(encoding="utf-8")))
    used |= set(re.findall(r'(?:tr|setStatus)\("(\w+)"', (ROOT / "web" / "app.js").read_text(encoding="utf-8")))
    missing = used - set(i18n.LOCALES["en"])
    assert not missing, missing

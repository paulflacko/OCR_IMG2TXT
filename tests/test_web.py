"""Prüft die Web-Version in web/ (GitHub Pages veröffentlicht sie direkt aus dem Zweig main).

build.py braucht beim ersten Lauf npm (danach aus .cache/npm). Die Erkennung im
Browser selbst wird nicht hier, sondern im Browser getestet.
"""
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
sys.path.insert(0, str(WEB))
import build  # noqa: E402

import i18n  # noqa: E402


@pytest.fixture(scope="module")
def generated():
    try:
        return build.generate()
    except OSError as err:  # kein Netz und noch nichts zwischengespeichert
        pytest.skip(f"npm nicht erreichbar: {err}")


def test_committed_files_are_current(generated):
    assert build.stale(generated) == [], "python web/build.py ausführen und einchecken"


def test_root_redirects_to_app_and_jekyll_is_off():
    assert 'url=web/' in (ROOT / "index.html").read_text(encoding="utf-8")
    assert (ROOT / ".nojekyll").exists()


def test_locales_include_serbian_cyrillic():
    index = json.loads((WEB / "locales" / "index.json").read_text(encoding="utf-8"))
    assert list(index) == list(i18n.UI_LANGUAGES)
    cyr = json.loads((WEB / "locales" / "sr-Cyrl.json").read_text(encoding="utf-8"))
    assert cyr["web_choose"] == "Изабери слике"
    assert "Ctrl+V" in cyr["web_drop"]


def test_service_worker_shell_exists():
    sw = (WEB / "sw.js").read_text(encoding="utf-8")
    shell = json.loads(re.search(r"^const SHELL = (.*);$", sw, re.M).group(1))
    assert "vendor/worker.min.js" in shell
    for rel in shell:
        assert rel == "./" or (WEB / rel).is_file(), rel


def test_page_references_exist():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    for ref in re.findall(r'(?:src|href)="([^"#:]+)"', html):
        assert (WEB / ref).is_file(), ref
    app = (WEB / "app.js").read_text(encoding="utf-8")
    for ref in ["vendor/worker.min.js", "vendor/core/", "locales/index.json", "sw.js"]:
        assert ref in app and (WEB / ref).exists(), ref


def test_every_i18n_key_used_by_web_exists():
    used = set(re.findall(r'data-i18n(?:-placeholder|-label)?="(\w+)"', (WEB / "index.html").read_text(encoding="utf-8")))
    used |= set(re.findall(r'(?:tr|setStatus)\("(\w+)"', (WEB / "app.js").read_text(encoding="utf-8")))
    missing = used - set(i18n.LOCALES["en"])
    assert not missing, missing

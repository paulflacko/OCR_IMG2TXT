"""Baut die Web-Version für GitHub Pages.

    python web/build.py [ziel]        (Standard: _site)

- kopiert die Seite (index.html, app.js, ...) ins Ziel,
- schreibt die Oberflächentexte aus locales/ (inkl. Serbisch ćirilica aus i18n.py)
  nach ziel/locales/, damit Desktop und Web dieselben Übersetzungen nutzen,
- lädt tesseract.js und tesseract.js-core von npm, prüft die SHA-512-Prüfsumme
  und legt die benötigten Dateien unter ziel/vendor/ ab (selbst gehostet, damit
  der Service Worker alles für die Offline-Nutzung zwischenspeichern kann),
- trägt eine Build-Kennung und die Dateiliste in sw.js ein.

Nur Standardbibliothek, läuft lokal und in GitHub Actions.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import shutil
import sys
import tarfile
import urllib.request
from pathlib import Path

WEB = Path(__file__).resolve().parent
ROOT = WEB.parent
sys.path.insert(0, str(ROOT))
import i18n  # noqa: E402

PAGE_FILES = ["index.html", "app.js", "style.css", "sw.js", "manifest.webmanifest", "icon.svg"]

# Paket -> (Version, npm-Integrität, {Datei im Paket: Ziel unter vendor/})
PACKAGES = {
    "tesseract.js": ("7.0.0",
        "sha512-exPBkd+z+wM1BuMkx/Bjv43OeLBxhL5kKWsz/9JY+DXcXdiBjiAch0V49QR3oAJqCaL5qURE0vx9Eo+G5YE7mA==",
        {"package/dist/tesseract.min.js": "tesseract.min.js",
         "package/dist/worker.min.js": "worker.min.js",
         "package/LICENSE.md": "LICENSE-tesseract.js.md"}),
    "tesseract.js-core": ("7.0.0",
        "sha512-WnNH518NzmbSq9zgTPeoF8c+xmilS8rFIl1YKbk/ptuuc7p6cLNELNuPAzcmsYw450ca6bLa8j3t0VAtq435Vw==",
        # nur LSTM-Varianten: die App nutzt die LSTM-Erkennung (oem 1)
        {"package/tesseract-core-lstm.wasm.js": "core/tesseract-core-lstm.wasm.js",
         "package/tesseract-core-simd-lstm.wasm.js": "core/tesseract-core-simd-lstm.wasm.js",
         "package/tesseract-core-relaxedsimd-lstm.wasm.js": "core/tesseract-core-relaxedsimd-lstm.wasm.js",
         "package/LICENSE": "core/LICENSE"}),
}
CACHE = ROOT / ".cache" / "npm"


def fetch_package(name: str, version: str, integrity: str) -> bytes:
    CACHE.mkdir(parents=True, exist_ok=True)
    cached = CACHE / f"{name}-{version}.tgz"
    if cached.exists():
        data = cached.read_bytes()
    else:
        url = f"https://registry.npmjs.org/{name}/-/{name}-{version}.tgz"
        with urllib.request.urlopen(url, timeout=120) as r:
            data = r.read()
    algo, expected = integrity.split("-", 1)
    actual = base64.b64encode(hashlib.new(algo, data).digest()).decode()
    if actual != expected:
        cached.unlink(missing_ok=True)
        raise SystemExit(f"Prüfsumme von {name}@{version} stimmt nicht - Abbruch.")
    cached.write_bytes(data)
    return data


def write_vendor(out: Path) -> None:
    for name, (version, integrity, files) in PACKAGES.items():
        with tarfile.open(fileobj=io.BytesIO(fetch_package(name, version, integrity))) as tar:
            for member, target in files.items():
                dest = out / "vendor" / target
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(tar.extractfile(member).read())


def write_locales(out: Path) -> None:
    d = out / "locales"
    d.mkdir(parents=True, exist_ok=True)
    for code, texts in i18n.LOCALES.items():
        (d / f"{code}.json").write_text(json.dumps(texts, ensure_ascii=False), encoding="utf-8")
    (d / "index.json").write_text(json.dumps(i18n.UI_LANGUAGES, ensure_ascii=False), encoding="utf-8")


def build(out: Path) -> Path:
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    for name in PAGE_FILES:
        shutil.copy2(WEB / name, out / name)
    write_locales(out)
    write_vendor(out)
    (out / ".nojekyll").write_text("", encoding="utf-8")

    files = sorted(p.relative_to(out).as_posix() for p in out.rglob("*")
                   if p.is_file() and p.name not in ("sw.js", ".nojekyll"))
    digest = hashlib.sha256()
    for rel in files:
        digest.update(rel.encode())
        digest.update((out / rel).read_bytes())
    sw = (out / "sw.js").read_text(encoding="utf-8")
    sw = sw.replace("__BUILD__", digest.hexdigest()[:12])
    # Sofort zwischenspeichern: nur die Seite selbst. Erkennungskern (je Gerät eine
    # von drei Varianten, ~4 MB) und Sprachtexte werden beim ersten Gebrauch gespeichert.
    shell = [f for f in files if f != "index.html" and not f.startswith(("vendor/core/", "locales/"))
             and "LICENSE" not in f]
    sw = sw.replace("__FILES__", json.dumps(["./", "locales/index.json"] + shell))
    (out / "sw.js").write_text(sw, encoding="utf-8")
    return out


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "_site"
    print(f"Web-Version gebaut: {build(target.resolve())}")

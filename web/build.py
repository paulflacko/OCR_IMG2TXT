"""Erzeugt die mitgelieferten Dateien der Web-Version direkt in web/.

    python web/build.py           Dateien erzeugen bzw. aktualisieren
    python web/build.py --check   nur prüfen, ob alles aktuell ist (für Tests und CI)

GitHub Pages veröffentlicht den Zweig main direkt ("Deploy from a branch"), ohne
Build-Schritt. Deshalb liegen die erzeugten Dateien eingecheckt in web/:

- web/locales/: die Oberflächentexte aus locales/ (inkl. Serbisch ćirilica aus
  i18n.py), damit Desktop und Web dieselben Übersetzungen nutzen,
- web/vendor/: tesseract.js und tesseract.js-core von npm, mit geprüfter
  SHA-512-Prüfsumme (selbst gehostet, damit der Service Worker alles für die
  Offline-Nutzung zwischenspeichern kann),
- in web/sw.js: Build-Kennung und Liste der Seitendateien.

Nach Änderungen an locales/, i18n.py oder den Seitendateien dieses Skript
ausführen und das Ergebnis mit einchecken. tests/test_web.py prüft das.
Nur Standardbibliothek.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import re
import sys
import tarfile
import urllib.request
from pathlib import Path

WEB = Path(__file__).resolve().parent
ROOT = WEB.parent
sys.path.insert(0, str(ROOT))
import i18n  # noqa: E402

PAGE_FILES = ["index.html", "app.js", "style.css", "manifest.webmanifest", "icon.svg"]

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


def _norm(data: bytes) -> bytes:
    """Zeilenenden vereinheitlichen: Git checkt unter Windows mit CRLF aus."""
    return data.replace(b"\r\n", b"\n")


def fetch_package(name: str, version: str, integrity: str) -> bytes:
    cached = CACHE / f"{name}-{version}.tgz"
    if cached.exists():
        data = cached.read_bytes()
    else:
        url = f"https://registry.npmjs.org/{name}/-/{name}-{version}.tgz"
        with urllib.request.urlopen(url, timeout=120) as r:
            data = r.read()
    algo, expected = integrity.split("-", 1)
    if base64.b64encode(hashlib.new(algo, data).digest()).decode() != expected:
        cached.unlink(missing_ok=True)
        raise SystemExit(f"Prüfsumme von {name}@{version} stimmt nicht - Abbruch.")
    CACHE.mkdir(parents=True, exist_ok=True)
    cached.write_bytes(data)
    return data


def vendor_files() -> dict[str, bytes]:
    out = {}
    for name, (version, integrity, files) in PACKAGES.items():
        with tarfile.open(fileobj=io.BytesIO(fetch_package(name, version, integrity))) as tar:
            for member, target in files.items():
                out[f"vendor/{target}"] = tar.extractfile(member).read()
    return out


def locale_files() -> dict[str, bytes]:
    out = {f"locales/{code}.json": json.dumps(texts, ensure_ascii=False).encode()
           for code, texts in i18n.LOCALES.items()}
    out["locales/index.json"] = json.dumps(i18n.UI_LANGUAGES, ensure_ascii=False).encode()
    return out


def generate() -> dict[str, bytes]:
    """Alle erzeugten Dateien (Pfad relativ zu web/ -> Inhalt)."""
    files = locale_files()
    files.update(vendor_files())

    # Build-Kennung: Prüfsumme über alle ausgelieferten Dateien außer sw.js
    served = {name: _norm((WEB / name).read_bytes()) for name in PAGE_FILES}
    served.update({k: _norm(v) for k, v in files.items()})
    digest = hashlib.sha256()
    for rel in sorted(served):
        digest.update(rel.encode())
        digest.update(served[rel])
    # Sofort zwischenspeichern: nur die Seite selbst. Erkennungskern (je Gerät eine
    # von drei Varianten, ~4 MB) und Sprachtexte werden beim ersten Gebrauch gespeichert.
    shell = ["./", "locales/index.json"] + [n for n in PAGE_FILES if n != "index.html"] + \
            ["vendor/tesseract.min.js", "vendor/worker.min.js"]
    sw = _norm((WEB / "sw.js").read_bytes()).decode("utf-8")
    sw = re.sub(r'^const CACHE = .*$', f'const CACHE = "ocr-{digest.hexdigest()[:12]}";', sw, count=1, flags=re.M)
    sw = re.sub(r'^const SHELL = .*$', f'const SHELL = {json.dumps(shell)};', sw, count=1, flags=re.M)
    files["sw.js"] = sw.encode("utf-8")
    return files


def stale(files: dict[str, bytes]) -> list[str]:
    bad = [rel for rel, data in files.items()
           if not (WEB / rel).exists() or _norm((WEB / rel).read_bytes()) != _norm(data)]
    bad += [p.relative_to(WEB).as_posix() for p in (WEB / "locales").glob("*.json")
            if p.relative_to(WEB).as_posix() not in files]
    return sorted(bad)


def write(files: dict[str, bytes]) -> None:
    for p in (WEB / "locales").glob("*.json"):
        if p.relative_to(WEB).as_posix() not in files:
            p.unlink()
    for rel, data in files.items():
        dest = WEB / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists() or _norm(dest.read_bytes()) != _norm(data):
            dest.write_bytes(data)


if __name__ == "__main__":
    if "--check" in sys.argv:
        bad = stale(generate())
        if bad:
            print("Nicht aktuell - bitte 'python web/build.py' ausführen und einchecken:\n  " + "\n  ".join(bad))
            sys.exit(1)
        print("Web-Version ist aktuell.")
    else:
        write(generate())
        print(f"Web-Version aktualisiert: {WEB}")

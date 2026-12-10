"""Offline-Texterkennung (OCR) für BMP-, PNG- und JPEG-Bilder.

Zwei Erkennungen, beide ohne Internet:
  - "windows": die in Windows 10/11 eingebaute OCR (sehr schnell, Sprachen
    wie in Windows installiert, z. B. Deutsch).
  - "rapid":   RapidOCR (PP-OCR-Modelle, lokal im Python-Paket), robuster
    bei Fotos, schrägem oder gedrehtem Text.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageOps

IMAGE_EXTENSIONS = {".bmp", ".png", ".jpg", ".jpeg", ".jpe", ".jfif"}


@dataclass
class OcrResult:
    path: Path
    lines: list[str] = field(default_factory=list)
    engine: str = ""
    seconds: float = 0.0

    @property
    def text(self) -> str:
        return "\n".join(self.lines)


def is_image(path: Path) -> bool:
    return path.suffix.lower() in IMAGE_EXTENSIONS


def find_images(folder: Path, recursive: bool = False) -> list[Path]:
    pattern = "**/*" if recursive else "*"
    return sorted(p for p in folder.glob(pattern) if p.is_file() and is_image(p))


def load_image(path: Path) -> Image.Image:
    """Lädt ein Bild als RGB, mit beachteter EXIF-Drehung (Handyfotos)."""
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA", "P"):
            # Transparenz auf weißen Hintergrund legen
            im = im.convert("RGBA")
            bg = Image.new("RGBA", im.size, "white")
            bg.alpha_composite(im)
            im = bg
        return im.convert("RGB")


class WindowsOcrEngine:
    name = "windows"
    label = "Windows-OCR (schnell)"

    def __init__(self) -> None:
        from winrt.windows.media.ocr import OcrEngine

        self._OcrEngine = OcrEngine
        engine = OcrEngine.try_create_from_user_profile_languages()
        if engine is None:
            langs = list(OcrEngine.available_recognizer_languages)
            if not langs:
                raise RuntimeError(
                    "In Windows ist keine OCR-Sprache installiert "
                    "(Einstellungen > Zeit und Sprache > Sprache)."
                )
            engine = OcrEngine.try_create_from_language(langs[0])
        self._engine = engine
        self.language = engine.recognizer_language.display_name
        self.max_dim = int(OcrEngine.max_image_dimension)

    def recognize(self, image: Image.Image) -> list[str]:
        image = self._fit(image)
        return asyncio.run(self._recognize_async(image))

    def _fit(self, image: Image.Image) -> Image.Image:
        w, h = image.size
        # Windows-OCR hat eine Höchstgröße; kleine Schrift wird durch
        # Hochskalieren deutlich besser erkannt.
        if max(w, h) > self.max_dim:
            f = self.max_dim / max(w, h)
        elif max(w, h) < 800:
            f = min(3.0, 1600 / max(w, h), self.max_dim / max(w, h))
        else:
            return image
        return image.resize((max(1, int(w * f)), max(1, int(h * f))), Image.LANCZOS)

    async def _recognize_async(self, image: Image.Image) -> list[str]:
        from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
        from winrt.windows.storage.streams import DataWriter

        bgra = image.convert("RGBA").tobytes("raw", "BGRA")
        writer = DataWriter()
        writer.write_bytes(bgra)
        buffer = writer.detach_buffer()
        bitmap = SoftwareBitmap.create_copy_from_buffer(
            buffer, BitmapPixelFormat.BGRA8, image.width, image.height
        )
        result = await self._engine.recognize_async(bitmap)
        return [line.text for line in result.lines]


class RapidOcrEngine:
    name = "rapid"
    label = "RapidOCR (robust, langsamer)"
    language = "Latein/Englisch/Chinesisch"

    def __init__(self) -> None:
        import logging

        from rapidocr import RapidOCR

        logging.getLogger("RapidOCR").setLevel(logging.WARNING)
        self._ocr = RapidOCR()

    def recognize(self, image: Image.Image) -> list[str]:
        import numpy as np

        bgr = np.ascontiguousarray(np.asarray(image)[:, :, ::-1])
        result = self._ocr(bgr)
        if result.txts is None or result.boxes is None:
            return []
        return _group_lines(list(zip(result.boxes, result.txts)))


def _group_lines(items) -> list[str]:
    """Fasst Textblöcke, die auf gleicher Hoehe liegen, zu Zeilen zusammen."""
    blocks = []
    for box, txt in items:
        ys = [p[1] for p in box]
        xs = [p[0] for p in box]
        blocks.append((min(ys), max(ys), min(xs), txt))
    blocks.sort(key=lambda b: (b[0], b[2]))
    lines: list[list[tuple]] = []
    for b in blocks:
        top, bottom = b[0], b[1]
        mid = (top + bottom) / 2
        if lines:
            last = lines[-1]
            l_top = min(x[0] for x in last)
            l_bottom = max(x[1] for x in last)
            if l_top <= mid <= l_bottom:
                last.append(b)
                continue
        lines.append([b])
    return [" ".join(x[3] for x in sorted(line, key=lambda x: x[2])) for line in lines]


ENGINES = {WindowsOcrEngine.name: WindowsOcrEngine, RapidOcrEngine.name: RapidOcrEngine}
ENGINE_LABELS = {k: v.label for k, v in ENGINES.items()}
_cache: dict[str, object] = {}


def get_engine(name: str):
    if name not in ENGINES:
        raise ValueError(f"Unbekannte Erkennung: {name} (möglich: {', '.join(ENGINES)})")
    if name not in _cache:
        _cache[name] = ENGINES[name]()
    return _cache[name]


def recognize_file(path: Path | str, engine: str = "windows") -> OcrResult:
    import time

    path = Path(path)
    if not is_image(path):
        raise ValueError(f"Kein unterstütztes Bildformat (BMP/PNG/JPEG): {path.name}")
    eng = get_engine(engine)
    t0 = time.perf_counter()
    lines = eng.recognize(load_image(path))
    return OcrResult(path=path, lines=lines, engine=engine, seconds=time.perf_counter() - t0)

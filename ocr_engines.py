"""Offline-Texterkennung (OCR) für BMP-, PNG- und JPEG-Bilder.

Zwei Erkennungen, beide ohne Internet:
  - "windows": die in Windows 10/11 eingebaute OCR (sehr schnell). Sprachen wie
    in Windows installiert (Einstellungen > Zeit und Sprache > Sprache).
  - "rapid":   RapidOCR (PP-OCR-Modelle lokal), robuster bei Fotos, schrägem
    oder gedrehtem Text. Sprachen über Schrift-Modelle, siehe RAPID_LANGS.

Aufruf `python ocr_engines.py --download-models` lädt einmalig (mit Internet)
alle RapidOCR-Sprachmodelle, danach läuft alles offline.
"""

from __future__ import annotations

import asyncio
import sys
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageOps

from i18n import tr

IMAGE_EXTENSIONS = {".bmp", ".png", ".jpg", ".jpeg", ".jpe", ".jfif"}

# RapidOCR-Textsprachen. "multi" ist das mitgelieferte PP-OCRv6-Modell
# (lateinische Schrift in vielen Sprachen inkl. Serbisch latinica, dazu
# Englisch, Chinesisch, Japanisch). Die übrigen sind PP-OCRv5-Modelle je Schrift.
RAPID_LANGS = ["multi", "cyrillic", "el", "arabic", "korean", "devanagari", "th", "ta", "te"]
RTL_LANGS = {"arabic"}


@dataclass
class OcrResult:
    path: Path
    lines: list[str] = field(default_factory=list)
    engine: str = ""
    lang: str = ""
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


# --------------------------------------------------------------------- Windows
def _windows_languages():
    from winrt.windows.media.ocr import OcrEngine
    return list(OcrEngine.available_recognizer_languages)


class WindowsOcrEngine:
    name = "windows"

    def __init__(self, lang: str | None = None) -> None:
        from winrt.windows.globalization import Language
        from winrt.windows.media.ocr import OcrEngine

        if lang:
            engine = OcrEngine.try_create_from_language(Language(lang))
            if engine is None:
                raise RuntimeError(tr("windows_lang_missing", lang=lang))
        else:
            engine = OcrEngine.try_create_from_user_profile_languages()
            if engine is None:
                langs = _windows_languages()
                if not langs:
                    raise RuntimeError(tr("no_windows_lang"))
                engine = OcrEngine.try_create_from_language(langs[0])
        self._engine = engine
        self.lang = engine.recognizer_language.language_tag
        self.max_dim = int(OcrEngine.max_image_dimension)

    def recognize(self, image: Image.Image) -> list[str]:
        return asyncio.run(self._recognize_async(self._fit(image)))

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

        writer = DataWriter()
        writer.write_bytes(image.convert("RGBA").tobytes("raw", "BGRA"))
        bitmap = SoftwareBitmap.create_copy_from_buffer(
            writer.detach_buffer(), BitmapPixelFormat.BGRA8, image.width, image.height
        )
        result = await self._engine.recognize_async(bitmap)
        return [line.text for line in result.lines]


# ------------------------------------------------------------------- RapidOCR
def _rapid_params(lang: str) -> dict:
    from rapidocr.utils.typings import LangRec, ModelType, OCRVersion

    # Die Zeilen-Drehprüfung (cls) dreht bei CJK/Griechisch einzelne Zeilen
    # fälschlich um 180 Grad; Fotodrehung erledigt EXIF in load_image().
    params = {"Global.log_level": "warning", "Global.use_cls": False}
    if lang != "multi":
        params.update({
            "Rec.lang_type": LangRec(lang),
            "Rec.ocr_version": OCRVersion.PPOCRV5,
            "Rec.model_type": ModelType.MOBILE,
        })
    return params


def rapid_model_file(lang: str) -> Path:
    import rapidocr

    name = "PP-OCRv6_rec_small.onnx" if lang == "multi" else f"{lang}_PP-OCRv5_rec_mobile.onnx"
    return Path(rapidocr.__file__).parent / "models" / name


class RapidOcrEngine:
    name = "rapid"

    def __init__(self, lang: str | None = None, allow_download: bool = False) -> None:
        import logging

        from rapidocr import RapidOCR

        lang = lang or "multi"
        if lang not in RAPID_LANGS:
            raise ValueError(f"{lang} ({', '.join(RAPID_LANGS)})")
        model = rapid_model_file(lang)
        if not allow_download and not model.exists():
            # Offline-Versprechen: nie heimlich etwas herunterladen
            raise RuntimeError(tr("model_missing", model=model.name))
        logging.getLogger("RapidOCR").setLevel(logging.WARNING)
        self.lang = lang
        self._ocr = RapidOCR(params=_rapid_params(lang))

    def recognize(self, image: Image.Image) -> list[str]:
        import numpy as np

        bgr = np.ascontiguousarray(np.asarray(image)[:, :, ::-1])
        result = self._ocr(bgr)
        if result.txts is None or result.boxes is None:
            return []
        return _group_lines(list(zip(result.boxes, result.txts)), rtl=self.lang in RTL_LANGS)


def _group_lines(items, rtl: bool = False) -> list[str]:
    """Fasst Textblöcke, die auf gleicher Höhe liegen, zu Zeilen zusammen."""
    blocks = []
    for box, txt in items:
        ys = [p[1] for p in box]
        xs = [p[0] for p in box]
        blocks.append((min(ys), max(ys), min(xs), txt))
    blocks.sort(key=lambda b: (b[0], b[2]))
    lines: list[list[tuple]] = []
    for b in blocks:
        mid = (b[0] + b[1]) / 2
        if lines:
            last = lines[-1]
            if min(x[0] for x in last) <= mid <= max(x[1] for x in last):
                last.append(b)
                continue
        lines.append([b])
    return [" ".join(x[3] for x in sorted(line, key=lambda x: x[2], reverse=rtl)) for line in lines]


# ------------------------------------------------------------- gemeinsame API
ENGINES = {WindowsOcrEngine.name: WindowsOcrEngine, RapidOcrEngine.name: RapidOcrEngine}
_cache: dict[tuple, object] = {}


def engine_label(name: str) -> str:
    return tr(f"engine_{name}")


def list_languages(engine: str) -> list[str]:
    if engine == "windows":
        return [lang.language_tag for lang in _windows_languages()]
    return list(RAPID_LANGS)


def language_label(engine: str, lang: str) -> str:
    if engine == "windows":
        for item in _windows_languages():
            if item.language_tag == lang:
                return f"{item.display_name} ({lang})"
        return lang
    return tr(f"rl_{lang}")


def default_language(engine: str) -> str:
    if engine == "windows":
        return get_engine("windows").lang
    return "multi"


def get_engine(name: str, lang: str | None = None):
    if name not in ENGINES:
        raise ValueError(f"{name} ({', '.join(ENGINES)})")
    key = (name, lang)
    if key not in _cache:
        _cache[key] = ENGINES[name](lang)
    return _cache[key]


def recognize_file(path: Path | str, engine: str = "windows", lang: str | None = None) -> OcrResult:
    import time

    path = Path(path)
    if not is_image(path):
        raise ValueError(tr("not_image", name=path.name))
    eng = get_engine(engine, lang)
    t0 = time.perf_counter()
    lines = eng.recognize(load_image(path))
    return OcrResult(path=path, lines=lines, engine=engine, lang=eng.lang,
                     seconds=time.perf_counter() - t0)


def download_models() -> int:
    """Lädt alle RapidOCR-Sprachmodelle (einmalig, mit Internet)."""
    from rapidocr.inference_engine.base import FileInfo
    from rapidocr.utils.download_models import download_task
    from rapidocr.utils.typings import EngineType, LangRec, ModelType, OCRVersion, TaskType

    failed = 0
    for lang in RAPID_LANGS:
        try:
            target = rapid_model_file(lang)
            if not target.exists():
                # RapidOCR lädt Erkennungsmodelle sonst erst beim ersten Text
                download_task(target.parent, FileInfo(
                    EngineType.ONNXRUNTIME, OCRVersion.PPOCRV5, TaskType.REC,
                    LangRec(lang), ModelType.MOBILE))
            ok = target.exists()
        except Exception as exc:
            ok = False
            print(f"  {lang}: {exc}")
        print(f"  {lang:<11} {'OK' if ok else 'FEHLER'}")
        failed += not ok
    return failed


if __name__ == "__main__":
    if sys.argv[1:] == ["--download-models"]:
        print("RapidOCR-Sprachmodelle:")
        sys.exit(1 if download_models() else 0)
    print(__doc__)

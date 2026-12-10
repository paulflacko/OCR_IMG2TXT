import sys
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ocr_engines as oe  # noqa: E402

LINES = ["Prüfstand Größe: 12,5 mm", "Überdruck bei 3.4 bar", "Hello World 2026"]
ENGINES = ["windows", "rapid"]


def norm(s: str) -> str:
    return " ".join(s.split())


def make_image(size=(900, 260), font_size=34, lines=LINES, mode="RGB"):
    img = Image.new(mode, size, "white" if mode == "RGB" else (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", font_size)
    for i, t in enumerate(lines):
        d.text((30, 30 + i * int(font_size * 2)), t, fill="black", font=f)
    return img


@pytest.mark.parametrize("engine", ENGINES)
@pytest.mark.parametrize("ext", ["png", "bmp", "jpg"])
def test_formats(tmp_path, engine, ext):
    p = tmp_path / f"bild.{ext}"
    make_image().save(p)
    res = oe.recognize_file(p, engine)
    assert [norm(x) for x in res.lines] == LINES


@pytest.mark.parametrize("engine", ENGINES)
def test_umlaut_path(tmp_path, engine):
    d = tmp_path / "Prüf Bilder Ä"
    d.mkdir()
    p = d / "größe.png"
    make_image().save(p)
    assert norm(oe.recognize_file(p, engine).text.splitlines()[0]) == LINES[0]


@pytest.mark.parametrize("engine", ENGINES)
def test_exif_rotation(tmp_path, engine):
    p = tmp_path / "foto.jpg"
    rotated = make_image().rotate(90, expand=True)  # Pixel liegen gedreht vor
    exif = Image.Exif()
    exif[0x0112] = 6  # "um 90 Grad im Uhrzeigersinn drehen"
    rotated.save(p, exif=exif)
    # Hier geht es um die Drehung; RapidOCR verschluckt bei JPEG gelegentlich
    # ein Leerzeichen, daher Vergleich ohne Leerzeichen.
    got = ["".join(x.split()) for x in oe.recognize_file(p, engine).lines]
    assert got == ["".join(x.split()) for x in LINES]


@pytest.mark.parametrize("engine", ENGINES)
def test_transparent_png(tmp_path, engine):
    p = tmp_path / "transparent.png"
    make_image(mode="RGBA").save(p)
    assert [norm(x) for x in oe.recognize_file(p, engine).lines] == LINES


def test_small_text_windows(tmp_path):
    p = tmp_path / "klein.png"
    make_image(size=(300, 120), font_size=12).save(p)
    assert [norm(x) for x in oe.recognize_file(p, "windows").lines] == LINES


@pytest.mark.parametrize("engine", ENGINES)
def test_blank_image(tmp_path, engine):
    p = tmp_path / "leer.png"
    Image.new("RGB", (400, 300), "white").save(p)
    assert oe.recognize_file(p, engine).lines == []


def test_wrong_format(tmp_path):
    p = tmp_path / "text.txt"
    p.write_text("x")
    with pytest.raises(ValueError):
        oe.recognize_file(p)


def test_find_images(tmp_path):
    for n in ["a.PNG", "b.jpeg", "c.bmp", "d.txt"]:
        (tmp_path / n).write_bytes(b"")
    assert [p.name for p in oe.find_images(tmp_path)] == ["a.PNG", "b.jpeg", "c.bmp"]

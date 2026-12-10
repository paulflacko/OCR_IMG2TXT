import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import ocr_app  # noqa: E402


def make(path: Path, line: str):
    img = Image.new("RGB", (700, 120), "white")
    ImageDraw.Draw(img).text((30, 30), line, fill="black",
                             font=ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 34))
    img.save(path)


def test_expand_paths_dedup_and_filter(tmp_path):
    make(tmp_path / "a.png", "Eins")
    (tmp_path / "notiz.txt").write_text("x")
    got = ocr_app.expand_paths([tmp_path, tmp_path / "a.png", tmp_path / "notiz.txt"])
    assert [p.name for p in got] == ["a.png"]


def test_cli_folder_to_file(tmp_path):
    make(tmp_path / "1.png", "Erste Seite")
    make(tmp_path / "2.jpg", "Zweite Seite Öl")
    out = tmp_path / "ergebnis.txt"
    rc = subprocess.run([sys.executable, str(HERE / "ocr_app.py"), str(tmp_path), "--out", str(out)],
                        capture_output=True, timeout=120).returncode
    assert rc == 0
    assert out.read_text(encoding="utf-8") == (
        "===== 1.png =====\nErste Seite\n\n===== 2.jpg =====\nZweite Seite Öl\n"
    )


def test_cli_stdout_single_rapid(tmp_path):
    make(tmp_path / "b.bmp", "Größe 12 mm")
    r = subprocess.run([sys.executable, str(HERE / "ocr_app.py"), str(tmp_path / "b.bmp"),
                        "--engine", "rapid"], capture_output=True, timeout=180)
    assert r.returncode == 0
    assert r.stdout.decode("utf-8").replace("\r\n", "\n") == "Größe 12 mm\n"


def test_cli_no_images(tmp_path):
    r = subprocess.run([sys.executable, str(HERE / "ocr_app.py"), str(tmp_path)],
                       capture_output=True, timeout=60)
    assert r.returncode == 1


def test_cli_text_language_cyrillic():
    fx = HERE / "tests" / "fixtures" / "sr_cyrl.png"
    r = subprocess.run([sys.executable, str(HERE / "ocr_app.py"), str(fx), "--engine", "rapid",
                        "--lang", "cyrillic"], capture_output=True, timeout=180)
    assert r.returncode == 0
    assert r.stdout.decode("utf-8").splitlines()[0] == "Добар дан! Како сте?"


def test_cli_list_languages():
    r = subprocess.run([sys.executable, str(HERE / "ocr_app.py"), "--list-languages"],
                       capture_output=True, timeout=60)
    out = r.stdout.decode("utf-8")
    assert r.returncode == 0 and "cyrillic" in out and "de-DE" in out

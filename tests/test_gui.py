"""Das Fenster: alle Oberflächensprachen, Textsprache, Schriftart, Erkennung."""
import time
import tkinter as tk
from pathlib import Path

import pytest

import i18n
import ocr_app

F = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def root():
    # Ein Tk-Hauptfenster für alle Tests: viele Tk()-Instanzen nacheinander in
    # einem Prozess lassen Tk gelegentlich an seinen eigenen Skripten scheitern.
    r = tk.Tk()
    r.withdraw()
    yield r
    r.destroy()


@pytest.fixture
def app(root):
    a = ocr_app.OcrApp(root, has_dnd=False)
    yield a
    for after_id in root.tk.splitlist(root.tk.call("after", "info")):
        root.after_cancel(after_id)
    for w in root.winfo_children():
        w.destroy()
    i18n.set_language("de")


def wait_done(app, timeout=60):
    end = time.time() + timeout
    while app.pending() and time.time() < end:
        app.root.update()
        time.sleep(0.05)
    app.root.update()
    assert not app.pending()


def button_texts(app):
    return {key: str(w.cget("text")) for w, key in app.i18n_widgets}


@pytest.mark.parametrize("code", list(i18n.UI_LANGUAGES))
def test_every_ui_language(app, code):
    app.set_ui_language(code)
    assert app.root.title() == i18n.tr("app_title")
    for key, text in button_texts(app).items():
        assert text == i18n.tr(key)
    assert app.menu.entrycget(1, "label") == i18n.tr("menu_file")
    assert app.engine_box.get() == i18n.tr("engine_windows")
    assert i18n.load_settings()["ui_lang"] == code


def test_recognize_with_chosen_text_language(app):
    app.engine_box.current(app.engines.index("rapid"))
    app._engine_changed()
    app.lang_box.current(app.lang_codes.index("cyrillic"))
    app._lang_changed()
    app.add_files([F / "sr_cyrl.png", F / "de.png"])
    wait_done(app)
    assert app.text.get("1.0", "end-1c").startswith("Добар дан!")
    app.select(1)  # anderes Bild anklicken -> dessen Text erscheint
    assert "12,5 mm" in app.text.get("1.0", "end-1c")
    assert i18n.load_settings()["ocr_lang"]["rapid"] == "cyrillic"


def test_switch_language_keeps_results(app):
    app.add_files([F / "de.png"])
    wait_done(app)
    app.set_ui_language("en")
    assert app.text.get("1.0", "end-1c").startswith("Prüfstand")
    assert app.status_var.get().startswith("de.png:")


def test_font_choice_applied_and_saved(app):
    app.set_font("Arial", 14)
    assert app.text.cget("font") in ("Arial 14", "{Arial} 14") or "Arial" in str(app.text.cget("font"))
    s = i18n.load_settings()
    assert (s["font_family"], s["font_size"]) == ("Arial", 14)


def test_font_dialog_filter(app):
    dlg = ocr_app.FontDialog(app)
    dlg.filter_var.set("segoe ui")
    assert dlg.shown and all("segoe ui" in f.lower() for f in dlg.shown)
    dlg.listbox.selection_set(0)
    dlg.size_var.set(16)
    dlg.ok()
    assert app.font == (dlg.shown[0], 16)

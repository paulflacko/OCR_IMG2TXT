"""Bild-zu-Text (OCR) - Fenster und Kommandozeile, komplett offline.

Fenster:        python ocr_app.py [--gui BILD|ORDNER ...]
Kommandozeile:  python ocr_app.py BILD|ORDNER [...] [--engine windows|rapid] [--lang CODE] [--out datei.txt]
                python ocr_app.py --list-languages
"""

from __future__ import annotations

import argparse
import queue
import sys
import threading
import traceback
from pathlib import Path

import i18n
import ocr_engines as oe
from i18n import tr

FONT_SAMPLE = "Aa Ää Ćć Жж Ωω 中文 日本語 한국어 العربية हिन्दी ไทย"
DEFAULT_FONT = ("Segoe UI", 11)


def expand_paths(items) -> list[Path]:
    """Dateien und Ordner -> Liste von Bilddateien (ohne Doppelte)."""
    out: list[Path] = []
    for item in items:
        p = Path(item)
        if p.is_dir():
            out.extend(oe.find_images(p))
        elif p.is_file() and oe.is_image(p):
            out.append(p)
    seen, unique = set(), []
    for p in out:
        key = str(p.resolve()).lower()
        if key not in seen:
            seen.add(key)
            unique.append(p)
    return unique


def format_results(results) -> str:
    if len(results) == 1:
        return results[0].text + "\n"
    return "\n".join(f"===== {r.path.name} =====\n{r.text}\n" for r in results)


# ----------------------------------------------------------------- Kommandozeile
def run_cli(argv) -> int:
    ap = argparse.ArgumentParser(description=tr("cli_desc"))
    ap.add_argument("pfade", nargs="*", help=tr("cli_paths"))
    ap.add_argument("--engine", choices=list(oe.ENGINES), default="windows", help=tr("cli_engine"))
    ap.add_argument("--lang", help=tr("cli_lang", choices=", ".join(oe.RAPID_LANGS)))
    ap.add_argument("--out", help=tr("cli_out"))
    ap.add_argument("--list-languages", action="store_true", help=tr("cli_list"))
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    if args.list_languages:
        for eng in oe.ENGINES:
            print(f"{eng}:")
            for code in oe.list_languages(eng):
                print(f"  {code:<12} {oe.language_label(eng, code)}")
        return 0
    files = expand_paths(args.pfade)
    if not files:
        print(tr("cli_none"), file=sys.stderr)
        return 1
    results, failed = [], 0
    for f in files:
        try:
            results.append(oe.recognize_file(f, args.engine, args.lang))
        except Exception as exc:  # weiter mit den übrigen Bildern
            failed += 1
            print(tr("cli_failed", path=f, error=exc), file=sys.stderr)
    text = format_results(results) if results else ""
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(tr("cli_written", count=len(results), path=args.out), file=sys.stderr)
    else:
        sys.stdout.write(text)
    return 1 if failed else 0


# ------------------------------------------------------------------------ Fenster
class OcrApp:
    """Hauptfenster. Erkennung läuft in einem Hintergrund-Thread."""

    def __init__(self, root, has_dnd: bool = False):
        import tkinter as tk
        from tkinter import ttk

        self.tk, self.ttk, self.root, self.has_dnd = tk, ttk, root, has_dnd
        settings = i18n.load_settings()
        self.engines = list(oe.ENGINES)
        self.engine = settings.get("engine") if settings.get("engine") in self.engines else "windows"
        self.ocr_lang: dict = settings.get("ocr_lang") or {}
        self.font = (settings.get("font_family") or DEFAULT_FONT[0], int(settings.get("font_size") or DEFAULT_FONT[1]))

        self.files: list[Path] = []
        self.results: dict[Path, object] = {}  # Path -> OcrResult oder Fehlertext
        self.shown: Path | None = None           # Bild, dessen Text angezeigt wird
        self.lang_codes: list[str] = []
        self.status = ("status_start" if has_dnd else "status_start_nodnd", {})
        self.preview_img = None
        self.preview_photo = None
        self.i18n_widgets: list[tuple] = []
        self.jobs: queue.Queue = queue.Queue()
        self.events: queue.Queue = queue.Queue()
        threading.Thread(target=self._worker, daemon=True).start()

        self._build()
        self.apply_language()
        self._place_window()
        root.after(100, self._poll)
        root.after(150, self._set_columns)

    # -- Aufbau -------------------------------------------------------------
    def _t(self, widget, key):
        self.i18n_widgets.append((widget, key))
        return widget

    def _build(self):
        tk, ttk, root = self.tk, self.ttk, self.root
        bar = ttk.Frame(root, padding=6)
        bar.pack(side="top", fill="x")
        self._t(ttk.Button(bar, command=self.open_files), "open_images").pack(side="left")
        self._t(ttk.Button(bar, command=self.open_folder), "open_folder").pack(side="left", padx=(6, 0))
        ttk.Separator(bar, orient="vertical").pack(side="left", fill="y", padx=10)
        self._t(ttk.Label(bar), "engine").pack(side="left")
        self.engine_box = ttk.Combobox(bar, state="readonly", width=32)
        self.engine_box.pack(side="left", padx=(4, 0))
        self.engine_box.bind("<<ComboboxSelected>>", lambda e: self._engine_changed())
        self._t(ttk.Label(bar), "text_lang").pack(side="left", padx=(10, 0))
        self.lang_box = ttk.Combobox(bar, state="readonly", width=42)
        self.lang_box.pack(side="left", padx=(4, 0))
        self.lang_box.bind("<<ComboboxSelected>>", lambda e: self._lang_changed())
        self._t(ttk.Button(bar, command=self.rerun), "rerun").pack(side="left", padx=(6, 0))
        # Zweite Zeile: Aktionen für den Text (lange Übersetzungen passen so in jede Sprache)
        bar2 = ttk.Frame(root, padding=(6, 0, 6, 6))
        bar2.pack(side="top", fill="x")
        self._t(ttk.Button(bar2, command=self.copy_text), "copy").pack(side="left")
        self._t(ttk.Button(bar2, command=self.save_current), "save").pack(side="left", padx=(6, 0))
        self._t(ttk.Button(bar2, command=self.save_all), "save_all").pack(side="left", padx=(6, 0))
        self._t(ttk.Button(bar2, command=self.clear), "clear").pack(side="right")

        self.panes = ttk.PanedWindow(root, orient="horizontal")
        self.panes.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        left = ttk.Frame(self.panes)
        self._t(ttk.Label(left), "images").pack(anchor="w")
        self.listbox = tk.Listbox(left, activestyle="none", exportselection=False, width=32)
        self.listbox.pack(fill="both", expand=True)
        self.panes.add(left, weight=1)
        mid = ttk.Frame(self.panes)
        self._t(ttk.Label(mid), "preview").pack(anchor="w")
        self.canvas = tk.Canvas(mid, background="#2b2b2b", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.panes.add(mid, weight=3)
        right = ttk.Frame(self.panes)
        self._t(ttk.Label(right), "text_header").pack(anchor="w")
        self.text = tk.Text(right, wrap="word", undo=True, font=self.font)
        scroll = ttk.Scrollbar(right, command=self.text.yview)
        self.text.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.text.pack(fill="both", expand=True)
        self.panes.add(right, weight=3)

        self.progress = ttk.Progressbar(root, mode="determinate")
        self.progress.pack(side="bottom", fill="x")
        self.status_var = tk.StringVar()
        ttk.Label(root, textvariable=self.status_var, padding=(6, 2)).pack(side="bottom", fill="x")

        self.listbox.bind("<<ListboxSelect>>", lambda e: self._on_select())
        self.canvas.bind("<Configure>", self._draw_preview)
        root.bind("<Control-o>", lambda e: self.open_files())
        root.bind("<Control-s>", lambda e: self.save_current())
        if self.has_dnd:
            from tkinterdnd2 import DND_FILES
            root.drop_target_register(DND_FILES)
            root.dnd_bind("<<Drop>>", lambda e: self.add_files(root.tk.splitlist(e.data)))

    def _build_menu(self):
        tk = self.tk
        menu = tk.Menu(self.root)
        m_file = tk.Menu(menu, tearoff=False)
        m_file.add_command(label=tr("open_images"), accelerator="Ctrl+O", command=self.open_files)
        m_file.add_command(label=tr("open_folder"), command=self.open_folder)
        m_file.add_separator()
        m_file.add_command(label=tr("save"), accelerator="Ctrl+S", command=self.save_current)
        m_file.add_command(label=tr("save_all"), command=self.save_all)
        m_file.add_separator()
        m_file.add_command(label=tr("menu_exit"), command=self.root.destroy)
        menu.add_cascade(label=tr("menu_file"), menu=m_file)
        m_view = tk.Menu(menu, tearoff=False)
        m_lang = tk.Menu(m_view, tearoff=False)
        self.ui_lang_var = tk.StringVar(value=i18n.get_language())
        for code, name in i18n.UI_LANGUAGES.items():
            m_lang.add_radiobutton(label=name, value=code, variable=self.ui_lang_var,
                                   command=lambda c=code: self.set_ui_language(c))
        m_view.add_cascade(label=tr("menu_ui_lang"), menu=m_lang)
        m_view.add_command(label=tr("menu_font"), command=self.choose_font)
        menu.add_cascade(label=tr("menu_view"), menu=m_view)
        self.root.config(menu=menu)
        self.menu = menu

    def _place_window(self):
        root = self.root
        scale = root.winfo_fpixels("1i") / 96  # Bildschirmskalierung 125 %, 150 % ...
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        w, h = min(int(1500 * scale), int(sw * 0.94)), min(int(820 * scale), int(sh * 0.85))
        root.geometry(f"{w}x{h}+{(sw - w) // 2}+{max(0, (sh - h) // 3)}")
        root.minsize(int(900 * scale), int(500 * scale))

    def _set_columns(self):
        w = self.panes.winfo_width()
        self.panes.sashpos(0, int(w * 0.17))
        self.panes.sashpos(1, int(w * 0.57))

    # -- Sprache der Oberfläche --------------------------------------------
    def set_ui_language(self, code: str):
        i18n.set_language(code)
        i18n.save_settings(ui_lang=code)
        self.apply_language()

    def apply_language(self):
        self.root.title(tr("app_title"))
        for widget, key in self.i18n_widgets:
            widget.configure(text=tr(key))
        self._build_menu()
        self.engine_box.configure(values=[oe.engine_label(e) for e in self.engines])
        self.engine_box.current(self.engines.index(self.engine))
        self._fill_languages()
        self._render_status()
        if self.shown is not None:
            self._show(self.shown)

    # -- Erkennung und Textsprache -----------------------------------------
    def _fill_languages(self):
        try:
            self.lang_codes = oe.list_languages(self.engine)
        except Exception:
            self.lang_codes = []
        labels = [oe.language_label(self.engine, c) for c in self.lang_codes]
        self.lang_box.configure(values=labels)
        wanted = self.ocr_lang.get(self.engine)
        if wanted not in self.lang_codes:
            try:
                wanted = oe.default_language(self.engine)
            except Exception:
                wanted = None
        if wanted in self.lang_codes:
            self.lang_box.current(self.lang_codes.index(wanted))
        elif self.lang_codes:
            self.lang_box.current(0)

    def current_lang(self) -> str | None:
        i = self.lang_box.current()
        return self.lang_codes[i] if 0 <= i < len(self.lang_codes) else None

    def _engine_changed(self):
        self.engine = self.engines[self.engine_box.current()]
        self._fill_languages()
        i18n.save_settings(engine=self.engine)

    def _lang_changed(self):
        self.ocr_lang[self.engine] = self.current_lang()
        i18n.save_settings(ocr_lang=self.ocr_lang)

    def _worker(self):
        while True:
            path, engine, lang = self.jobs.get()
            try:
                self.events.put((path, oe.recognize_file(path, engine, lang)))
            except Exception as exc:
                traceback.print_exc()
                self.events.put((path, tr("error", error=exc)))

    def _queue(self, paths):
        for p in paths:
            self.jobs.put((p, self.engine, self.current_lang()))

    # -- Liste ------------------------------------------------------------
    def _label(self, p: Path) -> str:
        r = self.results.get(p)
        mark = "..." if r is None else ("!" if isinstance(r, str) else "OK")
        return f"[{mark}] {p.name}"

    def _refresh_row(self, i: int):
        was_selected = i in self.listbox.curselection()
        self.listbox.delete(i)
        self.listbox.insert(i, self._label(self.files[i]))
        if was_selected:
            self.listbox.selection_set(i)

    def pending(self) -> int:
        return sum(1 for p in self.files if p not in self.results)

    def _set_status(self, key, **kwargs):
        self.status = (key, kwargs)
        self._render_status()

    def _render_status(self):
        key, kwargs = self.status
        self.status_var.set(tr(key, **kwargs))

    def _update_progress(self):
        total = len(self.files)
        done = total - self.pending()
        self.progress.configure(maximum=max(total, 1), value=done)
        if total and done < total:
            self._set_status("progress", done=done, total=total)

    def add_files(self, paths):
        new = [p for p in expand_paths(paths) if p not in self.files]
        if not new:
            if paths:
                self._set_status("no_new")
            return
        first_new = len(self.files)
        for p in new:
            self.files.append(p)
            self.listbox.insert("end", self._label(p))
        self._queue(new)
        if self.shown is None:
            self.listbox.selection_set(first_new)
            self.shown = self.files[first_new]
            self._show(self.shown)
        self._update_progress()

    def open_files(self):
        from tkinter import filedialog
        paths = filedialog.askopenfilenames(title=tr("dlg_images"), filetypes=[
            (tr("ft_images"), "*.bmp *.png *.jpg *.jpeg *.jpe *.jfif"), (tr("ft_all"), "*.*")])
        self.add_files(paths)

    def open_folder(self):
        from tkinter import filedialog
        d = filedialog.askdirectory(title=tr("dlg_folder"))
        if d:
            self.add_files([d])

    def rerun(self, all_images: bool | None = None):
        from tkinter import messagebox
        if not self.files:
            return
        if all_images is None:
            all_images = messagebox.askyesno(tr("app_title"), tr("ask_rerun_all"))
        targets = list(self.files) if all_images else [p for p in [self.shown] if p]
        for p in targets:
            self.results.pop(p, None)
            self._refresh_row(self.files.index(p))
        self._queue(targets)
        if self.shown is not None:
            self._show(self.shown)
        self._update_progress()

    def clear(self):
        from tkinter import messagebox
        if self.pending():
            messagebox.showinfo(tr("app_title"), tr("wait_clear"))
            return
        self.files.clear()
        self.results.clear()
        self.listbox.delete(0, "end")
        self.text.delete("1.0", "end")
        self.canvas.delete("all")
        self.preview_img, self.shown = None, None
        self.progress.configure(value=0)
        self._set_status("cleared")

    # -- Anzeige ----------------------------------------------------------
    def _show(self, p: Path):
        try:
            self.preview_img = oe.load_image(p)
        except Exception as exc:
            self.preview_img = None
            self._set_status("load_failed", error=exc)
        self._draw_preview()
        self.text.delete("1.0", "end")
        r = self.results.get(p)
        if r is None:
            self.text.insert("1.0", tr("recognizing"))
        elif isinstance(r, str):
            self.text.insert("1.0", r)
        else:
            self.text.insert("1.0", r.text)
            if not self.pending():
                self._set_status("result_status", name=p.name, lines=len(r.lines),
                                 seconds=f"{r.seconds:.2f}", engine=oe.engine_label(r.engine),
                                 language=oe.language_label(r.engine, r.lang))
        self.text.edit_reset()

    def _draw_preview(self, _event=None):
        from PIL import ImageTk
        self.canvas.delete("all")
        img = self.preview_img
        if img is None:
            return
        cw, ch = max(self.canvas.winfo_width(), 10), max(self.canvas.winfo_height(), 10)
        f = min(cw / img.width, ch / img.height, 1.0)
        shown = img.resize((max(1, int(img.width * f)), max(1, int(img.height * f))))
        self.preview_photo = ImageTk.PhotoImage(shown)
        self.canvas.create_image(cw // 2, ch // 2, image=self.preview_photo, anchor="center")

    def _store_edit(self):
        """Bearbeiteten Text des angezeigten Bildes übernehmen."""
        r = self.results.get(self.shown) if self.shown else None
        if r is not None and not isinstance(r, str):
            r.lines = self.text.get("1.0", "end-1c").split("\n")

    def _on_select(self):
        sel = self.listbox.curselection()
        p = self.files[sel[0]] if sel else None
        if p is None or p == self.shown:
            return
        self._store_edit()
        self.shown = p
        self._show(p)

    def select(self, index: int):
        self.listbox.selection_clear(0, "end")
        self.listbox.selection_set(index)
        self._on_select()

    def copy_text(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.text.get("1.0", "end-1c"))
        self._set_status("copied")

    def save_current(self):
        from tkinter import filedialog
        p = self.shown
        if p is None:
            return
        target = filedialog.asksaveasfilename(
            title=tr("dlg_save"), defaultextension=".txt", initialdir=str(p.parent),
            initialfile=p.stem + ".txt", filetypes=[(tr("ft_text"), "*.txt")])
        if target:
            Path(target).write_text(self.text.get("1.0", "end-1c") + "\n", encoding="utf-8")
            self._set_status("saved", path=target)

    def save_all(self):
        from tkinter import filedialog
        self._store_edit()
        done = [self.results[p] for p in self.files
                if p in self.results and not isinstance(self.results[p], str)]
        if not done:
            return
        target = filedialog.asksaveasfilename(
            title=tr("dlg_save_all"), defaultextension=".txt", initialdir=str(done[0].path.parent),
            initialfile=tr("all_file_name"), filetypes=[(tr("ft_text"), "*.txt")])
        if target:
            Path(target).write_text(format_results(done), encoding="utf-8")
            self._set_status("saved_all", count=len(done), path=target)

    # -- Schriftart --------------------------------------------------------
    def set_font(self, family: str, size: int):
        self.font = (family, int(size))
        self.text.configure(font=self.font)
        i18n.save_settings(font_family=family, font_size=int(size))

    def choose_font(self):
        FontDialog(self)

    # -- Ergebnisse aus dem Hintergrund-Thread -----------------------------
    def _poll(self):
        try:
            while True:
                path, payload = self.events.get_nowait()
                if path not in self.files:
                    continue
                self.results[path] = payload
                self._refresh_row(self.files.index(path))
                self._update_progress()
                if not self.pending():
                    errors = sum(1 for r in self.results.values() if isinstance(r, str))
                    if errors:
                        self._set_status("done_errors", count=len(self.files), errors=errors)
                    else:
                        self._set_status("done", count=len(self.files))
                if path == self.shown:
                    self._show(path)
        except queue.Empty:
            pass
        self.root.after(100, self._poll)


class FontDialog:
    """Schriftart und -größe für den Textbereich, mit Vorschau in vielen Schriften."""

    def __init__(self, app: OcrApp):
        import tkinter as tk
        from tkinter import font as tkfont
        from tkinter import ttk

        self.app = app
        self.families = sorted({f for f in tkfont.families(app.root) if not f.startswith("@")},
                               key=str.lower)
        top = self.top = tk.Toplevel(app.root)
        top.title(tr("font_title"))
        top.transient(app.root)
        frm = ttk.Frame(top, padding=10)
        frm.pack(fill="both", expand=True)
        ttk.Label(frm, text=tr("font_filter")).grid(row=0, column=0, sticky="w")
        self.filter_var = tk.StringVar()
        ent = ttk.Entry(frm, textvariable=self.filter_var, width=30)
        ent.grid(row=0, column=1, sticky="we", padx=(6, 0))
        self.filter_var.trace_add("write", lambda *a: self._fill())
        ttk.Label(frm, text=tr("font_family")).grid(row=1, column=0, sticky="nw", pady=(8, 0))
        self.listbox = tk.Listbox(frm, height=14, exportselection=False)
        self.listbox.grid(row=1, column=1, sticky="nsew", padx=(6, 0), pady=(8, 0))
        self.listbox.bind("<<ListboxSelect>>", lambda e: self._update_preview())
        ttk.Label(frm, text=tr("font_size")).grid(row=2, column=0, sticky="w", pady=(8, 0))
        self.size_var = tk.IntVar(value=app.font[1])
        ttk.Spinbox(frm, from_=6, to=48, textvariable=self.size_var, width=6,
                    command=self._update_preview).grid(row=2, column=1, sticky="w", padx=(6, 0), pady=(8, 0))
        ttk.Label(frm, text=tr("font_preview")).grid(row=3, column=0, sticky="nw", pady=(8, 0))
        self.preview = tk.Label(frm, text=FONT_SAMPLE, anchor="w", justify="left",
                                background="white", relief="solid", borderwidth=1, padx=8, pady=8)
        self.preview.grid(row=3, column=1, sticky="we", padx=(6, 0), pady=(8, 0))
        btns = ttk.Frame(frm)
        btns.grid(row=4, column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(btns, text=tr("ok"), command=self.ok).pack(side="left")
        ttk.Button(btns, text=tr("cancel"), command=top.destroy).pack(side="left", padx=(6, 0))
        frm.columnconfigure(1, weight=1)
        frm.rowconfigure(1, weight=1)
        self.selected = app.font[0]
        self._fill()
        self._update_preview()
        ent.focus_set()

    def _fill(self):
        q = self.filter_var.get().lower()
        self.shown = [f for f in self.families if q in f.lower()]
        self.listbox.delete(0, "end")
        for f in self.shown:
            self.listbox.insert("end", f)
        if self.selected in self.shown:
            i = self.shown.index(self.selected)
            self.listbox.selection_set(i)
            self.listbox.see(i)

    def _update_preview(self):
        sel = self.listbox.curselection()
        if sel:
            self.selected = self.shown[sel[0]]
        try:
            size = int(self.size_var.get())
        except Exception:
            size = self.app.font[1]
        self.preview.configure(font=(self.selected, size))

    def ok(self):
        self._update_preview()
        try:
            size = int(self.size_var.get())
        except Exception:
            size = self.app.font[1]
        self.app.set_font(self.selected, max(6, min(48, size)))
        self.top.destroy()


def run_gui(initial=()) -> None:
    try:  # scharfe Darstellung bei skalierten Bildschirmen
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    try:
        from tkinterdnd2 import TkinterDnD
        root, has_dnd = TkinterDnD.Tk(), True
    except Exception:
        import tkinter as tk
        root, has_dnd = tk.Tk(), False
    app = OcrApp(root, has_dnd)
    if initial:
        root.after(200, lambda: app.add_files(initial))
    root.mainloop()


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "--gui":
        run_gui(argv[1:])
        return 0
    if argv:
        return run_cli(argv)
    run_gui()
    return 0


if __name__ == "__main__":
    sys.exit(main())

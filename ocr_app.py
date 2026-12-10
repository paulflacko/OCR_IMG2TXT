"""Bild-zu-Text (OCR) - Fenster und Kommandozeile, komplett offline.

Fenster:        python ocr_app.py
Kommandozeile:  python ocr_app.py BILD|ORDNER [...] [--engine windows|rapid] [--out datei.txt]
"""

from __future__ import annotations

import argparse
import queue
import sys
import threading
import traceback
from pathlib import Path

import ocr_engines as oe

APP_TITLE = "Bild-zu-Text (OCR, offline)"
FILETYPES = [
    ("Bilder (BMP, PNG, JPEG)", "*.bmp *.png *.jpg *.jpeg *.jpe *.jfif"),
    ("Alle Dateien", "*.*"),
]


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
    parts = [f"===== {r.path.name} =====\n{r.text}\n" for r in results]
    return "\n".join(parts)


# ----------------------------------------------------------------- Kommandozeile
def run_cli(argv) -> int:
    ap = argparse.ArgumentParser(description="Text aus BMP/PNG/JPEG-Bildern erkennen (offline).")
    ap.add_argument("pfade", nargs="+", help="Bilddateien oder Ordner")
    ap.add_argument("--engine", choices=list(oe.ENGINES), default="windows",
                    help="windows = eingebaute Windows-OCR (Standard), rapid = RapidOCR")
    ap.add_argument("--out", help="Text in diese Datei schreiben (UTF-8) statt auf den Bildschirm")
    args = ap.parse_args(argv)

    files = expand_paths(args.pfade)
    if not files:
        print("Keine BMP/PNG/JPEG-Bilder gefunden.", file=sys.stderr)
        return 1
    results, failed = [], 0
    for f in files:
        try:
            results.append(oe.recognize_file(f, args.engine))
        except Exception as exc:  # weiter mit den übrigen Bildern
            failed += 1
            print(f"Fehler bei {f}: {exc}", file=sys.stderr)
    text = format_results(results) if results else ""
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"{len(results)} Bild(er) -> {args.out}", file=sys.stderr)
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stdout.write(text)
    return 1 if failed else 0


# ------------------------------------------------------------------------ Fenster
def run_gui(initial=()) -> None:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    from PIL import ImageTk

    try:  # scharfe Darstellung bei skalierten Bildschirmen
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass

    try:
        from tkinterdnd2 import DND_FILES, TkinterDnD
        root = TkinterDnD.Tk()
        has_dnd = True
    except Exception:
        root = tk.Tk()
        has_dnd = False

    root.title(APP_TITLE)
    # Fenstergroesse an die Bildschirmskalierung anpassen (125 %, 150 % ...)
    scale = root.winfo_fpixels("1i") / 96
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    win_w = min(int(1400 * scale), int(sw * 0.92))
    win_h = min(int(820 * scale), int(sh * 0.85))
    root.geometry(f"{win_w}x{win_h}+{(sw - win_w) // 2}+{max(0, (sh - win_h) // 3)}")
    root.minsize(int(900 * scale), int(500 * scale))

    files: list[Path] = []
    results: dict[Path, object] = {}   # Path -> OcrResult oder Fehlertext
    jobs: queue.Queue = queue.Queue()
    events: queue.Queue = queue.Queue()
    status_var = tk.StringVar(value="Bilder öffnen oder ins Fenster ziehen.")
    preview = {"img": None, "photo": None}
    shown_path = {"p": None}   # Bild, dessen Text gerade angezeigt wird

    # -- Hintergrund-Arbeiter: erkennt nacheinander, Fenster bleibt bedienbar
    def worker():
        while True:
            path, engine = jobs.get()
            try:
                events.put(("ok", path, oe.recognize_file(path, engine)))
            except Exception as exc:
                traceback.print_exc()
                events.put(("err", path, f"Fehler: {exc}"))

    threading.Thread(target=worker, daemon=True).start()

    # -- Aufbau
    bar = ttk.Frame(root, padding=6)
    bar.pack(side="top", fill="x")
    ttk.Button(bar, text="Bilder öffnen...", command=lambda: open_files()).pack(side="left")
    ttk.Button(bar, text="Ordner öffnen...", command=lambda: open_folder()).pack(side="left", padx=(6, 0))
    ttk.Separator(bar, orient="vertical").pack(side="left", fill="y", padx=10)
    ttk.Label(bar, text="Erkennung:").pack(side="left")
    labels = list(oe.ENGINE_LABELS.values())
    keys = list(oe.ENGINE_LABELS.keys())
    engine_box = ttk.Combobox(bar, values=labels, state="readonly", width=30)
    engine_box.current(0)
    engine_box.pack(side="left", padx=(4, 0))
    ttk.Button(bar, text="Neu erkennen", command=lambda: rerun()).pack(side="left", padx=(6, 0))
    ttk.Separator(bar, orient="vertical").pack(side="left", fill="y", padx=10)
    ttk.Button(bar, text="Text kopieren", command=lambda: copy_text()).pack(side="left")
    ttk.Button(bar, text="Text speichern...", command=lambda: save_current()).pack(side="left", padx=(6, 0))
    ttk.Button(bar, text="Alle Texte speichern...", command=lambda: save_all()).pack(side="left", padx=(6, 0))
    ttk.Button(bar, text="Liste leeren", command=lambda: clear()).pack(side="right")

    panes = ttk.PanedWindow(root, orient="horizontal")
    panes.pack(fill="both", expand=True, padx=6, pady=(0, 6))

    left = ttk.Frame(panes)
    ttk.Label(left, text="Bilder").pack(anchor="w")
    listbox = tk.Listbox(left, activestyle="none", exportselection=False, width=32)
    listbox.pack(fill="both", expand=True)
    panes.add(left, weight=1)

    mid = ttk.Frame(panes)
    ttk.Label(mid, text="Vorschau").pack(anchor="w")
    canvas = tk.Canvas(mid, background="#2b2b2b", highlightthickness=0)
    canvas.pack(fill="both", expand=True)
    panes.add(mid, weight=3)

    right = ttk.Frame(panes)
    ttk.Label(right, text="Erkannter Text (bearbeitbar)").pack(anchor="w")
    text = tk.Text(right, wrap="word", undo=True, font=("Consolas", 11))
    scroll = ttk.Scrollbar(right, command=text.yview)
    text.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    text.pack(fill="both", expand=True)
    panes.add(right, weight=3)

    progress = ttk.Progressbar(root, mode="determinate")
    progress.pack(side="bottom", fill="x")
    ttk.Label(root, textvariable=status_var, padding=(6, 2)).pack(side="bottom", fill="x")

    # -- Logik
    def current_engine() -> str:
        return keys[engine_box.current()]

    def selected() -> Path | None:
        sel = listbox.curselection()
        return files[sel[0]] if sel else None

    def list_label(p: Path) -> str:
        r = results.get(p)
        mark = "..." if r is None else ("!" if isinstance(r, str) else "OK")
        return f"[{mark}] {p.name}"

    def refresh_row(i: int):
        was_selected = i in listbox.curselection()
        listbox.delete(i)
        listbox.insert(i, list_label(files[i]))
        if was_selected:
            listbox.selection_set(i)

    def pending() -> int:
        return sum(1 for p in files if p not in results)

    def update_progress():
        total = len(files)
        done = total - pending()
        progress.configure(maximum=max(total, 1), value=done)
        if total and done < total:
            status_var.set(f"Erkenne Text ... {done}/{total}")

    def add_files(paths):
        new = [p for p in expand_paths(paths) if p not in files]
        if not new:
            if paths:
                status_var.set("Keine neuen BMP/PNG/JPEG-Bilder gefunden.")
            return
        eng = current_engine()
        first_new = len(files)
        for p in new:
            files.append(p)
            listbox.insert("end", list_label(p))
            jobs.put((p, eng))
        if shown_path["p"] is None:
            listbox.selection_set(first_new)
            shown_path["p"] = files[first_new]
            show(files[first_new])
        update_progress()

    def open_files():
        paths = filedialog.askopenfilenames(title="Bilder auswählen", filetypes=FILETYPES)
        add_files(paths)

    def open_folder():
        d = filedialog.askdirectory(title="Ordner mit Bildern auswählen")
        if d:
            add_files([d])

    def rerun():
        if not files:
            return
        eng = current_engine()
        targets = files if messagebox.askyesno(
            APP_TITLE, "Alle Bilder neu erkennen?\n\n(Nein = nur das ausgewählte Bild)"
        ) else [p for p in [selected()] if p]
        for p in targets:
            results.pop(p, None)
            refresh_row(files.index(p))
            jobs.put((p, eng))
        if shown_path["p"] is not None:
            show(shown_path["p"])
        update_progress()

    def clear():
        if pending():
            messagebox.showinfo(APP_TITLE, "Bitte warten, bis die Erkennung fertig ist.")
            return
        files.clear()
        results.clear()
        listbox.delete(0, "end")
        text.delete("1.0", "end")
        canvas.delete("all")
        preview["img"] = None
        shown_path["p"] = None
        progress.configure(value=0)
        status_var.set("Liste geleert.")

    def show(p: Path):
        try:
            preview["img"] = oe.load_image(p)
        except Exception as exc:
            preview["img"] = None
            status_var.set(f"Bild kann nicht geladen werden: {exc}")
        draw_preview()
        text.delete("1.0", "end")
        r = results.get(p)
        if r is None:
            text.insert("1.0", "(Text wird erkannt ...)")
        elif isinstance(r, str):
            text.insert("1.0", r)
        else:
            text.insert("1.0", r.text)
            lang = getattr(oe.get_engine(r.engine), "language", "")
            status_var.set(
                f"{p.name}: {len(r.lines)} Zeile(n), {r.seconds:.2f} s, "
                f"{oe.ENGINE_LABELS[r.engine]} - {lang}"
            )
        text.edit_reset()

    def draw_preview(_event=None):
        canvas.delete("all")
        img = preview["img"]
        if img is None:
            return
        cw, ch = max(canvas.winfo_width(), 10), max(canvas.winfo_height(), 10)
        f = min(cw / img.width, ch / img.height, 1.0)
        shown = img.resize((max(1, int(img.width * f)), max(1, int(img.height * f))))
        preview["photo"] = ImageTk.PhotoImage(shown)
        canvas.create_image(cw // 2, ch // 2, image=preview["photo"], anchor="center")

    def store_edit():
        """Bearbeiteten Text des angezeigten Bildes übernehmen."""
        p = shown_path["p"]
        r = results.get(p) if p else None
        if r is not None and not isinstance(r, str):
            r.lines = text.get("1.0", "end-1c").split("\n")

    def on_select(_event=None):
        p = selected()
        if p is None or p == shown_path["p"]:
            return
        store_edit()
        shown_path["p"] = p
        show(p)

    def copy_text():
        root.clipboard_clear()
        root.clipboard_append(text.get("1.0", "end-1c"))
        status_var.set("Text in die Zwischenablage kopiert.")

    def save_current():
        p = shown_path["p"]
        if p is None:
            return
        target = filedialog.asksaveasfilename(
            title="Text speichern", defaultextension=".txt",
            initialdir=str(p.parent), initialfile=p.stem + ".txt",
            filetypes=[("Textdatei", "*.txt")],
        )
        if target:
            Path(target).write_text(text.get("1.0", "end-1c") + "\n", encoding="utf-8")
            status_var.set(f"Gespeichert: {target}")

    def save_all():
        store_edit()
        done = [results[p] for p in files if p in results and not isinstance(results[p], str)]
        if not done:
            return
        target = filedialog.asksaveasfilename(
            title="Alle Texte in eine Datei speichern", defaultextension=".txt",
            initialdir=str(done[0].path.parent), initialfile="OCR-Ergebnis.txt",
            filetypes=[("Textdatei", "*.txt")],
        )
        if target:
            Path(target).write_text(format_results(done), encoding="utf-8")
            status_var.set(f"{len(done)} Text(e) gespeichert: {target}")

    def poll():
        try:
            while True:
                kind, path, payload = events.get_nowait()
                if path not in files:
                    continue
                results[path] = payload
                refresh_row(files.index(path))
                if path == shown_path["p"]:
                    show(path)
                update_progress()
                if not pending():
                    errors = sum(1 for r in results.values() if isinstance(r, str))
                    status_var.set(
                        f"Fertig: {len(files)} Bild(er)" + (f", {errors} mit Fehler" if errors else "")
                        + ". Bild links anklicken, um den Text zu sehen."
                    )
        except queue.Empty:
            pass
        root.after(100, poll)

    listbox.bind("<<ListboxSelect>>", lambda e: on_select())
    canvas.bind("<Configure>", draw_preview)
    root.bind("<Control-o>", lambda e: open_files())
    root.bind("<Control-s>", lambda e: save_current())

    if has_dnd:
        def on_drop(event):
            add_files(root.tk.splitlist(event.data))
        root.drop_target_register(DND_FILES)
        root.dnd_bind("<<Drop>>", on_drop)
    else:
        status_var.set("Bilder öffnen (Strg+O). Ziehen ins Fenster ist ohne tkinterdnd2 nicht möglich.")

    def set_columns():
        w = panes.winfo_width()
        panes.sashpos(0, int(w * 0.18))
        panes.sashpos(1, int(w * 0.58))

    root.after(100, poll)
    root.after(150, set_columns)
    if initial:
        root.after(200, lambda: add_files(initial))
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

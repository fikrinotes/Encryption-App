"""Hill Cipher App - an app by Fikri Mulyana Setiawan.

Modern desktop UI built with CustomTkinter. Encrypts and decrypts files with
the Hill cipher in hill_cipher.py. Word, PowerPoint, Excel and text files keep
their look (only the letters change); other files become an encrypted .txt.

Light theme: blue & white.  Dark theme: deep green.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk

import hill_cipher

try:  # Drag & drop is optional: the app works without tkinterdnd2.
    from tkinterdnd2 import DND_FILES, TkinterDnD
    _BASE = (ctk.CTk, TkinterDnD.DnDWrapper)
    HAS_DND = True
except ImportError:  # pragma: no cover
    _BASE = (ctk.CTk,)
    HAS_DND = False

APP_TITLE = "Hill Cipher"

# ----------------------------------------------------------------- palette
# Every colour is (light theme, dark theme); CustomTkinter switches for us.
BG          = ("#eaf1fb", "#070d0a")
CARD        = ("#ffffff", "#0e1712")
CARD_BORDER = ("#dce6f5", "#18271f")
FIELD       = ("#f4f8fe", "#0a120e")
FIELD_LINE  = ("#d5e1f2", "#1d3127")
TEXT        = ("#0f1b33", "#e3f1e9")
MUTED       = ("#6a7a94", "#7c9a8a")
ACCENT      = ("#2563eb", "#15803d")   # blue / dark green
ACCENT_HOV  = ("#1d4ed8", "#166534")
ACCENT_TEXT = ("#2563eb", "#4ade80")   # accent used for text & outlines
ACCENT_SOFT = ("#e6eefd", "#0f2619")
ON_ACCENT   = ("#ffffff", "#ecfdf3")
SUCCESS     = ("#15803d", "#4ade80")
SUCCESS_BG  = ("#e8f7ee", "#0f2619")
ERROR       = ("#c2263b", "#f87171")
ERROR_BG    = ("#fdecee", "#2a1214")
# Left "hero" panel: solid blue in light mode, deep forest green in dark mode.
HERO_BG       = ("#2563eb", "#0b3320")
HERO_CHIP     = ("#3d77f2", "#124a2d")
HERO_CHIP_HOV = ("#5389f5", "#1a5c39")
HERO_TEXT     = ("#ffffff", "#eafbf1")
HERO_MUTED    = ("#cfe0ff", "#8fc4a5")
HERO_CHECK    = ("#ffffff", "#4ade80")

_FAMILY = "Segoe UI" if sys.platform.startswith("win") else None


def font(size: int, weight: str = "normal") -> ctk.CTkFont:
    return ctk.CTkFont(family=_FAMILY, size=size, weight=weight) if _FAMILY \
        else ctk.CTkFont(size=size, weight=weight)


def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n} B"


def open_in_explorer(path: Path) -> None:
    if sys.platform.startswith("win"):
        subprocess.run(["explorer", "/select,", str(path)])
    elif sys.platform == "darwin":
        subprocess.run(["open", "-R", str(path)])
    else:
        subprocess.run(["xdg-open", str(path.parent)])


# ------------------------------------------------------------ small widgets

class PillTabs(ctk.CTkFrame):
    """Two-option segmented control: the active option is a filled pill."""

    def __init__(self, master, values, variable: ctk.StringVar, command=None):
        super().__init__(master, fg_color=ACCENT_SOFT, corner_radius=14, height=48)
        self.variable, self.command, self.buttons = variable, command, {}
        for i, value in enumerate(values):
            self.grid_columnconfigure(i, weight=1, uniform="tab")
            b = ctk.CTkButton(self, text=value, height=38, corner_radius=11,
                              font=font(14, "bold"), border_width=0,
                              command=lambda v=value: self._select(v))
            b.grid(row=0, column=i, sticky="ew", padx=5, pady=5)
            self.buttons[value] = b
        variable.trace_add("write", lambda *_: self._paint())
        self._paint()

    def _select(self, value: str) -> None:
        self.variable.set(value)
        if self.command:
            self.command(value)

    def _paint(self) -> None:
        for value, b in self.buttons.items():
            if value == self.variable.get():
                b.configure(fg_color=ACCENT, hover_color=ACCENT_HOV, text_color=ON_ACCENT)
            else:
                b.configure(fg_color=ACCENT_SOFT, hover_color=FIELD_LINE, text_color=MUTED)

    def configure(self, require_redraw=False, **kwargs):
        state = kwargs.pop("state", None)
        if state is not None:
            for b in self.buttons.values():
                b.configure(state=state)
        super().configure(require_redraw, **kwargs)


class PasswordField(ctk.CTkFrame):
    """Rounded field with a focus glow and an optional show/hide eye."""

    def __init__(self, master, placeholder: str, on_change, on_submit, eye=None):
        super().__init__(master, fg_color=FIELD, corner_radius=12, border_width=2,
                         border_color=FIELD_LINE, height=50)
        self.grid_columnconfigure(0, weight=1)
        self.entry = ctk.CTkEntry(self, show="•", border_width=0, fg_color=FIELD,
                                  text_color=TEXT, placeholder_text=placeholder,
                                  placeholder_text_color=MUTED, font=font(14), height=40)
        self.entry.grid(row=0, column=0, sticky="ew", padx=(12, 4), pady=4)
        self.entry.bind("<KeyRelease>", lambda _e: on_change())
        self.entry.bind("<Return>", lambda _e: on_submit())
        self.entry.bind("<FocusIn>", lambda _e: self._focus(True))
        self.entry.bind("<FocusOut>", lambda _e: self._focus(False))
        self.error = False
        self.focused = False
        if eye:
            self.eye = ctk.CTkButton(self, text="👁", width=38, height=34, corner_radius=9,
                                     fg_color="transparent", hover_color=ACCENT_SOFT,
                                     text_color=MUTED, font=font(15), command=eye)
            self.eye.grid(row=0, column=1, padx=(0, 6))

    def _focus(self, on: bool) -> None:
        self.focused = on
        self._paint()

    def set_error(self, error: bool) -> None:
        self.error = error
        self._paint()

    def _paint(self) -> None:
        color = ERROR if self.error else ACCENT_TEXT if self.focused else FIELD_LINE
        self.configure(border_color=color)

    # convenience pass-throughs
    def get(self) -> str:
        return self.entry.get()

    def clear(self) -> None:
        self.entry.delete(0, "end")

    def set_shown(self, shown: bool) -> None:
        self.entry.configure(show="" if shown else "•")

    def set_enabled(self, enabled: bool) -> None:
        self.entry.configure(state="normal" if enabled else "disabled")


# ----------------------------------------------------------------- the app

class App(*_BASE):
    def __init__(self) -> None:
        super().__init__()
        if HAS_DND:
            self.TkdndVersion = TkinterDnD._require(self)

        ctk.set_appearance_mode("system")
        self.title(f"{APP_TITLE} - An App By Fikri Mulyana Setiawan")
        self.geometry("900x640")
        self.minsize(840, 600)
        self.configure(fg_color=BG)

        self.file_path: Path | None = None
        self.last_output: Path | None = None
        self.mode = ctk.StringVar(value="Encrypt")
        self.pw_shown = False

        self._build()

    # ------------------------------------------------------------------ UI
    def _build(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        card = ctk.CTkFrame(self, fg_color=CARD, corner_radius=26, border_width=1,
                            border_color=CARD_BORDER)
        card.grid(row=0, column=0, sticky="nsew", padx=18, pady=18)
        card.grid_rowconfigure(0, weight=1)
        card.grid_columnconfigure(0, weight=0, minsize=330)
        card.grid_columnconfigure(1, weight=1)

        self._build_hero(card)

        body = ctk.CTkFrame(card, fg_color="transparent")
        body.grid(row=0, column=1, sticky="nsew", padx=(26, 30), pady=26)
        body.grid_columnconfigure(0, weight=1)

        # ---- mode tabs
        self.mode_btn = PillTabs(body, ["Encrypt", "Decrypt"], self.mode,
                                 command=lambda _v: self._refresh())
        self.mode_btn.grid(row=1, column=0, sticky="ew", pady=(0, 16))

        # ---- drop zone
        self.drop = ctk.CTkFrame(body, height=138, corner_radius=18, border_width=2,
                                 fg_color=FIELD, border_color=FIELD_LINE)
        self.drop.grid(row=2, column=0, sticky="ew")
        self.drop.grid_propagate(False)
        self.drop.grid_columnconfigure(0, weight=1)
        self.drop.grid_rowconfigure((0, 4), weight=1)
        self.drop_icon = ctk.CTkLabel(self.drop, text="", width=52, height=52,
                                      corner_radius=26, fg_color=ACCENT_SOFT,
                                      text_color=ACCENT_TEXT, font=font(22))
        self.drop_icon.grid(row=1, column=0, pady=(0, 8))
        self.drop_title = ctk.CTkLabel(self.drop, text="", text_color=TEXT,
                                       font=font(15, "bold"))
        self.drop_title.grid(row=2, column=0, padx=18)
        self.drop_sub = ctk.CTkLabel(self.drop, text="", text_color=MUTED, font=font(12))
        self.drop_sub.grid(row=3, column=0, padx=18)
        for w in (self.drop, self.drop_icon, self.drop_title, self.drop_sub):
            w.bind("<Button-1>", lambda _e: self._browse())
            w.bind("<Enter>", lambda _e: self._hover_drop(True))
            w.bind("<Leave>", lambda _e: self._hover_drop(False))
            w.configure(cursor="hand2")
        if HAS_DND:
            self.drop.drop_target_register(DND_FILES)
            self.drop.dnd_bind("<<Drop>>", self._on_drop)
            self.drop.dnd_bind("<<DropEnter>>", lambda e: (self._hover_drop(True), e.action)[1])
            self.drop.dnd_bind("<<DropLeave>>", lambda e: (self._hover_drop(False), e.action)[1])

        # ---- passwords
        self._label(body, "PASSWORD").grid(row=3, column=0, sticky="w", pady=(18, 6))
        self.pw = PasswordField(body, "Enter your password", self._refresh, self._run,
                                eye=self._toggle_pw)
        self.pw.grid(row=4, column=0, sticky="ew")

        self.pw2_label = self._label(body, "CONFIRM PASSWORD")
        self.pw2 = PasswordField(body, "Type it again", self._refresh, self._run)
        self.match = ctk.CTkLabel(body, text="", font=font(12), height=18, anchor="w")

        # ---- action
        self.action = ctk.CTkButton(body, height=52, corner_radius=14, font=font(16, "bold"),
                                    fg_color=ACCENT, hover_color=ACCENT_HOV,
                                    text_color=ON_ACCENT, text_color_disabled=MUTED,
                                    command=self._run)
        self.action.grid(row=8, column=0, sticky="ew", pady=(14, 0))
        self.progress = ctk.CTkProgressBar(body, mode="indeterminate", height=4,
                                           corner_radius=2, fg_color=ACCENT_SOFT,
                                           progress_color=ACCENT_TEXT)

        # ---- status banner
        self.banner = ctk.CTkFrame(body, corner_radius=14, fg_color=SUCCESS_BG)
        self.banner.grid_columnconfigure(0, weight=1)
        self.status = ctk.CTkLabel(self.banner, text="", font=font(13), justify="left",
                                   anchor="w", wraplength=300)
        self.status.grid(row=0, column=0, sticky="ew", padx=16, pady=10)
        self.open_btn = ctk.CTkButton(self.banner, text="Open folder", width=104, height=34,
                                      corner_radius=10, font=font(13, "bold"),
                                      fg_color="transparent", border_width=2,
                                      border_color=SUCCESS, text_color=SUCCESS,
                                      hover_color=CARD, command=self._open_output)

        self._paint_theme_btn()
        self._refresh()

    def _build_hero(self, card) -> None:
        """Left panel: solid accent colour, brand, what the app does."""
        hero = ctk.CTkFrame(card, fg_color=HERO_BG, corner_radius=20, width=330)
        hero.grid(row=0, column=0, sticky="nsew", padx=(10, 0), pady=10)
        hero.grid_propagate(False)
        hero.grid_columnconfigure(0, weight=1)
        hero.grid_rowconfigure(3, weight=1)
        pad = 26

        top = ctk.CTkFrame(hero, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=pad, pady=(pad, 0))
        top.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(top, text="🔐", width=52, height=52, corner_radius=16,
                     fg_color=HERO_CHIP, text_color=HERO_TEXT,
                     font=font(24)).grid(row=0, column=0, sticky="w")
        self.theme_btn = ctk.CTkButton(top, width=42, height=42, corner_radius=21,
                                       fg_color=HERO_CHIP, hover_color=HERO_CHIP_HOV,
                                       text_color=HERO_TEXT, font=font(18), text="",
                                       command=self._toggle_theme)
        self.theme_btn.grid(row=0, column=1, sticky="e")

        ctk.CTkLabel(hero, text=APP_TITLE, text_color=HERO_TEXT, font=font(32, "bold"),
                     anchor="w").grid(row=1, column=0, sticky="ew", padx=pad, pady=(22, 0))
        ctk.CTkLabel(hero, text="Scramble the words.\nKeep the look.", justify="left",
                     text_color=HERO_MUTED, font=font(16), anchor="w").grid(
            row=2, column=0, sticky="ew", padx=pad, pady=(2, 0))

        # Before -> after preview, the whole idea in one glance.
        demo = ctk.CTkFrame(hero, fg_color=HERO_CHIP, corner_radius=14)
        demo.grid(row=3, column=0, sticky="ew", padx=pad, pady=22)
        demo.grid_columnconfigure(0, weight=1)
        mono = ctk.CTkFont(family="Consolas", size=14)
        ctk.CTkLabel(demo, text="Rencana Proyek 2027", font=mono, text_color=HERO_MUTED,
                     anchor="w").grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 0))
        ctk.CTkLabel(demo, text="↓", font=font(14, "bold"), text_color=HERO_CHECK,
                     anchor="w").grid(row=1, column=0, sticky="ew", padx=16)
        ctk.CTkLabel(demo, text="Libsgju Wyjdvt 2027", font=ctk.CTkFont(
            family="Consolas", size=14, weight="bold"), text_color=HERO_TEXT,
            anchor="w").grid(row=2, column=0, sticky="ew", padx=16, pady=(0, 12))

        feats = ctk.CTkFrame(hero, fg_color="transparent")
        feats.grid(row=4, column=0, sticky="ew", padx=pad)
        for i, text in enumerate(("Word, PowerPoint, Excel & text keep their layout",
                                  "Decrypt anytime with the same password",
                                  "Everything stays on your computer")):
            ctk.CTkLabel(feats, text="✓", width=22, height=22, corner_radius=11,
                         fg_color=HERO_CHIP, text_color=HERO_CHECK,
                         font=font(12, "bold")).grid(row=i, column=0, pady=4, sticky="n")
            ctk.CTkLabel(feats, text=text, text_color=HERO_TEXT, font=font(13),
                         anchor="w", justify="left", wraplength=240).grid(
                row=i, column=1, sticky="w", padx=(10, 0), pady=4)

        ctk.CTkLabel(hero, text="Hill cipher  ·  K = [[5, 3], [3, 2]]", text_color=HERO_MUTED,
                     font=font(11), anchor="w").grid(row=5, column=0, sticky="ew",
                                                    padx=pad, pady=(16, pad - 6))

    @staticmethod
    def _label(master, text: str) -> ctk.CTkLabel:
        return ctk.CTkLabel(master, text=text, text_color=MUTED, font=font(11, "bold"),
                            height=16)

    # ------------------------------------------------------------- helpers
    def _toggle_theme(self) -> None:
        dark = ctk.get_appearance_mode() == "Dark"
        ctk.set_appearance_mode("light" if dark else "dark")
        self._paint_theme_btn()

    def _paint_theme_btn(self) -> None:
        self.theme_btn.configure(text="☀" if ctk.get_appearance_mode() == "Dark" else "☾")

    def _toggle_pw(self) -> None:
        self.pw_shown = not self.pw_shown
        self.pw.set_shown(self.pw_shown)
        self.pw2.set_shown(self.pw_shown)
        self.pw.eye.configure(text_color=ACCENT_TEXT if self.pw_shown else MUTED)

    def _hover_drop(self, on: bool) -> None:
        if on:
            self.drop.configure(border_color=ACCENT_TEXT, fg_color=ACCENT_SOFT)
            self.drop_icon.configure(fg_color=CARD)
        else:
            self.drop.configure(border_color=ACCENT_TEXT if self.file_path else FIELD_LINE,
                                fg_color=FIELD)
            self.drop_icon.configure(fg_color=ACCENT_SOFT)

    def _browse(self) -> None:
        types = [("All files", "*.*"),
                 ("Office documents", "*.docx *.pptx *.xlsx"),
                 ("Text files", "*.txt *.md *.csv")]
        path = filedialog.askopenfilename(title="Choose a file", filetypes=types)
        if path:
            self._set_file(path)

    def _on_drop(self, event):
        paths = self.tk.splitlist(event.data)
        if paths:
            self._set_file(paths[0])
        self._hover_drop(False)
        return event.action

    def _set_file(self, path: str) -> None:
        p = Path(path)
        if not p.is_file():
            self._set_status("Please choose a file, not a folder.", "error")
            return
        self.file_path = p
        # Pick the obvious mode for the user.
        self.mode.set("Decrypt" if hill_cipher.is_encrypted_file(p) else "Encrypt")
        self._set_status("")
        self._refresh()

    @staticmethod
    def _describe(path: Path, encrypting: bool) -> str:
        kind = hill_cipher.file_kind(path)
        if hill_cipher.is_encrypted_file(path) and kind == "binary":
            return "encrypted file"
        if not encrypting:
            return "text will be restored"
        if kind == "office":
            return "only the text is scrambled, layout is kept"
        if kind == "text":
            return "letters are scrambled, layout is kept"
        return "will be saved as an encrypted .txt file"

    def _set_status(self, text: str, kind: str = "info", output: Path | None = None) -> None:
        self.last_output = output
        if not text:
            self.banner.grid_remove()
            return
        bg, fg = {"success": (SUCCESS_BG, SUCCESS), "error": (ERROR_BG, ERROR)}.get(
            kind, (ACCENT_SOFT, ACCENT_TEXT))
        self.banner.configure(fg_color=bg)
        self.status.configure(text=text, text_color=fg)
        self.banner.grid(row=10, column=0, sticky="ew", pady=(16, 0))
        if output:
            self.open_btn.grid(row=0, column=1, padx=(0, 12))
        else:
            self.open_btn.grid_remove()

    def _refresh(self) -> None:
        encrypting = self.mode.get() == "Encrypt"

        if self.file_path:
            size = human_size(self.file_path.stat().st_size) if self.file_path.exists() else ""
            locked = hill_cipher.is_encrypted_file(self.file_path)
            self.drop_icon.configure(text="🔒" if locked else "📄")
            self.drop_title.configure(text=self.file_path.name)
            self.drop_sub.configure(text=f"{size}  ·  {self._describe(self.file_path, encrypting)}")
            self.drop.configure(border_color=ACCENT_TEXT)
        else:
            self.drop_icon.configure(text="⬆")
            self.drop_title.configure(
                text="Drop a file here or click to browse" if HAS_DND else "Click to choose a file")
            self.drop_sub.configure(
                text="Word · PowerPoint · Excel · Text  —  and any other file" if encrypting
                else "Choose a file whose name ends in “ - encrypted”")
            self.drop.configure(border_color=FIELD_LINE)

        pw, pw2 = self.pw.get(), self.pw2.get()
        if encrypting:
            self.pw2_label.grid(row=5, column=0, sticky="w", pady=(14, 6))
            self.pw2.grid(row=6, column=0, sticky="ew")
            self.match.grid(row=7, column=0, sticky="w", pady=(6, 0))
            self.action.configure(text="🔒   Encrypt file")
            if pw2 and pw2 != pw:
                self.match.configure(text="Passwords don't match", text_color=ERROR)
            elif pw2 and pw:
                self.match.configure(text="✓  Passwords match", text_color=SUCCESS)
            else:
                self.match.configure(text="")
            self.pw2.set_error(bool(pw2) and pw2 != pw)
        else:
            for w in (self.pw2_label, self.pw2, self.match):
                w.grid_remove()
            self.action.configure(text="🔓   Decrypt file")

        ready = bool(self.file_path and pw) and (not encrypting or pw == pw2)
        self.action.configure(state="normal" if ready else "disabled",
                              fg_color=ACCENT if ready else ACCENT_SOFT)

    # ----------------------------------------------------------- the work
    def _run(self) -> None:
        if str(self.action.cget("state")) == "disabled" or not self.file_path:
            return
        encrypting = self.mode.get() == "Encrypt"
        if not encrypting and not hill_cipher.is_encrypted_file(self.file_path):
            self._set_status("This file was not encrypted by this app.", "error")
            return

        self._busy(True)
        self._set_status("Encrypting…" if encrypting else "Decrypting…")
        src, password = self.file_path, self.pw.get()

        def work():
            try:
                fn = hill_cipher.encrypt_file if encrypting else hill_cipher.decrypt_file
                out = fn(src, password)
                self.after(0, self._done, out, encrypting, None)
            except Exception as exc:  # report every failure in the UI
                self.after(0, self._done, None, encrypting, exc)

        threading.Thread(target=work, daemon=True).start()

    def _busy(self, busy: bool) -> None:
        if busy:
            self.progress.grid(row=9, column=0, sticky="ew", pady=(14, 0))
            self.progress.start()
            self.action.configure(state="disabled")
        else:
            self.progress.stop()
            self.progress.grid_remove()
        self.mode_btn.configure(state="disabled" if busy else "normal")
        self.pw.set_enabled(not busy)
        self.pw2.set_enabled(not busy)
        if not busy:
            self._refresh()

    def _done(self, out: Path | None, encrypting: bool, exc: Exception | None) -> None:
        self._busy(False)
        if exc is not None:
            msg = str(exc) if isinstance(exc, hill_cipher.CipherError) else f"Error: {exc}"
            self._set_status("✕   " + msg, "error")
            return
        verb = "encrypted" if encrypting else "decrypted"
        self._set_status(f"✓  {verb.capitalize()}  →  {out.name}", "success", output=out)
        self.pw.clear()
        self.pw2.clear()
        self._refresh()

    def _open_output(self) -> None:
        if self.last_output and self.last_output.exists():
            open_in_explorer(self.last_output)


if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    App().mainloop()

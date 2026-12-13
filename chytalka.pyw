# -*- coding: utf-8 -*-
"""
GM Читалка — програма для Windows, яка зачитує текст і книги живими нейронними
голосами (Поліна, Остап, Ava, Andrew…). Українська + англійська. Потрібен інтернет.
GPTішка & Мішка.
"""
import asyncio
import concurrent.futures as cf
import ctypes
import hashlib
import json
import os
import posixpath
import re
import shutil
import sys
import tempfile
import threading
import time
import tkinter as tk
import urllib.parse
import webbrowser
import zipfile
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from tkinter import filedialog, messagebox

import customtkinter as ctk
import edge_tts
from PIL import Image

APP = "GM Читалка"
VERSION = "2.1"

BASE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(BASE, "assets")


def asset(name):
    return os.path.join(ASSETS, name)


def load_fonts():
    """Register the bundled GM fonts for this process only (Windows)."""
    if sys.platform != "win32":
        return
    for f in ("GMUnbounded.ttf", "GMRubik.ttf", "GMRubikBold.ttf"):
        p = asset(f)
        if os.path.exists(p):
            try:
                ctypes.windll.gdi32.AddFontResourceExW(p, 0x10, 0)  # FR_PRIVATE
            except Exception:
                pass


# ---------------------------------------------------------------- voices
VOICES_UK = [
    ("Поліна", "uk-UA-PolinaNeural"),
    ("Остап", "uk-UA-OstapNeural"),
]
VOICES_EN = [
    ("Ava — жіночий, дуже живий (US)", "en-US-AvaMultilingualNeural"),
    ("Andrew — чоловічий, дуже живий (US)", "en-US-AndrewMultilingualNeural"),
    ("Emma — жіночий, м'який (US)", "en-US-EmmaMultilingualNeural"),
    ("Brian — чоловічий, розмовний (US)", "en-US-BrianMultilingualNeural"),
    ("Sonia — жіночий (UK)", "en-GB-SoniaNeural"),
    ("Ryan — чоловічий (UK)", "en-GB-RyanNeural"),
    ("Jenny — жіночий, класичний (US)", "en-US-JennyNeural"),
    ("Guy — чоловічий, класичний (US)", "en-US-GuyNeural"),
]
DONATE = [
    ("Monobank", "https://send.monobank.ua/jar/jDG23JZcW"),
    ("Donatello", "https://donatello.to/gptishkalive"),
    ("Ko-fi", "https://ko-fi.com/gptishkamishki"),
    ("PayPal", "https://www.paypal.com/donate/?hosted_button_id=8HRW29FJEDVCY"),
]
REPO_URL = "https://github.com/Boy-Mike/GM-Chytalka"
SAMPLE_UK = "Привіт! Я читатиму вам книжки та будь-який текст. Сподіваюся, вам сподобається мій голос."
SAMPLE_EN = "Hello! I will read your books and any text aloud. I hope you enjoy my voice."
SPEEDS = [("0.75×", 0.75), ("1×", 1.0), ("1.25×", 1.25), ("1.5×", 1.5), ("2×", 2.0)]

SAMPLE_TEXT = """Розділ перший.

Вечір повільно опускався на місто. Ліхтарі загорялися один за одним, а в повітрі пахло дощем і свіжою кавою. Мишко відкрив стару книгу й почав читати вголос.

The old lighthouse stood at the edge of the world. Every night its light swept across the dark water, guiding ships safely home.

«Цікаво, — подумав він, — скільки історій ховається між цими сторінками?»"""

# ---------------------------------------------------------------- GM style
NIGHT = "#120d24"      # app chrome
NIGHT_2 = "#1c1538"    # panels
NIGHT_3 = "#2a2150"    # secondary buttons
NIGHT_4 = "#3a2e6e"    # hover
NEON = "#9b5cff"       # GM neon purple
NEON_2 = "#b386ff"
LIME = "#c6ff3d"       # GM acid lime
LIME_2 = "#d8ff7a"
MUTED = "#a79fca"

THEMES = {
    "Папір": {"bg": "#fbf8f1", "ink": "#231d33", "done": "#a39cb3", "hl": "#e2ff8f", "hl_ink": "#17112b", "sel": "#d9ccff"},
    "Сепія": {"bg": "#f1e4ca", "ink": "#3b2f22", "done": "#a7957b", "hl": "#d9f77a", "hl_ink": "#1f170c", "sel": "#e3c98f"},
    "Ніч":   {"bg": "#1b1633", "ink": "#ebe7f7", "done": "#7a7398", "hl": "#6d3cff", "hl_ink": "#ffffff", "sel": "#4a3aa8"},
}

# ---------------------------------------------------------------- storage
def app_dir():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    d = os.path.join(base, "Chytalka")
    os.makedirs(d, exist_ok=True)
    return d


SETTINGS_FILE = os.path.join(app_dir(), "settings.json")
TEXT_FILE = os.path.join(app_dir(), "last_text.txt")
TMP = os.path.join(tempfile.gettempdir(), "Chytalka_audio")


def load_settings():
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_settings(s):
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(s, f, ensure_ascii=False, indent=1)
    except Exception:
        pass


# ---------------------------------------------------------------- text → chunks
SENT_RE = re.compile(r'[^.!?…]+(?:[.!?…]+["»”’)\]]*)?\s*|[.!?…]+\s*')
WORD_RE = re.compile(r"\w")
MAX_CHUNK = 320


def split_long(s, start):
    """Split a too-long sentence at commas / dashes / spaces."""
    out = []
    while len(s) > MAX_CHUNK:
        cut = -1
        for ch in ("; ", ": ", ", ", " — ", " – ", " - ", " "):
            k = s.rfind(ch, 0, MAX_CHUNK)
            if k > 80:
                cut = k + len(ch)
                break
        if cut < 0:
            cut = MAX_CHUNK
        out.append((start, start + cut))
        s, start = s[cut:], start + cut
    out.append((start, start + len(s)))
    return out


def lang_of(t, prev="uk"):
    c = len(re.findall(r"[Ѐ-ӿ]", t))
    l = len(re.findall(r"[A-Za-z]", t))
    if not c and not l:
        return prev
    return "uk" if c >= l else "en"


def make_chunks(text):
    """Return list of dicts {s, e, t, l}: absolute offsets, text, language.
    Sentences are grouped up to ~MAX_CHUNK chars inside one paragraph so the voice
    keeps natural intonation, and language switches start a new chunk."""
    chunks = []
    prev = "uk"
    for pm in re.finditer(r"[^\n]+", text):
        para, p0 = pm.group(), pm.start()
        pieces = []
        for sm in SENT_RE.finditer(para):
            seg = sm.group()
            if not seg.strip():
                continue
            pieces.extend(split_long(seg, p0 + sm.start()))
        group = None
        for s, e in pieces:
            t = text[s:e]
            l = lang_of(t, prev)
            if group and (e - group["s"] <= MAX_CHUNK) and l == group["l"]:
                group["e"] = e
            else:
                if group:
                    chunks.append(group)
                group = {"s": s, "e": e, "l": l}
            prev = l
        if group:
            chunks.append(group)
    res = []
    for g in chunks:
        raw = text[g["s"]:g["e"]]
        lead = len(raw) - len(raw.lstrip())
        t = raw.strip()
        if not WORD_RE.search(t):
            continue  # nothing to pronounce (e.g. "***")
        res.append({"s": g["s"] + lead, "e": g["s"] + lead + len(t), "t": t, "l": g["l"]})
    return res


# ---------------------------------------------------------------- file readers
class _HTMLText(HTMLParser):
    BLOCK = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "section", "blockquote"}

    def __init__(self):
        super().__init__()
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, a):
        if tag in ("script", "style", "head"):
            self.skip += 1
        elif tag in self.BLOCK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "head"):
            self.skip = max(0, self.skip - 1)
        elif tag in self.BLOCK:
            self.out.append("\n")

    def handle_data(self, d):
        if not self.skip:
            self.out.append(d)


def html_to_text(s):
    p = _HTMLText()
    p.feed(s)
    t = "".join(p.out)
    t = re.sub(r"[ \t\r\f\v]+", " ", t)
    t = re.sub(r" *\n *", "\n", t)
    return re.sub(r"\n{2,}", "\n\n", t).strip()


def decode_bytes(b):
    for enc in ("utf-8-sig", "cp1251"):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            pass
    return b.decode("utf-8", "replace")


def read_fb2(path):
    root = ET.parse(path).getroot()
    out = []
    for body in root.iter():
        if body.tag.split("}")[-1] != "body":
            continue
        for el in body.iter():
            name = el.tag.split("}")[-1]
            if name in ("p", "v", "subtitle", "text-author"):
                t = "".join(el.itertext()).strip()
                if t:
                    out.append(t)
    return "\n\n".join(out)


def read_epub(path):
    z = zipfile.ZipFile(path)
    c = ET.fromstring(z.read("META-INF/container.xml"))
    opf = c.find(".//{*}rootfile").get("full-path")
    o = ET.fromstring(z.read(opf))
    base = posixpath.dirname(opf)
    man = {i.get("id"): i.get("href") for i in o.find("{*}manifest")}
    parts = []
    for it in o.find("{*}spine"):
        href = man.get(it.get("idref"))
        if not href:
            continue
        p = posixpath.normpath(posixpath.join(base, urllib.parse.unquote(href)))
        try:
            parts.append(html_to_text(decode_bytes(z.read(p))))
        except KeyError:
            pass
    return "\n\n".join(x for x in parts if x)


def read_docx(path):
    z = zipfile.ZipFile(path)
    root = ET.fromstring(z.read("word/document.xml"))
    W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    out = []
    for p in root.iter(W + "p"):
        t = "".join(x.text or "" for x in p.iter(W + "t"))
        if t.strip():
            out.append(t)
    return "\n\n".join(out)


def read_any(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".fb2":
        return read_fb2(path)
    if ext == ".epub":
        return read_epub(path)
    if ext == ".docx":
        return read_docx(path)
    with open(path, "rb") as f:
        t = decode_bytes(f.read())
    if ext in (".html", ".htm", ".xhtml"):
        return html_to_text(t)
    return t.replace("\r\n", "\n")


# ---------------------------------------------------------------- speech
def rate_str(r):
    return f"{int(round((r - 1) * 100)):+d}%"


def pitch_str(p):
    return f"{int(round(p)):+d}Hz"


async def _synth(text, voice, rate, pitch):
    com = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)
    data = bytearray()
    async for ch in com.stream():
        if ch["type"] == "audio":
            data += ch["data"]
    if not data:
        raise RuntimeError("Порожня відповідь від голосового сервісу")
    return bytes(data)


def synth(text, voice, rate, pitch, tries=3):
    last = None
    for k in range(tries):
        try:
            return asyncio.run(_synth(text, voice, rate, pitch))
        except Exception as e:  # network hiccups: retry
            last = e
            time.sleep(0.6 * (k + 1))
    raise last


def synth_to_file(text, voice, rate, pitch, path):
    data = synth(text, voice, rate, pitch)
    with open(path, "wb") as f:
        f.write(data)
    return path


# ---------------------------------------------------------------- audio player (Windows MCI, no extra deps)
class Player:
    def __init__(self):
        self.ok = sys.platform == "win32"
        self.alias = "chyt"
        self.opened = False
        self.volume = 1.0
        if self.ok:
            self.winmm = ctypes.windll.winmm

    def _cmd(self, c):
        if not self.ok:
            return ""
        buf = ctypes.create_unicode_buffer(256)
        self.winmm.mciSendStringW(c, buf, 255, 0)
        return buf.value

    def play(self, path):
        self.close()
        self._cmd(f'open "{path}" type mpegvideo alias {self.alias}')
        self.opened = True
        self.set_volume(self.volume)
        self._cmd(f"play {self.alias}")
        self._fake_until = time.time() + 1.0  # used only off Windows (tests)

    def mode(self):
        if not self.opened:
            return "stopped"
        if not self.ok:
            return "playing" if time.time() < self._fake_until else "stopped"
        return self._cmd(f"status {self.alias} mode") or "stopped"

    def is_playing(self):
        return self.mode() in ("playing", "seeking")

    def pause(self):
        if self.opened:
            self._cmd(f"pause {self.alias}")

    def resume(self):
        if self.opened:
            self._cmd(f"resume {self.alias}")

    def set_volume(self, v):
        self.volume = v
        if self.opened:
            self._cmd(f"setaudio {self.alias} volume to {int(v * 1000)}")

    def close(self):
        if self.opened:
            self._cmd(f"stop {self.alias}")
            self._cmd(f"close {self.alias}")
            self.opened = False


# ---------------------------------------------------------------- app
class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        self.st = load_settings()
        self.withdraw()
        self.title(APP)
        self.geometry(self.st.get("geometry", "1240x800"))
        self.minsize(1000, 640)
        self.configure(fg_color=NIGHT)
        try:
            self.iconbitmap(os.path.join(BASE, "chytalka.ico"))
        except Exception:
            pass
        self._pick_fonts()
        self._splash()

        shutil.rmtree(TMP, ignore_errors=True)
        os.makedirs(TMP, exist_ok=True)
        self.pool = cf.ThreadPoolExecutor(max_workers=4)
        self.player = Player()
        self.chunks, self.built = [], None
        self.cur = 0
        self.playing = self.paused = self.clip_on = False
        self.cache = {}
        self.preview_future = None
        self.export_busy = False
        self.rate_val = float(self.st.get("rate", 1.0))
        self.font_size = int(self.st.get("font_size", 19))
        self.drawer_open = False

        self._build_ui()
        self.apply_theme(self.st.get("theme", "Папір"))
        self._load_initial()
        self._bind_keys()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(60, self.tick)
        self.after(1500, self._end_splash)

    # ================================================================ look
    def _pick_fonts(self):
        import tkinter.font as tkfont
        fams = set(tkfont.families(self))
        self.H = "GM Unbounded" if "GM Unbounded" in fams else "Segoe UI Black"
        self.B = "GM Rubik" if "GM Rubik" in fams else "Segoe UI"
        self.BB = "GM Rubik Bold" if "GM Rubik Bold" in fams else "Segoe UI Semibold"
        self.READ = self.st.get("font_family") or ("Georgia" if "Georgia" in fams else "DejaVu Serif")
        self.SYM = "Segoe UI Symbol" if "Segoe UI Symbol" in fams else self.B
        F = ctk.CTkFont
        self.f_h1 = F(self.H, 22)
        self.f_h2 = F(self.H, 14)
        self.f_lbl = F(self.BB, 12)
        self.f_ui = F(self.B, 15)
        self.f_btn = F(self.BB, 16)
        self.f_btn_s = F(self.BB, 14)
        self.f_small = F(self.B, 13)
        self.f_play = F(self.H, 18)
        self.f_sym = F(self.SYM, 20)

    def _splash(self):
        s = tk.Toplevel(self)
        s.overrideredirect(True)
        s.configure(bg=NIGHT)
        W, Hh = 560, 340
        sw, sh = s.winfo_screenwidth(), s.winfo_screenheight()
        s.geometry(f"{W}x{Hh}+{(sw - W) // 2}+{(sh - Hh) // 2}")
        try:
            s.attributes("-topmost", True)
        except Exception:
            pass
        c = tk.Canvas(s, width=W, height=Hh, bg=NIGHT, highlightthickness=0)
        c.pack()
        c.create_rectangle(0, 0, W, 6, fill=NEON, width=0)
        try:
            self._splash_img = tk.PhotoImage(file=asset("icon_160.png"))
            c.create_image(W // 2, 118, image=self._splash_img)
        except Exception:
            pass
        c.create_text(W // 2, 226, text="Читалка", fill="white", font=(self.H, 30))
        c.create_text(W // 2, 262, text="GM  ·  живий голос для книг", fill=LIME, font=(self.BB, 13))
        c.create_rectangle(140, 296, W - 140, 302, fill=NIGHT_3, width=0)
        bar = c.create_rectangle(140, 296, 140, 302, fill=LIME, width=0)
        txt = c.create_text(W // 2, 322, text="Підключаю голоси…", fill=MUTED, font=(self.B, 11))
        self._splash_win = s
        steps = ["Підключаю голоси…", "Готую сторінки…", "Майже готово…"]

        def anim(k=0):
            if not self._splash_win:
                return
            x = 140 + (W - 280) * min(1, k / 22)
            c.coords(bar, 140, 296, x, 302)
            c.itemconfigure(txt, text=steps[min(2, k // 8)])
            if k < 22:
                s.after(60, anim, k + 1)
        anim()
        s.update()

    def _end_splash(self):
        if self._splash_win:
            self._splash_win.destroy()
            self._splash_win = None
        self.deiconify()
        self.lift()
        self.focus_force()

    def _btn(self, parent, text, cmd, kind="second", w=0, h=48, font=None):
        styles = {
            "primary": dict(fg_color=NEON, hover_color=NEON_2, text_color="white", border_width=0),
            "lime": dict(fg_color=LIME, hover_color=LIME_2, text_color=NIGHT, border_width=0),
            "second": dict(fg_color=NIGHT_3, hover_color=NIGHT_4, text_color="white", border_width=2, border_color="#4b3d8a"),
            "ghost": dict(fg_color="transparent", hover_color=NIGHT_3, text_color="white", border_width=2, border_color="#4b3d8a"),
        }
        return ctk.CTkButton(parent, text=text, command=cmd, width=w, height=h, corner_radius=14,
                             font=font or self.f_btn, **styles[kind])

    def _seg(self, parent, values, cmd, h=46, font=None):
        return ctk.CTkSegmentedButton(parent, values=values, command=cmd, height=h, corner_radius=14,
                                      font=font or self.f_btn_s, fg_color=NIGHT_3, unselected_color=NIGHT_3,
                                      unselected_hover_color=NIGHT_4, selected_color=NEON,
                                      selected_hover_color=NEON_2, text_color="white")

    # ================================================================ layout
    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # ---- header
        top = ctk.CTkFrame(self, fg_color=NIGHT, corner_radius=0)
        top.grid(row=0, column=0, sticky="ew", padx=20, pady=(14, 6))
        top.grid_columnconfigure(1, weight=1)
        try:
            img = Image.open(asset("logo_wordmark.png"))
            h = 64
            self._wm = ctk.CTkImage(img, size=(round(img.width * h / img.height), h))
            ctk.CTkLabel(top, image=self._wm, text="").grid(row=0, column=0, sticky="w")
        except Exception:
            ctk.CTkLabel(top, text="GM Читалка", font=self.f_h1, text_color="white").grid(row=0, column=0, sticky="w")
        acts = ctk.CTkFrame(top, fg_color="transparent")
        acts.grid(row=0, column=2, sticky="e")
        self._btn(acts, "Відкрити книгу", self.open_file, "primary", w=180).pack(side="left", padx=5)
        self._btn(acts, "Вставити текст", self.paste, "second", w=170).pack(side="left", padx=5)
        self.b_export = self._btn(acts, "Зберегти MP3", self.export_mp3, "second", w=160)
        self.b_export.pack(side="left", padx=5)
        self.b_set = self._btn(acts, "⚙", self.toggle_drawer, "second", w=52, font=self.f_sym)
        self.b_set.pack(side="left", padx=(5, 0))

        # ---- middle: page + drawer
        mid = ctk.CTkFrame(self, fg_color="transparent")
        mid.grid(row=1, column=0, sticky="nsew", padx=20, pady=(6, 14))
        mid.grid_columnconfigure(0, weight=1)
        mid.grid_rowconfigure(1, weight=1)

        pbar = ctk.CTkFrame(mid, fg_color="transparent")
        pbar.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        pbar.grid_columnconfigure(0, weight=1)
        self.title_lbl = ctk.CTkLabel(pbar, text="Ваш текст", font=self.f_h2, text_color="white", anchor="w")
        self.title_lbl.grid(row=0, column=0, sticky="ew")
        self.theme_seg = self._seg(pbar, list(THEMES), self.apply_theme, h=40)
        self.theme_seg.grid(row=0, column=1, padx=(10, 10))
        self._btn(pbar, "A−", lambda: self.zoom(-1), "second", w=52, h=40, font=self.f_btn_s).grid(row=0, column=2, padx=(0, 6))
        self._btn(pbar, "A+", lambda: self.zoom(1), "second", w=52, h=40, font=self.f_btn_s).grid(row=0, column=3)

        self.page = ctk.CTkFrame(mid, corner_radius=20, fg_color=THEMES["Папір"]["bg"])
        self.page.grid(row=1, column=0, sticky="nsew")
        self.page.grid_columnconfigure(0, weight=1)
        self.page.grid_rowconfigure(0, weight=1)
        self.f_text = ctk.CTkFont(self.READ, self.font_size)
        self.txt = ctk.CTkTextbox(self.page, font=self.f_text, wrap="word", corner_radius=0,
                                  border_width=0, border_spacing=10, undo=True,
                                  scrollbar_button_color="#c9bfe6", scrollbar_button_hover_color=NEON)
        self.txt.grid(row=0, column=0, sticky="nsew", padx=26, pady=20)
        tb = self.txt._textbox
        tb.configure(spacing1=3, spacing2=4, spacing3=12, insertbackground=NEON, insertwidth=3)
        tb.bind("<<Modified>>", self.on_modified)
        tb.bind("<Double-Button-1>", self.on_dbl)
        tb.bind("<Button-3>", self.on_right_click)
        self.info = ctk.CTkLabel(mid, text="", font=self.f_small, text_color=MUTED, anchor="w")
        self.info.grid(row=2, column=0, sticky="ew", pady=(8, 0))

        self.drawer = ctk.CTkScrollableFrame(mid, width=300, fg_color=NIGHT_2, corner_radius=20,
                                             scrollbar_button_color=NIGHT_3)
        self._build_drawer(self.drawer)

        # ---- player
        pl = ctk.CTkFrame(self, fg_color=NIGHT_2, corner_radius=0)
        pl.grid(row=2, column=0, sticky="ew")
        pl.grid_columnconfigure(1, weight=1)
        self.prog = ctk.CTkProgressBar(pl, height=14, corner_radius=7, progress_color=LIME, fg_color=NIGHT_3)
        self.prog.grid(row=0, column=0, columnspan=3, sticky="ew", padx=24, pady=(16, 4))
        self.prog.set(0)
        self.prog.bind("<Button-1>", self.on_prog_click)
        meta = ctk.CTkFrame(pl, fg_color="transparent")
        meta.grid(row=1, column=0, columnspan=3, sticky="ew", padx=24)
        meta.grid_columnconfigure(0, weight=1)
        self.status = ctk.CTkLabel(meta, text="Готово до читання", font=self.f_ui, text_color="white", anchor="w")
        self.status.grid(row=0, column=0, sticky="w")
        self.left_lbl = ctk.CTkLabel(meta, text="", font=self.f_ui, text_color=MUTED, anchor="e")
        self.left_lbl.grid(row=0, column=1, sticky="e")

        # voice
        vb = ctk.CTkFrame(pl, fg_color="transparent")
        vb.grid(row=2, column=0, sticky="w", padx=24, pady=(6, 20))
        ctk.CTkLabel(vb, text="ГОЛОС", font=self.f_lbl, text_color=LIME, anchor="w").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 4))
        names_uk = [n for n, _ in VOICES_UK]
        self.v_uk = self._seg(vb, names_uk, self.on_settings, h=52, font=self.f_btn)
        self.v_uk.grid(row=1, column=0)
        self.v_uk.set(self.st.get("voice_uk") if self.st.get("voice_uk") in names_uk else names_uk[0])
        self._btn(vb, "Прослухати", lambda: self.preview("uk"), "ghost", w=120, h=52, font=self.f_btn_s).grid(row=1, column=1, padx=(8, 0))

        # transport
        tr = ctk.CTkFrame(pl, fg_color="transparent")
        tr.grid(row=2, column=1, pady=(6, 20))
        ctk.CTkLabel(tr, text=" ", font=self.f_lbl).grid(row=0, column=0)
        self._btn(tr, "⏮", self.prev, "second", w=64, h=60, font=self.f_sym).grid(row=1, column=0, padx=5)
        self.b_play = ctk.CTkButton(tr, text="▶  ЧИТАТИ", command=self.toggle, width=210, height=68, corner_radius=34,
                                    font=self.f_play, fg_color=LIME, hover_color=LIME_2, text_color=NIGHT)
        self.b_play.grid(row=1, column=1, padx=6)
        self._btn(tr, "⏭", self.next, "second", w=64, h=60, font=self.f_sym).grid(row=1, column=2, padx=5)
        self._btn(tr, "■", self.stop, "second", w=64, h=60, font=self.f_sym).grid(row=1, column=3, padx=5)

        # speed
        sb = ctk.CTkFrame(pl, fg_color="transparent")
        sb.grid(row=2, column=2, sticky="e", padx=24, pady=(6, 20))
        ctk.CTkLabel(sb, text="ШВИДКІСТЬ", font=self.f_lbl, text_color=LIME, anchor="w").grid(row=0, column=0, sticky="w", pady=(0, 4))
        self.speed = self._seg(sb, [n for n, _ in SPEEDS], self.on_speed, h=52)
        self.speed.grid(row=1, column=0)
        best = min(SPEEDS, key=lambda s: abs(s[1] - self.rate_val))
        self.speed.set(best[0])
        self.rate_val = best[1]

    def _build_drawer(self, d):
        def h(text, top=18):
            ctk.CTkLabel(d, text=text, font=self.f_lbl, text_color=LIME, anchor="w").pack(fill="x", padx=16, pady=(top, 6))

        ctk.CTkLabel(d, text="Налаштування", font=self.f_h2, text_color="white", anchor="w").pack(fill="x", padx=16, pady=(16, 0))
        h("МОВА ЧИТАННЯ")
        self.mode = self._seg(d, ["Авто", "Українська", "English"], self.on_settings, h=42, font=self.f_small)
        self.mode.pack(fill="x", padx=16)
        self.mode.set(self.st.get("mode", "Авто"))
        ctk.CTkLabel(d, text="«Авто» сам визначає мову кожного речення.", font=self.f_small, text_color=MUTED,
                     wraplength=260, justify="left", anchor="w").pack(fill="x", padx=16, pady=(6, 0))

        h("АНГЛІЙСЬКИЙ ГОЛОС")
        names_en = [n for n, _ in VOICES_EN]
        self.v_en = ctk.CTkOptionMenu(d, values=names_en, command=self.on_settings, font=self.f_small, height=42,
                                      corner_radius=12, fg_color=NIGHT_3, button_color=NEON, button_hover_color=NEON_2,
                                      dropdown_font=self.f_small)
        self.v_en.pack(fill="x", padx=16)
        self.v_en.set(self.st.get("voice_en") if self.st.get("voice_en") in names_en else names_en[0])
        self._btn(d, "Прослухати", lambda: self.preview("en"), "ghost", h=42, font=self.f_btn_s).pack(fill="x", padx=16, pady=(8, 0))

        h("ТОН ГОЛОСУ")
        self.pitch = self._slider(d, -20, 20, self.st.get("pitch", 0), lambda v: f"{int(round(v)):+d}", self.on_settings_slider)
        h("ГУЧНІСТЬ")
        self.vol = self._slider(d, 0, 1, self.st.get("volume", 1.0), lambda v: f"{int(v * 100)}%", self.on_volume)
        self.player.volume = self.vol.get()

        h("ЧИТАННЯ")
        self.follow = ctk.CTkSwitch(d, text="Прокручувати за голосом", font=self.f_small, progress_color=NEON,
                                    button_color="white", button_hover_color=LIME)
        self.follow.pack(fill="x", padx=16, pady=(0, 6))
        if self.st.get("follow", True):
            self.follow.select()
        self.follow.configure(command=self.persist)
        self._btn(d, "Очистити текст", self.clear, "ghost", h=42, font=self.f_btn_s).pack(fill="x", padx=16, pady=(10, 0))

        h("КЛАВІШІ")
        ctk.CTkLabel(d, text="Ctrl+Пробіл або F5 — читати / пауза\nEsc — стоп\nAlt+→ / Alt+← — далі / назад\nПодвійний клік — читати звідси",
                     font=self.f_small, text_color=MUTED, justify="left", anchor="w").pack(fill="x", padx=16)
        h("ПІДТРИМАТИ АВТОРА")
        ctk.CTkLabel(d, text="Програма безкоштовна. Якщо вона вам подобається, можна підтримати автора будь-якою сумою.",
                     font=self.f_small, text_color=MUTED, wraplength=260, justify="left", anchor="w").pack(fill="x", padx=16, pady=(0, 8))
        grid = ctk.CTkFrame(d, fg_color="transparent")
        grid.pack(fill="x", padx=16)
        grid.grid_columnconfigure((0, 1), weight=1)
        for k, (name, url) in enumerate(DONATE):
            self._btn(grid, name, lambda u=url: webbrowser.open(u), "lime" if k == 0 else "ghost", h=40,
                      font=self.f_btn_s).grid(row=k // 2, column=k % 2, sticky="ew", padx=(0 if k % 2 == 0 else 4, 4 if k % 2 == 0 else 0), pady=4)
        ctk.CTkLabel(d, text=f"GM Читалка {VERSION} · GPTішка & Мішка", font=self.f_small, text_color="#6f6894",
                     anchor="w").pack(fill="x", padx=16, pady=(18, 2))
        link = ctk.CTkLabel(d, text="github.com/Boy-Mike/GM-Chytalka", font=self.f_small, text_color=NEON_2,
                            anchor="w", cursor="hand2")
        link.pack(fill="x", padx=16, pady=(0, 16))
        link.bind("<Button-1>", lambda e: webbrowser.open(REPO_URL))

    def _slider(self, parent, lo, hi, val, fmt, cmd):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=16)
        row.grid_columnconfigure(0, weight=1)
        s = ctk.CTkSlider(row, from_=lo, to=hi, height=20, button_length=0, button_color=LIME,
                          button_hover_color=LIME_2, progress_color=NEON, fg_color=NIGHT_3)
        s.set(val)
        s.grid(row=0, column=0, sticky="ew")
        vl = ctk.CTkLabel(row, text=fmt(val), width=48, font=self.f_btn_s, text_color="white", anchor="e")
        vl.grid(row=0, column=1, padx=(8, 0))

        def on(v):
            vl.configure(text=fmt(v))
            cmd(v)
        s.configure(command=on)
        return s

    def toggle_drawer(self):
        self.drawer_open = not self.drawer_open
        if self.drawer_open:
            self.drawer.grid(row=0, column=1, rowspan=3, sticky="ns", padx=(16, 0))
            self.b_set.configure(fg_color=NEON, hover_color=NEON_2, border_width=0)
        else:
            self.drawer.grid_remove()
            self.b_set.configure(fg_color=NIGHT_3, hover_color=NIGHT_4, border_width=2)

    def apply_theme(self, name):
        if name not in THEMES:
            name = "Папір"
        t = THEMES[name]
        self.theme_seg.set(name)
        self.page.configure(fg_color=t["bg"])
        self.txt.configure(fg_color=t["bg"], text_color=t["ink"])
        self.txt._textbox.configure(selectbackground=t["sel"], selectforeground=t["ink"])
        self.txt.tag_config("cur", background=t["hl"], foreground=t["hl_ink"])
        self.txt.tag_config("done", foreground=t["done"])
        self.st["theme"] = name
        save_settings(self.st)

    def zoom(self, d):
        self.font_size = max(12, min(34, self.font_size + d * 2))
        self.f_text.configure(size=self.font_size)
        self.persist()

    def _bind_keys(self):
        self.bind_all("<Control-space>", lambda e: (self.toggle(), "break")[1])
        self.bind_all("<F5>", lambda e: self.toggle())
        self.bind_all("<Escape>", lambda e: self.stop())
        self.bind_all("<Alt-Right>", lambda e: (self.next(), "break")[1])
        self.bind_all("<Alt-Left>", lambda e: (self.prev(), "break")[1])
        self.bind_all("<Control-plus>", lambda e: self.zoom(1))
        self.bind_all("<Control-equal>", lambda e: self.zoom(1))
        self.bind_all("<Control-minus>", lambda e: self.zoom(-1))

    # ================================================================ settings
    def lang_for(self, c):
        m = self.mode.get()
        return c["l"] if m == "Авто" else ("uk" if m == "Українська" else "en")

    def voice_for(self, lang):
        return dict(VOICES_UK)[self.v_uk.get()] if lang == "uk" else dict(VOICES_EN)[self.v_en.get()]

    def sig(self):
        return (self.v_uk.get(), self.v_en.get(), self.mode.get(), rate_str(self.rate_val), pitch_str(self.pitch.get()))

    def on_settings(self, *_):
        self.persist()
        if self.playing:
            self.restart_current()

    def on_speed(self, label):
        self.rate_val = dict(SPEEDS)[label]
        self.update_progress()
        self.on_settings()

    def on_settings_slider(self, *_):
        if hasattr(self, "_sl_job"):
            self.after_cancel(self._sl_job)
        self._sl_job = self.after(450, self.on_settings)

    def on_volume(self, v):
        self.player.set_volume(v)
        self.persist()

    def persist(self, *_):
        self.st.update({
            "mode": self.mode.get(), "voice_uk": self.v_uk.get(), "voice_en": self.v_en.get(),
            "rate": self.rate_val, "pitch": round(self.pitch.get()), "volume": round(self.vol.get(), 2),
            "font_size": self.font_size, "follow": bool(self.follow.get()),
        })
        save_settings(self.st)

    # ================================================================ text
    def get_text(self):
        return self.txt.get("1.0", "end-1c")

    def set_text(self, t, pos=0, title="Ваш текст"):
        self.stop(silent=True)
        self.txt.configure(state="normal")
        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", t)
        self.txt._textbox.edit_modified(False)
        self.txt._textbox.edit_reset()
        self.built = None
        self.build()
        self.cur = pos if pos < len(self.chunks) else 0
        self.title_lbl.configure(text=title)
        self.st["title"] = title
        self.mark(scroll=True)
        self.save_text()

    def _load_initial(self):
        t = None
        try:
            with open(TEXT_FILE, encoding="utf-8") as f:
                t = f.read()
        except Exception:
            pass
        first = t is None or not t.strip()
        if first:
            t = SAMPLE_TEXT
        pos = self.st.get("pos", 0) if self.st.get("hash") == self.thash(t) else 0
        self.set_text(t, pos, "Приклад тексту — замініть своїм" if first else self.st.get("title", "Ваш текст"))
        if pos:
            self.set_status("Продовжуйте з місця, де зупинились — натисніть «Читати»")

    def save_text(self):
        try:
            with open(TEXT_FILE, "w", encoding="utf-8") as f:
                f.write(self.get_text())
        except Exception:
            pass

    @staticmethod
    def thash(t):
        return hashlib.md5(t.encode("utf-8")).hexdigest()

    def build(self):
        t = self.get_text()
        h = self.thash(t)
        if h == self.built:
            return
        self.built = h
        self.chunks = make_chunks(t)
        self.cache.clear()
        self.cur = 0
        words = len(t.split())
        self.info.configure(text=(f"{words:,} слів  ·  {len(t):,} знаків".replace(",", " ")) if words else
                            "Вставте текст або відкрийте книгу: .txt, .fb2, .epub, .docx")

    def on_modified(self, _=None):
        tb = self.txt._textbox
        if not tb.edit_modified():
            return
        tb.edit_modified(False)
        if hasattr(self, "_mod_job"):
            self.after_cancel(self._mod_job)
        self._mod_job = self.after(500, self._after_edit)

    def _after_edit(self):
        self.built = None
        self.txt.tag_remove("cur", "1.0", "end")
        self.txt.tag_remove("done", "1.0", "end")
        self.build()
        self.update_progress()
        self.save_text()

    @staticmethod
    def idx(n):
        return f"1.0+{n}c"

    def chunk_at_click(self, event):
        tb = self.txt._textbox
        i = tb.index(f"@{event.x},{event.y}")
        n = tb.count("1.0", i, "chars")
        n = n[0] if n else 0
        self.build()
        for k, c in enumerate(self.chunks):
            if n < c["e"] or k == len(self.chunks) - 1:
                return k
        return 0

    def on_dbl(self, event):
        if self.get_text().strip():
            self.jump(self.chunk_at_click(event), start=True)
        return "break"

    def on_right_click(self, event):
        m = tk.Menu(self, tearoff=0, bg=NIGHT_2, fg="white", activebackground=NEON, activeforeground="white",
                    font=(self.B, 11), bd=0)
        m.add_command(label="▶  Читати з цього місця", command=lambda: self.jump(self.chunk_at_click(event), start=True))
        m.add_separator()
        m.add_command(label="Копіювати", command=lambda: self.txt._textbox.event_generate("<<Copy>>"))
        m.add_command(label="Вставити", command=lambda: self.txt._textbox.event_generate("<<Paste>>"))
        m.tk_popup(event.x_root, event.y_root)

    def mark(self, scroll=False):
        self.txt.tag_remove("cur", "1.0", "end")
        self.txt.tag_remove("done", "1.0", "end")
        if self.chunks and self.cur < len(self.chunks):
            c = self.chunks[self.cur]
            if c["s"] > 0:
                self.txt.tag_add("done", "1.0", self.idx(c["s"]))
            self.txt.tag_add("cur", self.idx(c["s"]), self.idx(c["e"]))
            if scroll and self.follow.get():
                self.txt.see(self.idx(c["e"]))
                self.txt.see(self.idx(c["s"]))
        self.update_progress()
        if self.chunks:
            self.st["pos"] = min(self.cur, len(self.chunks) - 1)
            self.st["hash"] = self.built
            if not hasattr(self, "_save_job"):
                self._save_job = self.after(1500, self._flush)

    def _flush(self):
        del self._save_job
        save_settings(self.st)

    def update_progress(self):
        n = len(self.chunks)
        if not n:
            self.prog.set(0)
            self.left_lbl.configure(text="")
            return
        cur = min(self.cur, n)
        self.prog.set(cur / n)
        rest = sum(len(c["t"]) for c in self.chunks[cur:])
        sec = int(rest / (14.5 * max(0.3, self.rate_val)))
        hh, mm, ss = sec // 3600, sec % 3600 // 60, sec % 60
        t = f"{hh} год {mm} хв" if hh else f"{mm} хв {ss} с"
        self.left_lbl.configure(text=f"{int(cur / n * 100)}%  ·  залишилось ≈ {t}")

    def set_status(self, t):
        self.status.configure(text=t)

    # ================================================================ synthesis cache
    def future_for(self, i):
        key = (i, self.sig())
        f = self.cache.get(key)
        if f is None:
            c = self.chunks[i]
            voice = self.voice_for(self.lang_for(c))
            name = hashlib.md5(repr((c["t"], voice, key[1])).encode()).hexdigest()
            path = os.path.join(TMP, name + ".mp3")
            if os.path.exists(path):
                f = cf.Future()
                f.set_result(path)
            else:
                f = self.pool.submit(synth_to_file, c["t"], voice, rate_str(self.rate_val), pitch_str(self.pitch.get()), path)
            self.cache[key] = f
        return f

    def prefetch(self, i, n=3):
        for k in range(i, min(i + n, len(self.chunks))):
            self.future_for(k)
        if len(self.cache) > 60:
            s = self.sig()
            for key in [k for k in self.cache if k[0] < i - 2 or k[1] != s]:
                self.cache.pop(key, None)

    # ================================================================ playback
    def _play_look(self, state):
        if state == "play":
            self.b_play.configure(text="❚❚  ПАУЗА", fg_color=NEON, hover_color=NEON_2, text_color="white")
        elif state == "paused":
            self.b_play.configure(text="▶  ДАЛІ", fg_color=LIME, hover_color=LIME_2, text_color=NIGHT)
        elif state == "retry":
            self.b_play.configure(text="↻  ПОВТОРИТИ", fg_color=LIME, hover_color=LIME_2, text_color=NIGHT)
        else:
            self.b_play.configure(text="▶  ЧИТАТИ", fg_color=LIME, hover_color=LIME_2, text_color=NIGHT)

    def toggle(self):
        if self.playing and not self.paused:
            self.pause()
        elif self.playing and self.paused:
            self.resume()
        else:
            self.play()

    def play(self):
        self.build()
        if not self.chunks:
            self.set_status("Спочатку додайте текст")
            return
        if self.cur >= len(self.chunks):
            self.cur = 0
        self.playing, self.paused, self.clip_on = True, False, False
        self.txt.configure(state="disabled")
        self._play_look("play")
        self.mark(scroll=True)

    def pause(self, look="paused"):
        self.paused = True
        self.player.pause()
        self._play_look(look)
        self.set_status("Пауза")

    def resume(self):
        self.paused = False
        self._play_look("play")
        if self.clip_on:
            self.player.resume()
            self.set_status(self._reading_text())

    def stop(self, silent=False):
        self.playing = self.paused = self.clip_on = False
        self.player.close()
        self.txt.configure(state="normal")
        self._play_look("stop")
        if not silent:
            self.set_status("Зупинено")

    def restart_current(self):
        self.player.close()
        self.clip_on = False

    def jump(self, k, start=False):
        self.build()
        if not self.chunks:
            return
        self.cur = max(0, min(len(self.chunks) - 1, k))
        if self.playing:
            self.restart_current()
            if self.paused:
                self.resume()
        self.mark(scroll=True)
        if start and not self.playing:
            self.play()

    def next(self):
        self.jump(self.cur + 1)

    def prev(self):
        self.jump(self.cur - 1)

    def on_prog_click(self, e):
        self.build()
        if self.chunks:
            w = max(1, self.prog.winfo_width())
            self.jump(int(e.x / w * len(self.chunks)))

    def _reading_text(self):
        lang = self.lang_for(self.chunks[self.cur])
        name = (self.v_uk.get() if lang == "uk" else self.v_en.get()).split(" — ")[0]
        return f"Читає {name}" + (" · українською" if lang == "uk" else " · in English")

    def finish(self):
        self.stop(silent=True)
        self.cur = 0
        self.txt.tag_remove("cur", "1.0", "end")
        self.txt.tag_remove("done", "1.0", "end")
        self.prog.set(1)
        self.left_lbl.configure(text="100%  ·  прочитано все")
        self.set_status("Кінець тексту. Натисніть «Читати», щоб почати знову")
        self.st["pos"] = 0
        save_settings(self.st)

    def tick(self):
        try:
            self._tick()
        except Exception as e:
            self.stop(silent=True)
            self.set_status(f"Помилка: {e}")
        self.after(60, self.tick)

    def _tick(self):
        if self.preview_future and self.preview_future.done():
            f, self.preview_future = self.preview_future, None
            try:
                path = f.result()
                if not self.playing or self.paused:
                    self.player.play(path)
                    self.set_status("Звучить зразок голосу")
            except Exception as e:
                self.set_status(self.net_error(e))
        if not self.playing or self.paused:
            return
        if self.clip_on:
            if self.player.is_playing() or self.player.mode() == "paused":
                return
            self.clip_on = False
            self.cur += 1
            if self.cur >= len(self.chunks):
                self.finish()
                return
            self.mark(scroll=True)
        f = self.future_for(self.cur)
        self.prefetch(self.cur + 1)
        if not f.done():
            self.set_status("Готую голос…")
            return
        try:
            path = f.result()
        except Exception as e:
            self.cache.pop((self.cur, self.sig()), None)
            self.pause(look="retry")
            self.set_status(self.net_error(e))
            return
        self.player.play(path)
        self.clip_on = True
        self.mark(scroll=True)
        self.set_status(self._reading_text())

    @staticmethod
    def net_error(e):
        s = str(e)
        if any(k in s.lower() for k in ("connect", "dns", "timeout", "network", "ssl", "host")):
            return "Немає зв'язку з голосами — перевірте інтернет і натисніть «Повторити»"
        return f"Не вдалося озвучити: {s[:120]}"

    def preview(self, lang):
        voice = self.voice_for(lang)
        text = SAMPLE_UK if lang == "uk" else SAMPLE_EN
        path = os.path.join(TMP, f"preview_{voice}_{rate_str(self.rate_val)}_{pitch_str(self.pitch.get())}.mp3")
        if self.playing and not self.paused:
            self.pause()
        self.set_status("Готую зразок голосу…")
        if os.path.exists(path):
            self.preview_future = cf.Future()
            self.preview_future.set_result(path)
        else:
            self.preview_future = self.pool.submit(synth_to_file, text, voice, rate_str(self.rate_val),
                                                   pitch_str(self.pitch.get()), path)

    # ================================================================ files
    def open_file(self):
        p = filedialog.askopenfilename(
            title="Відкрити книгу або текст",
            filetypes=[("Книги і тексти", "*.txt *.fb2 *.epub *.docx *.html *.htm *.md"), ("Усі файли", "*.*")])
        if not p:
            return
        try:
            t = read_any(p)
        except Exception as e:
            messagebox.showerror(APP, f"Не вдалося відкрити файл:\n{e}")
            return
        if not t.strip():
            messagebox.showwarning(APP, "У файлі не знайдено тексту.")
            return
        name = os.path.splitext(os.path.basename(p))[0]
        self.set_text(t.strip(), title=name)
        self.set_status("Книгу відкрито — натисніть «Читати»")

    def paste(self):
        try:
            t = self.clipboard_get()
        except Exception:
            t = ""
        if t.strip():
            self.set_text(t)
            self.set_status("Текст вставлено — натисніть «Читати»")
        else:
            self.set_status("Буфер обміну порожній — спершу скопіюйте текст")

    def clear(self):
        self.set_text("")
        self.txt.focus_set()
        self.set_status("Введіть або вставте текст")

    def export_mp3(self):
        if self.export_busy:
            return
        self.build()
        if not self.chunks:
            self.set_status("Немає тексту для збереження")
            return
        base = re.sub(r'[\\/:*?"<>|]', "", self.title_lbl.cget("text"))[:60] or "Читалка"
        p = filedialog.asksaveasfilename(title="Зберегти аудіокнигу", defaultextension=".mp3",
                                         initialfile=base + ".mp3", filetypes=[("MP3", "*.mp3")])
        if not p:
            return
        self.export_busy = True
        self.b_export.configure(text="Зберігаю…", state="disabled")
        chunks = list(self.chunks)
        mode = self.mode.get()
        voices = {"uk": self.voice_for("uk"), "en": self.voice_for("en")}
        rate, pitch = rate_str(self.rate_val), pitch_str(self.pitch.get())
        progress = {"done": 0, "n": len(chunks), "err": None, "end": False}

        def work():
            try:
                with cf.ThreadPoolExecutor(max_workers=4) as ex, open(p, "wb") as out:
                    def one(c):
                        lang = c["l"] if mode == "Авто" else ("uk" if mode == "Українська" else "en")
                        return synth(c["t"], voices[lang], rate, pitch)
                    for data in ex.map(one, chunks):
                        out.write(data)
                        progress["done"] += 1
            except Exception as e:
                progress["err"] = e
            progress["end"] = True

        threading.Thread(target=work, daemon=True).start()

        def watch():
            if not progress["end"]:
                self.b_export.configure(text=f"MP3 {int(progress['done'] / progress['n'] * 100)}%")
                self.after(300, watch)
                return
            self.export_busy = False
            self.b_export.configure(text="Зберегти MP3", state="normal")
            if progress["err"]:
                messagebox.showerror(APP, self.net_error(progress["err"]))
            else:
                self.set_status(f"Аудіокнигу збережено: {os.path.basename(p)}")
                if messagebox.askyesno(APP, f"Аудіокнигу збережено:\n{p}\n\nВідкрити папку?"):
                    try:
                        os.startfile(os.path.dirname(p))
                    except Exception:
                        pass
        watch()

    # ================================================================ exit
    def on_close(self):
        try:
            self.st["geometry"] = self.geometry()
            self.persist()
            self.save_text()
            self.player.close()
            self.pool.shutdown(wait=False, cancel_futures=True)
            shutil.rmtree(TMP, ignore_errors=True)
        finally:
            self.destroy()


if __name__ == "__main__":
    if sys.platform == "win32":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("GPTishka.GMChytalka")
        except Exception:
            pass
    load_fonts()
    App().mainloop()

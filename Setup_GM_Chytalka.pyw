# -*- coding: utf-8 -*-
"""Встановлювач GM Читалки: готує компоненти, створює ярлики і запускає програму.
Працює на чистому Python (без додаткових бібліотек)."""
import os
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import ttk
import ctypes

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets")
VENV = os.path.join(HERE, ".venv")
VPY = os.path.join(VENV, "Scripts", "python.exe")
VPYW = os.path.join(VENV, "Scripts", "pythonw.exe")
APP = os.path.join(HERE, "chytalka.pyw")
ICO = os.path.join(HERE, "chytalka.ico")
NOWIN = 0x08000000 if sys.platform == "win32" else 0

NIGHT, NIGHT_2, NIGHT_3, NIGHT_4 = "#120d24", "#1c1538", "#2a2150", "#3a2e6e"
NEON, NEON_2, LIME, LIME_2, MUTED = "#9b5cff", "#b386ff", "#c6ff3d", "#d8ff7a", "#a79fca"

if sys.platform == "win32":
    for f in ("GMUnbounded.ttf", "GMRubik.ttf", "GMRubikBold.ttf"):
        try:
            ctypes.windll.gdi32.AddFontResourceExW(os.path.join(ASSETS, f), 0x10, 0)
        except Exception:
            pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


def base_python():
    """python.exe that runs this installer (not pythonw, so pip output is readable)."""
    exe = sys.executable
    cand = os.path.join(os.path.dirname(exe), "python.exe")
    return cand if os.path.exists(cand) else exe


def run(cmd, on_line=None):
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         encoding="utf-8", errors="replace", creationflags=NOWIN, cwd=HERE)
    tail = []
    for line in p.stdout:
        line = line.strip()
        if line:
            tail = (tail + [line])[-8:]
            if on_line:
                on_line(line)
    if p.wait() != 0:
        raise RuntimeError("\n".join(tail[-4:]) or "невідома помилка")


def make_shortcut(folder, name):
    ps = (
        "$w=New-Object -ComObject WScript.Shell;"
        f"$s=$w.CreateShortcut([IO.Path]::Combine({folder},'{name}.lnk'));"
        f"$s.TargetPath='{VPYW}';"
        f"$s.Arguments='\"{APP}\"';"
        f"$s.WorkingDirectory='{HERE}';"
        f"$s.IconLocation='{ICO}';"
        "$s.Description='GM Читалка — живий голос для книг';"
        "$s.Save()"
    )
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                   creationflags=NOWIN, capture_output=True)


class Setup(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("GM Читалка — встановлення")
        self.configure(bg=NIGHT)
        W, H = 620, 470
        self.geometry(f"{W}x{H}+{(self.winfo_screenwidth() - W) // 2}+{(self.winfo_screenheight() - H) // 2}")
        self.resizable(False, False)
        try:
            self.iconbitmap(ICO)
        except Exception:
            pass
        fams = set(__import__("tkinter.font").font.families(self))
        self.H = "GM Unbounded" if "GM Unbounded" in fams else "Segoe UI Black"
        self.B = "GM Rubik" if "GM Rubik" in fams else "Segoe UI"
        self.BB = "GM Rubik Bold" if "GM Rubik Bold" in fams else "Segoe UI Semibold"

        tk.Frame(self, bg=NEON, height=6).pack(fill="x")
        try:
            self.logo = tk.PhotoImage(file=os.path.join(ASSETS, "wordmark_84.png"))
            tk.Label(self, image=self.logo, bg=NIGHT).pack(pady=(26, 6))
        except Exception:
            tk.Label(self, text="GM Читалка", font=(self.H, 26), fg="white", bg=NIGHT).pack(pady=(26, 6))

        self.title_lbl = tk.Label(self, text="Встановлення", font=(self.H, 17), fg="white", bg=NIGHT)
        self.title_lbl.pack(pady=(14, 4))
        self.sub = tk.Label(self, text="Завантажу живі голоси й компоненти (~40 МБ, 1–2 хвилини)\nі створю ярлик, щоб відкривати Читалку одним кліком.",
                            font=(self.B, 11), fg=MUTED, bg=NIGHT, justify="center")
        self.sub.pack()

        self.opts = tk.Frame(self, bg=NIGHT)
        self.opts.pack(pady=(16, 4))
        self.v_desk = tk.BooleanVar(value=True)
        self.v_start = tk.BooleanVar(value=True)
        for text, var in (("Ярлик на робочому столі", self.v_desk), ("Ярлик у меню «Пуск»", self.v_start)):
            tk.Checkbutton(self.opts, text=text, variable=var, font=(self.B, 11), fg="white", bg=NIGHT,
                           selectcolor=NIGHT_3, activebackground=NIGHT, activeforeground=LIME,
                           highlightthickness=0, bd=0).pack(side="left", padx=12)

        st = ttk.Style(self)
        st.theme_use("clam")
        st.configure("GM.Horizontal.TProgressbar", troughcolor=NIGHT_3, background=LIME, bordercolor=NIGHT,
                     lightcolor=LIME, darkcolor=LIME, thickness=12)
        self.bar = ttk.Progressbar(self, style="GM.Horizontal.TProgressbar", length=460, maximum=100)
        self.status = tk.Label(self, text="", font=(self.B, 10), fg=MUTED, bg=NIGHT, wraplength=540)

        self.btn = tk.Label(self, text="ВСТАНОВИТИ", font=(self.H, 15), fg=NIGHT, bg=LIME, padx=40, pady=14,
                            cursor="hand2")
        self.btn.pack(side="bottom", pady=(0, 28))
        self._btn_cmd = self.install
        self.btn.bind("<Button-1>", lambda e: self._btn_cmd and self._btn_cmd())
        self.btn.bind("<Enter>", lambda e: self.btn.configure(bg=LIME_2 if self.btn["fg"] == NIGHT else NEON_2))
        self.btn.bind("<Leave>", lambda e: self.btn.configure(bg=LIME if self.btn["fg"] == NIGHT else NEON))
        self.bind("<Return>", lambda e: self._btn_cmd and self._btn_cmd())
        self.pct = 0

    # ---- ui helpers (thread-safe via after)
    def ui(self, fn, *a):
        self.after(0, fn, *a)

    def set_status(self, t):
        self.status.configure(text=t)

    def set_pct(self, v):
        self.pct = max(self.pct, v)
        self.bar["value"] = self.pct

    def set_button(self, text, cmd, kind="lime"):
        self._btn_cmd = cmd
        if kind == "lime":
            self.btn.configure(text=text, bg=LIME, fg=NIGHT, cursor="hand2")
        elif kind == "neon":
            self.btn.configure(text=text, bg=NEON, fg="white", cursor="hand2")
        else:
            self.btn.configure(text=text, bg=NIGHT_3, fg=MUTED, cursor="arrow")

    # ---- install
    def install(self):
        self.opts.pack_forget()
        self.bar.pack(pady=(22, 8))
        self.status.pack()
        self.set_button("ВСТАНОВЛЮЮ…", None, "off")
        self.title_lbl.configure(text="Встановлюю…")
        threading.Thread(target=self._work, daemon=True).start()

    def _work(self):
        try:
            if not os.path.exists(VPYW):
                self.ui(self.set_status, "Крок 1 з 3 · Готую окреме середовище для програми")
                self.ui(self.set_pct, 5)
                run([base_python(), "-m", "venv", VENV])
            self.ui(self.set_pct, 20)
            self.ui(self.set_status, "Крок 2 з 3 · Завантажую живі голоси та компоненти")
            n = [0]

            def line(l):
                if l.startswith(("Collecting", "Downloading", "Installing", "Successfully", "Requirement already")):
                    n[0] += 1
                    self.ui(self.set_pct, min(85, 20 + n[0] * 4))
                    self.ui(self.set_status, "Крок 2 з 3 · " + l[:80])
            run([VPY, "-m", "pip", "install", "--disable-pip-version-check", "-r",
                 os.path.join(HERE, "requirements.txt")], line)
            self.ui(self.set_pct, 90)
            self.ui(self.set_status, "Крок 3 з 3 · Створюю ярлики")
            if sys.platform == "win32":
                if self.v_desk.get():
                    make_shortcut("[Environment]::GetFolderPath('Desktop')", "GM Читалка")
                if self.v_start.get():
                    make_shortcut("[Environment]::GetFolderPath('Programs')", "GM Читалка")
            self.ui(self.set_pct, 100)
            self.ui(self.done)
        except Exception as e:
            self.ui(self.fail, str(e))

    def done(self):
        self.title_lbl.configure(text="Готово!")
        self.set_status("GM Читалку встановлено. Наступного разу відкривайте її ярликом «GM Читалка».")
        self.set_button("ВІДКРИТИ ЧИТАЛКУ", self.launch, "neon")
        self.after(1200, self.launch)

    def fail(self, msg):
        self.title_lbl.configure(text="Не вийшло встановити")
        self.set_status("Перевірте інтернет і спробуйте ще раз.\n\n" + msg[-300:])
        self.set_button("СПРОБУВАТИ ЩЕ", self.install, "lime")

    def launch(self):
        if getattr(self, "_launched", False):
            return
        self._launched = True
        try:
            subprocess.Popen([VPYW, APP], cwd=HERE)
        finally:
            self.destroy()


if __name__ == "__main__":
    Setup().mainloop()

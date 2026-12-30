"""عناصر واجهة مشتركة بين تطبيق المريض وتطبيق مقدم الرعاية (Tkinter).

الواجهة عربي: الصفوف بتترص من اليمين للشمال (pack(side="right"))، والكلام محاذي يمين.
"""
import tkinter as tk
from tkinter import ttk

from . import theme

AR_DAYS = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]
AR_MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
             "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
FORMS = {"tablet": "أقراص", "tablets": "أقراص", "capsule": "كبسولات", "capsules": "كبسولات",
         "syrup": "شراب", "injection": "حقن", "drops": "نقط", "cream": "كريم"}


def fmt_num(x) -> str:
    try:
        return f"{float(x):g}"
    except (TypeError, ValueError):
        return str(x)


def fmt_time(hm):
    """(8, 0) -> ('8:00', 'صباحًا')"""
    if not hm:
        return "--:--", ""
    h, m = hm
    return f"{(h % 12) or 12}:{m:02d}", ("صباحًا" if h < 12 else "مساءً")


def label(parent, text="", size=10, bold=False, fg=theme.TEXT, bg=None, wrap=0, **kw):
    """Label عربي: محاذي يمين."""
    bg = bg if bg is not None else _bg(parent)
    return tk.Label(parent, text=text, font=theme.font(size, bold), fg=fg, bg=bg, anchor="e", justify="right",
                    wraplength=wrap, **kw)


def _bg(widget):
    try:
        return widget.cget("background")
    except tk.TclError:
        try:
            return ttk.Style().lookup(widget.winfo_class(), "background") or theme.BG
        except tk.TclError:
            return theme.BG


def chip(parent, text, colors, size=9):
    bg, fg = colors
    return tk.Label(parent, text=text, bg=bg, fg=fg, font=theme.font(size, True), padx=10, pady=2)


def card(parent, border=theme.BORDER, bg=theme.CARD, thickness=1, padx=16, pady=12):
    """صندوق أبيض بحدود. بيرجع (outer, inner): حط العناصر جوه inner."""
    outer = tk.Frame(parent, bg=bg, highlightbackground=border, highlightcolor=border, highlightthickness=thickness)
    inner = tk.Frame(outer, bg=bg)
    inner.pack(fill="both", expand=True, padx=padx, pady=pady)
    return outer, inner


def row(parent, bg=None):
    return tk.Frame(parent, bg=bg if bg is not None else _bg(parent))


class StatCard(tk.Frame):
    def __init__(self, parent, title: str, color: str):
        super().__init__(parent, bg=theme.CARD, highlightbackground=theme.BORDER, highlightthickness=1)
        self.value = tk.Label(self, text="0", font=theme.font(22, True), fg=color, bg=theme.CARD, anchor="e")
        self.value.pack(fill="x", padx=16, pady=(10, 0))
        self.title = label(self, title, 9, fg=theme.MUTED, bg=theme.CARD)
        self.title.pack(fill="x", padx=16, pady=(0, 10))

    def set(self, v):
        self.value.config(text=str(v))


class ScrollFrame(tk.Frame):
    """قايمة بتعمل scroll. ضيف العناصر في self.inner، و clear() بتفضّيها."""

    def __init__(self, parent, bg=theme.BG):
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.bar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.bar.set)
        self.bar.pack(side="left", fill="y")
        self.canvas.pack(side="right", fill="both", expand=True)
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        for w in (self.canvas, self.inner):
            w.bind("<Enter>", self._bind_wheel)
            w.bind("<Leave>", self._unbind_wheel)

    def _bind_wheel(self, _e):
        self.canvas.bind_all("<MouseWheel>", self._wheel)
        self.canvas.bind_all("<Button-4>", lambda e: self.canvas.yview_scroll(-2, "units"))
        self.canvas.bind_all("<Button-5>", lambda e: self.canvas.yview_scroll(2, "units"))

    def _unbind_wheel(self, _e):
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.canvas.unbind_all(seq)

    def _wheel(self, e):
        self.canvas.yview_scroll(int(-e.delta / 120) or (-1 if e.delta > 0 else 1), "units")

    def clear(self):
        for w in self.inner.winfo_children():
            w.destroy()
        self.canvas.yview_moveto(0)


def empty_state(parent, title: str, text: str, bg=theme.BG):
    f = tk.Frame(parent, bg=bg)
    tk.Label(f, text=title, font=theme.font(13, True), fg=theme.NAVY, bg=bg).pack(pady=(50, 6))
    tk.Label(f, text=text, font=theme.font(10), fg=theme.MUTED, bg=bg, wraplength=480, justify="center").pack()
    return f


def progress(parent, value: float, total: float, low: bool):
    bar = ttk.Progressbar(parent, orient="horizontal", mode="determinate",
                          style="Low.Horizontal.TProgressbar" if low else "Horizontal.TProgressbar",
                          maximum=max(total, 1), value=max(0.0, min(value, total or 1)))
    return bar

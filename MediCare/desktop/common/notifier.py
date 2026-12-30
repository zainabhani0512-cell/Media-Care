"""منبه التذكيرات والتنبيهات (Tkinter).

- نافذة واحدة بس (مش نافذة جديدة كل مرة)، بتطلع فوق كل البرامج.
- صوت منبه واضح على ويندوز (winsound)، وعلى غيره صوت الجرس بتاع Tk.
- لو التطبيق متصغّر بيرجع يظهر.
"""
import math
import os
import struct
import sys
import tempfile
import tkinter as tk
import wave
from tkinter import ttk

from . import theme

_wav_path = None


def _alarm_wav() -> str:
    """بيعمل ملف صوت منبه (3 نغمات) مرة واحدة في فولدر مؤقت."""
    global _wav_path
    if _wav_path and os.path.exists(_wav_path):
        return _wav_path
    rate = 22050
    frames = bytearray()
    for freq in (880, 988, 1175):
        n = int(rate * 0.22)
        for i in range(n):
            env = min(1.0, i / 400, (n - i) / 400)
            frames += struct.pack("<h", int(0.55 * 32767 * env * math.sin(2 * math.pi * freq * i / rate)))
        frames += b"\x00\x00" * int(rate * 0.08)
    frames += b"\x00\x00" * int(rate * 0.4)
    path = os.path.join(tempfile.gettempdir(), "medicare_alarm.wav")
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(frames))
    _wav_path = path
    return path


def play_alarm(widget) -> None:
    if sys.platform == "win32":
        try:
            import winsound
            winsound.PlaySound(_alarm_wav(), winsound.SND_FILENAME | winsound.SND_ASYNC)
            return
        except Exception:  # noqa: BLE001
            pass
    try:
        widget.bell()
    except tk.TclError:
        pass


def stop_alarm() -> None:
    if sys.platform == "win32":
        try:
            import winsound
            winsound.PlaySound(None, 0)
        except Exception:  # noqa: BLE001
            pass


def bring_to_front(root) -> None:
    try:
        if root.state() == "iconic":
            root.deiconify()
        root.lift()
        root.attributes("-topmost", True)
        root.after(400, lambda: root.attributes("-topmost", False))
    except tk.TclError:
        pass


def reminder_line(n: dict, with_patient: bool = True) -> str:
    """تذكير من السيرفر ← سطر مقروء:  «Concor — الساعة 08:00 (تذكير 2 من 3)»."""
    title, msg = n.get("title", ""), n.get("message", "")
    med = title.split(":", 1)[-1].strip() or "دواء"
    attempt = title[title.find("(") + 1:title.find(")")] if "(" in title else ""
    hm = msg.split(" في ")[-1][:5] if " في " in msg else ""
    patient = msg.split("للمريض ")[-1].split(" في ")[0] if "للمريض " in msg else ""
    line = f"💊 {med}"
    if hm:
        line += f" — الساعة {hm}"
    if attempt:
        a, _, total = attempt.partition("/")
        line += f"  (تذكير {a} من {total or 3})"
    if patient and with_patient:
        line += f"\nالمريض: {patient}"
    return line


def reminder_key(n: dict) -> tuple:
    """جرعة واحدة = نفس الدوا ونفس الميعاد (عشان نعرض آخر تذكير بس مش التلاتة)."""
    msg = n.get("message", "")
    return (n.get("title", "").split(":", 1)[-1].strip(), msg.split(" في ")[-1][:5])


class AlarmWindow:
    """نافذة المنبه. لو جه تذكير جديد وهي مفتوحة، بيتضاف لنفس النافذة."""

    def __init__(self, root):
        self.root = root
        self.win = None
        self._lines: list[str] = []
        self._on_action = None

    def is_open(self) -> bool:
        return self.win is not None and self.win.winfo_exists()

    def _build(self):
        w = tk.Toplevel(self.root)
        w.configure(bg=theme.CARD)
        w.resizable(False, False)
        w.attributes("-topmost", True)
        w.protocol("WM_DELETE_WINDOW", self.close)
        box = tk.Frame(w, bg=theme.CARD)
        box.pack(fill="both", expand=True, padx=24, pady=18)
        self.title = tk.Label(box, font=theme.font(14, True), fg=theme.NAVY, bg=theme.CARD, anchor="e", justify="right")
        self.title.pack(fill="x")
        self.body = tk.Label(box, font=theme.font(12), fg=theme.TEXT, bg=theme.CARD, anchor="e", justify="right",
                             wraplength=430)
        self.body.pack(fill="x", pady=(10, 6))
        self.footer = tk.Label(box, font=theme.font(9), fg=theme.MUTED, bg=theme.CARD, anchor="e", justify="right",
                               wraplength=430)
        self.footer.pack(fill="x")
        btns = tk.Frame(box, bg=theme.CARD)
        btns.pack(fill="x", pady=(14, 0))
        self.action = ttk.Button(btns, style="Primary.TButton", command=self._run_action)
        ttk.Button(btns, text="تمام", style="Secondary.TButton", command=self.close).pack(side="left")
        self.action.pack(side="left", padx=8)
        self.win = w

    def show(self, title: str, lines: list[str], footer: str = "", urgent: bool = False,
             action_text: str = "", on_action=None):
        if not self.is_open():
            self._lines.clear()
            self._build()
        for line in lines:
            if line not in self._lines:
                self._lines.append(line)
        self._lines = self._lines[-6:]
        self.win.title(title)
        self.title.config(text=("⚠  " if urgent else "⏰  ") + title, fg=theme.RED if urgent else theme.NAVY)
        self.body.config(text="\n\n".join(self._lines))
        self.footer.config(text=footer)
        self._on_action = on_action if action_text else None
        if self._on_action:
            self.action.config(text=action_text)
            self.action.pack(side="left", padx=8)
        else:
            self.action.pack_forget()
        bring_to_front(self.root)
        self.win.deiconify()
        self.win.lift()
        self.win.focus_force()
        play_alarm(self.win)

    def _run_action(self):
        cb = self._on_action
        self.close()
        if cb:
            cb()

    def close(self):
        stop_alarm()
        if self.is_open():
            self.win.destroy()
        self.win = None
        self._lines.clear()

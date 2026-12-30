"""الألوان والخطوط وستايل ttk — مشتركة بين التطبيقين."""
import sys
from tkinter import font as tkfont
from tkinter import ttk

NAVY = "#17324d"
TEAL = "#1f7a8c"
TEAL_DARK = "#17606f"
GREEN = "#2e8b61"
AMBER = "#c98a1b"
RED = "#c0392b"
BG = "#eef3f7"
CARD = "#ffffff"
BORDER = "#dbe4ec"
TEXT = "#1d2b3a"
MUTED = "#6b7c8d"
SOFT = "#f6f9fb"

# الحالة ← (لون الخلفية، لون الكلام)
STATUS_STYLE = {
    "taken": ("#e3f4ec", GREEN),
    "upcoming": ("#e6f0f7", TEAL),
    "overdue": ("#fdecea", RED),
    "skipped": ("#eef0f2", MUTED),
    "missed": ("#fdecea", RED),
    "unknown": ("#eef0f2", MUTED),
}

# خط بيدعم العربي: على ويندوز Segoe UI (العربي بيظهر متوصّل ومن اليمين للشمال)
FAMILY = "Segoe UI" if sys.platform == "win32" else "DejaVu Sans"


def font(size: int = 10, bold: bool = False):
    return (FAMILY, size, "bold" if bold else "normal")


def setup(root) -> None:
    """بيظبط الخط الافتراضي وستايلات ttk (الأزرار، التبويبات، الشريط...)."""
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
        try:
            tkfont.nametofont(name).configure(family=FAMILY, size=10)
        except Exception:  # noqa: BLE001
            pass
    root.configure(bg=BG)
    root.option_add("*Font", font(10))
    st = ttk.Style(root)
    st.theme_use("clam")
    st.configure(".", background=BG, foreground=TEXT, font=font(10))
    st.configure("TFrame", background=BG)
    st.configure("Card.TFrame", background=CARD)
    st.configure("TLabel", background=BG, foreground=TEXT)
    st.configure("TEntry", fieldbackground=SOFT, bordercolor=BORDER, padding=6)
    st.configure("TCombobox", fieldbackground=SOFT, padding=4)
    st.configure("TSpinbox", fieldbackground=SOFT, padding=4)
    st.configure("TCheckbutton", background=CARD)

    def button(style, bg, fg, active, border=None, pad=(14, 6), bold=True):
        st.configure(style, background=bg, foreground=fg, borderwidth=1, focusthickness=0,
                     bordercolor=border or bg, lightcolor=bg, darkcolor=bg, padding=pad, font=font(10, bold))
        st.map(style, background=[("disabled", "#c9d3dc"), ("active", active)],
               foreground=[("disabled", "#f4f6f8")])

    button("Primary.TButton", TEAL, "white", TEAL_DARK, pad=(18, 8))
    button("Taken.TButton", GREEN, "white", "#257352")
    button("Secondary.TButton", "white", TEAL_DARK, "#eef6f8", border=BORDER)
    button("Small.TButton", "#f2f6f9", NAVY, "#e6eef4", border=BORDER, pad=(10, 4), bold=False)
    button("Danger.TButton", "white", RED, "#fdecea", border="#efc2bc", pad=(10, 4), bold=False)
    button("Ghost.TButton", NAVY, "white", "#244666", border="#3a5675", pad=(12, 5), bold=False)
    st.configure("Link.TButton", background=CARD, foreground=TEAL, borderwidth=0, padding=2, font=font(9, True))
    st.map("Link.TButton", background=[("active", CARD)], foreground=[("active", TEAL_DARK)])

    st.configure("TNotebook", background=BG, borderwidth=0, tabmargins=(0, 6, 0, 0))
    st.configure("TNotebook.Tab", background=BG, foreground=MUTED, padding=(16, 7), font=font(10, True), borderwidth=0)
    st.map("TNotebook.Tab", background=[("selected", CARD)], foreground=[("selected", TEAL)])
    st.configure("Horizontal.TProgressbar", troughcolor="#e8eef3", background=TEAL, bordercolor="#e8eef3",
                 lightcolor=TEAL, darkcolor=TEAL, thickness=9)
    st.configure("Low.Horizontal.TProgressbar", troughcolor="#e8eef3", background=RED, bordercolor="#e8eef3",
                 lightcolor=RED, darkcolor=RED, thickness=9)

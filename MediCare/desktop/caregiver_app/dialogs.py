"""نوافذ الإضافة والتعديل (Tkinter): مريض جديد، دواء، موعد جرعة، ربط حساب المريض.

كل نافذة Modal: بتمنع الشغل في النافذة الرئيسية لحد ما تتقفل، و ask() بترجع البيانات أو None لو اتلغت.
"""
import tkinter as tk
from datetime import date, timedelta
from tkinter import ttk
from typing import Optional

from common import theme

DOSAGE_FORMS = [("", "—"), ("tablets", "أقراص"), ("capsules", "كبسولات"), ("syrup", "شراب"),
                ("injection", "حقن"), ("drops", "نقط"), ("cream", "كريم")]
BLOOD_TYPES = ["—", "A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]
GENDERS = [(None, "—"), ("male", "ذكر"), ("female", "أنثى")]


def valid_date(text: str) -> bool:
    try:
        date.fromisoformat(text.strip())
        return True
    except ValueError:
        return False


class FormDialog(tk.Toplevel):
    """أساس كل النوافذ: عنوان، صفوف (اسم الحقل يمين والخانة شمال)، رسالة خطأ، وزرارين."""

    def __init__(self, parent, title: str, ok_text: str = "حفظ"):
        super().__init__(parent)
        self.title(title)
        self.configure(bg=theme.CARD)
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())
        self.result = None
        box = tk.Frame(self, bg=theme.CARD)
        box.pack(fill="both", expand=True, padx=24, pady=18)
        tk.Label(box, text=title, font=theme.font(14, True), fg=theme.NAVY, bg=theme.CARD, anchor="e").pack(fill="x")
        self.form = tk.Frame(box, bg=theme.CARD)
        self.form.pack(fill="x", pady=(12, 4))
        self.form.columnconfigure(0, weight=1)
        self._row = 0
        self._error_anchor = tk.Frame(box, bg=theme.CARD)
        self._error_anchor.pack(fill="x")
        self.error = tk.Label(self._error_anchor, text="", fg=theme.RED, bg="#fdecea", font=theme.font(9), anchor="e",
                              justify="right", wraplength=420, padx=8, pady=5)
        btns = tk.Frame(box, bg=theme.CARD)
        btns.pack(fill="x", pady=(12, 0))
        ttk.Button(btns, text=ok_text, style="Primary.TButton", command=self._ok).pack(side="left")
        ttk.Button(btns, text="إلغاء", style="Secondary.TButton", command=self.destroy).pack(side="left", padx=8)
        self.bind("<Escape>", lambda e: self.destroy())
        self.bind("<Return>", lambda e: self._ok() if not isinstance(e.widget, tk.Text) else None)

    # ------------------------------------------------------------ fields
    def add(self, text: str, widget, hint: str = ""):
        tk.Label(self.form, text=text, bg=theme.CARD, fg=theme.TEXT, font=theme.font(10), anchor="e"
                 ).grid(row=self._row, column=1, sticky="e", padx=(12, 0), pady=5)
        widget.grid(row=self._row, column=0, sticky="we", pady=5)
        self._row += 1
        if hint:
            tk.Label(self.form, text=hint, bg=theme.CARD, fg=theme.MUTED, font=theme.font(8), anchor="e",
                     justify="right", wraplength=330).grid(row=self._row, column=0, sticky="e")
            self._row += 1
        return widget

    def entry(self, value="", ltr=False, width=34):
        e = ttk.Entry(self.form, width=width, justify="left" if ltr else "right")
        if value:
            e.insert(0, value)
        return e

    def combo(self, labels, current=0, width=32):
        c = ttk.Combobox(self.form, values=labels, state="readonly", width=width, justify="right")
        c.current(current)
        return c

    def optional_date(self, value: Optional[str], default: date, check_text: str):
        """تاريخ اختياري: checkbox + خانة تاريخ (YYYY-MM-DD)."""
        f = tk.Frame(self.form, bg=theme.CARD)
        var = tk.BooleanVar(value=bool(value))
        e = ttk.Entry(f, width=14, justify="left")
        e.insert(0, (value or default.isoformat())[:10])
        cb = ttk.Checkbutton(f, text=check_text, variable=var,
                             command=lambda: e.state(["!disabled"] if var.get() else ["disabled"]))
        cb.pack(side="right")
        e.pack(side="right", padx=8)
        if not var.get():
            e.state(["disabled"])
        f.var, f.entry = var, e
        return f

    @staticmethod
    def date_value(f) -> Optional[str]:
        return f.entry.get().strip() if f.var.get() else None

    # ------------------------------------------------------------- flow
    def validate(self) -> str:
        return ""

    def data(self) -> dict:
        return {}

    def _ok(self):
        msg = self.validate()
        if msg:
            self.error.config(text=msg)
            self.error.pack(fill="x", pady=(6, 0))
            return
        self.result = self.data()
        self.destroy()

    def ask(self):
        """بتفتح النافذة وتستنى لحد ما تتقفل. بترجع البيانات أو None."""
        self.update_idletasks()
        p = self.master.winfo_toplevel()
        x = p.winfo_rootx() + (p.winfo_width() - self.winfo_reqwidth()) // 2
        y = p.winfo_rooty() + (p.winfo_height() - self.winfo_reqheight()) // 3
        self.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        self.grab_set()
        self.focus_force()
        self.wait_window()
        return self.result


# =================================================================== patient
class PatientDialog(FormDialog):
    def __init__(self, parent):
        super().__init__(parent, "إضافة مريض جديد", "إضافة")
        self.name = self.add("اسم المريض *", self.entry())
        self.birth = self.add("تاريخ الميلاد", self.optional_date(None, date(1970, 1, 1), "معروف"))
        self.gender = self.add("النوع", self.combo([g[1] for g in GENDERS]))
        self.blood = self.add("فصيلة الدم", self.combo(BLOOD_TYPES))
        self.chronic = self.add("أمراض مزمنة", self.entry())
        self.notes = self.add("ملاحظات", self.entry())
        self.email = self.add("إيميل حساب المريض", self.entry(ltr=True),
                              hint="اختياري: لو المريض عامل حساب من تطبيق المريض اكتب إيميله، عشان يشوف أدويته "
                                   "ويأكد جرعاته. لو لسه ماعملش حساب سيبها فاضية، وتقدر تربطه بعدين.")
        self.name.focus_set()

    def validate(self) -> str:
        if not self.name.get().strip():
            return "اكتب اسم المريض."
        if self.birth.var.get() and not valid_date(self.birth.entry.get()):
            return "تاريخ الميلاد لازم يكون بالشكل ده: 1970-01-31"
        e = self.email.get().strip()
        if e and "@" not in e:
            return "الإيميل مش مكتوب صح."
        return ""

    def data(self) -> dict:
        blood = self.blood.get()
        return {
            "full_name": self.name.get().strip(),
            "birth_date": self.date_value(self.birth),
            "gender": GENDERS[self.gender.current()][0],
            "blood_type": None if blood == "—" else blood,
            "chronic_conditions": self.chronic.get().strip() or None,
            "notes": self.notes.get().strip() or None,
            "patient_email": self.email.get().strip() or None,
        }


# ================================================================== medicine
class MedicineDialog(FormDialog):
    def __init__(self, parent, med: Optional[dict] = None):
        super().__init__(parent, "تعديل الدواء" if med else "إضافة دواء", "حفظ" if med else "إضافة")
        med = med or {}
        self.name = self.add("اسم الدواء *", self.entry(med.get("med_name", ""), ltr=True))
        cur = (med.get("dosage_form") or "").lower()
        forms = list(DOSAGE_FORMS)
        if cur and cur not in [f[0] for f in forms]:
            forms.append((med["dosage_form"], med["dosage_form"]))
        self._forms = forms
        idx = next((i for i, f in enumerate(forms) if f[0] == cur), 0)
        self.form_box = self.add("الشكل", self.combo([f[1] for f in forms], idx))
        self.strength = self.add("التركيز", self.entry(med.get("strength") or "", ltr=True))
        self.total_var = tk.StringVar(value=str(int(med.get("total_quantity") or 30)))
        self.remaining_var = tk.StringVar(value=f"{float(med.get('remaining_quantity', self.total_var.get())):g}")
        self.total = self.add("الكمية الكلية *", ttk.Spinbox(self.form, from_=1, to=100000, textvariable=self.total_var,
                                                            width=12, justify="left"))
        self.remaining = self.add("المتبقي *", ttk.Spinbox(self.form, from_=0, to=100000, increment=0.5,
                                                          textvariable=self.remaining_var, width=12, justify="left"))
        if not med:  # في الإضافة: المتبقي يمشي مع الكمية الكلية
            self.total_var.trace_add("write", lambda *_: self.remaining_var.set(self.total_var.get()))
        self.expiry = self.add("الصلاحية", self.optional_date(med.get("expiry_date"), date.today() + timedelta(days=365),
                                                            "ليه تاريخ صلاحية"))
        self.notes = self.add("ملاحظات", self.entry(med.get("notes") or ""))
        self.name.focus_set()

    def _numbers(self):
        try:
            return int(float(self.total_var.get())), float(self.remaining_var.get())
        except ValueError:
            return None, None

    def validate(self) -> str:
        if not self.name.get().strip():
            return "اكتب اسم الدواء."
        total, remaining = self._numbers()
        if total is None or total < 1 or remaining < 0:
            return "الكمية الكلية لازم تكون رقم أكبر من صفر، والمتبقي رقم مش سالب."
        if remaining > total:
            return "المتبقي مينفعش يكون أكتر من الكمية الكلية."
        if self.expiry.var.get() and not valid_date(self.expiry.entry.get()):
            return "تاريخ الصلاحية لازم يكون بالشكل ده: 2027-03-31"
        return ""

    def data(self) -> dict:
        total, remaining = self._numbers()
        return {
            "med_name": self.name.get().strip(),
            "dosage_form": self._forms[self.form_box.current()][0] or None,
            "strength": self.strength.get().strip() or None,
            "total_quantity": total,
            "remaining_quantity": remaining,
            "expiry_date": self.date_value(self.expiry),
            "notes": self.notes.get().strip() or None,
        }


# ================================================================== schedule
class ScheduleDialog(FormDialog):
    def __init__(self, parent, med_name: str = "", sched: Optional[dict] = None):
        title = f"تعديل موعد — {med_name}" if sched else f"إضافة موعد — {med_name}"
        super().__init__(parent, title, "حفظ" if sched else "إضافة")
        sched = sched or {}
        h, _, m = (sched.get("scheduled_time") or "08:00").strip().partition(":")
        tf = tk.Frame(self.form, bg=theme.CARD)
        self.hour = tk.StringVar(value=f"{int(h or 8):02d}")
        self.minute = tk.StringVar(value=f"{int((m or '0')[:2]):02d}")
        # الوقت بيتكتب شمال ← يمين زي الساعة: HH : MM
        ttk.Spinbox(tf, from_=0, to=23, textvariable=self.hour, width=4, format="%02.0f", wrap=True,
                    justify="center").pack(side="left")
        tk.Label(tf, text=":", bg=theme.CARD).pack(side="left", padx=2)
        ttk.Spinbox(tf, from_=0, to=59, textvariable=self.minute, width=4, format="%02.0f", wrap=True,
                    justify="center").pack(side="left")
        self.add("الميعاد * (24 ساعة)", tf, hint="مثال: 08:00 للصبح، 21:00 بالليل")
        self.amount = tk.StringVar(value=f"{float(sched.get('dose_amount') or 1):g}")
        self.add("كمية الجرعة *", ttk.Spinbox(self.form, from_=0.25, to=100, increment=0.25, textvariable=self.amount,
                                             width=12, justify="left"))
        self.freq = self.add("التكرار", self.combo(["يومياً"]))
        self.start = self.add("يبدأ من * (YYYY-MM-DD)", self.entry((sched.get("start_date") or date.today().isoformat())[:10],
                                                                  ltr=True, width=14))
        self.end = self.add("ينتهي", self.optional_date(sched.get("end_date"), date.today() + timedelta(days=30), "لحد تاريخ"))
        self.active = None
        if sched:
            self.active = tk.BooleanVar(value=bool(sched.get("is_active", 1)))
            self.add("", ttk.Checkbutton(self.form, text="الموعد شغال (التذكيرات شغالة)", variable=self.active))

    def _time(self) -> Optional[str]:
        try:
            h, m = int(self.hour.get()), int(self.minute.get())
        except ValueError:
            return None
        return f"{h:02d}:{m:02d}" if 0 <= h <= 23 and 0 <= m <= 59 else None

    def validate(self) -> str:
        if not self._time():
            return "الميعاد مش صح: الساعة من 0 لـ 23 والدقايق من 0 لـ 59."
        try:
            if float(self.amount.get()) <= 0:
                raise ValueError
        except ValueError:
            return "كمية الجرعة لازم تكون رقم أكبر من صفر."
        if not valid_date(self.start.get()):
            return "تاريخ البداية لازم يكون بالشكل ده: 2026-12-31"
        end = self.date_value(self.end)
        if end is not None and not valid_date(end):
            return "تاريخ النهاية لازم يكون بالشكل ده: 2026-12-31"
        if end and end < self.start.get().strip():
            return "تاريخ النهاية لازم يكون بعد تاريخ البداية."
        return ""

    def data(self) -> dict:
        d = {
            "scheduled_time": self._time(),
            "dose_amount": float(self.amount.get()),
            "frequency": "daily",
            "start_date": self.start.get().strip(),
            "end_date": self.date_value(self.end),
        }
        if self.active is not None:
            d["is_active"] = 1 if self.active.get() else 0
        return d


# ============================================================ link account
class LinkAccountDialog(FormDialog):
    def __init__(self, parent, patient_name: str = ""):
        super().__init__(parent, f"ربط حساب المريض — {patient_name}", "ربط")
        self.email = self.add("إيميل حساب المريض *", self.entry(ltr=True),
                              hint="المريض لازم يكون عامل حساب الأول من تطبيق المريض («إنشاء حساب جديد»). بعد الربط "
                                   "هيشوف أدويته وجرعاته ويقدر يأكدها، والتذكيرات هتوصله هو.")
        self.email.focus_set()

    def validate(self) -> str:
        e = self.email.get().strip()
        return "" if e and "@" in e else "اكتب إيميل حساب المريض."

    def data(self) -> dict:
        return {"patient_email": self.email.get().strip()}

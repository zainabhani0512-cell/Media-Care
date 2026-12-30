"""لوحة المريض (Patient Dashboard) — Tkinter.

- جرعات النهارده وحالة كل جرعة، وزر Taken.
- أدويتي: المخزون والصلاحية والمواعيد.
- تحديث تلقائي كل 30 ثانية، والتذكيرات (المنبه) كل 15 ثانية.
"""
from datetime import date, datetime
import tkinter as tk
from tkinter import messagebox, ttk

from common import theme
from common.api_client import ApiClient, ApiError
from common.notifier import AlarmWindow, reminder_key, reminder_line
from common.widgets import (AR_DAYS, AR_MONTHS, FORMS, ScrollFrame, StatCard, card, chip, empty_state, fmt_num,
                            fmt_time, label, progress, row)
from common.workers import run_async
from patient_app.doses import load_dashboard, parse_hm, stats

AUTO_REFRESH_MS = 30_000
REMINDER_POLL_MS = 15_000
STATE_TEXT = {"taken": "تم تناولها", "upcoming": "لسه جاية", "overdue": "متأخرة", "skipped": "متخطاة", "unknown": "—"}
STATE_BORDER = {"overdue": "#efb5ae", "taken": "#bfe3cf"}


class DashboardPage(tk.Frame):
    def __init__(self, parent, api: ApiClient, on_logout, on_expired):
        super().__init__(parent, bg=theme.BG)
        self.api, self.on_logout, self.on_expired = api, on_logout, on_expired
        self._gen = 0          # رقم آخر تحميل: أي رد أقدم منه بيتجاهل
        self._session = 0      # بيزيد مع كل خروج، عشان تذكيرات جلسة قديمة ماتظهرش
        self._busy = False
        self._checking = False
        self._timers = []
        self._shown_reminders: set[int] = set()
        self._patients: list[dict] = []
        self.alarm = AlarmWindow(self.winfo_toplevel())
        self._build()

    # --------------------------------------------------------------- UI
    def _build(self):
        bar = tk.Frame(self, bg=theme.NAVY, height=58)
        bar.pack(fill="x")
        bar.pack_propagate(False)
        tk.Label(bar, text="MediCare", font=theme.font(16, True), fg="white", bg=theme.NAVY).pack(side="right", padx=20)
        self.picker = ttk.Combobox(bar, state="readonly", width=22, justify="right")
        self.picker.bind("<<ComboboxSelected>>", lambda e: self.refresh())
        ttk.Button(bar, text="خروج", style="Ghost.TButton", command=self.on_logout).pack(side="left", padx=(20, 6))
        self.refresh_btn = ttk.Button(bar, text="تحديث", style="Ghost.TButton", command=self.refresh)
        self.refresh_btn.pack(side="left", padx=6)
        self.user_label = tk.Label(bar, font=theme.font(10), fg="#dbe6f0", bg=theme.NAVY)
        self.user_label.pack(side="left", padx=10)

        body = tk.Frame(self, bg=theme.BG)
        body.pack(fill="both", expand=True, padx=26, pady=(14, 6))
        d = date.today()
        label(body, f"{AR_DAYS[d.weekday()]} {d.day} {AR_MONTHS[d.month - 1]} {d.year}", 10, fg=theme.MUTED).pack(fill="x")

        self.banner = tk.Label(body, font=theme.font(10, True), fg="#8a5a00", bg="#fff4dd", anchor="e", justify="right",
                               padx=12, pady=8, wraplength=900)

        cards = row(body)
        cards.pack(fill="x", pady=(8, 10))
        self.s_total = StatCard(cards, "جرعات النهارده", theme.NAVY)
        self.s_taken = StatCard(cards, "تم تناولها", theme.GREEN)
        self.s_up = StatCard(cards, "لسه جاية", theme.TEAL)
        self.s_over = StatCard(cards, "متأخرة", theme.RED)
        for i, c in enumerate((self.s_total, self.s_taken, self.s_up, self.s_over)):
            c.pack(side="right", fill="x", expand=True, padx=(0 if i == 0 else 10, 0))
        self.cards_row = cards

        self.tabs = ttk.Notebook(body)
        self.tabs.pack(fill="both", expand=True)
        self.doses_list = ScrollFrame(self.tabs)
        self.meds_list = ScrollFrame(self.tabs)
        self.tabs.add(self.doses_list, text="جرعات النهارده")
        self.tabs.add(self.meds_list, text="أدويتي")

        self.status = label(body, "", 9, fg=theme.MUTED)
        self.status.pack(fill="x", pady=(6, 0))

    # ----------------------------------------------------------- flow
    def start(self):
        self.user_label.config(text=self.api.user["full_name"])
        self.status.config(text="جاري التحميل…")
        self._shown_reminders.clear()
        run_async(self.api.my_patients, (), self._on_patients, self._on_error)
        self._every(AUTO_REFRESH_MS, self._auto_refresh)
        self._every(REMINDER_POLL_MS, self._check_reminders)
        self._check_reminders()

    def stop(self):
        for t in self._timers:
            try:
                self.after_cancel(t)
            except tk.TclError:
                pass
        self._timers.clear()
        self._gen += 1
        self._session += 1
        self.alarm.close()

    def _every(self, ms, fn):
        def tick():
            fn()
            self._timers.append(self.after(ms, tick))
        self._timers.append(self.after(ms, tick))

    def _on_patients(self, patients):
        self._patients = patients
        if not patients:
            return self._show_no_patient()
        self.picker.config(values=[p["full_name"] for p in patients])
        self.picker.current(0)
        if len(patients) > 1:
            self.picker.pack(side="right", padx=10)
        self.refresh()

    def _show_no_patient(self):
        self.status.config(text="")
        for lst in (self.doses_list, self.meds_list):
            lst.clear()
        email = (self.api.user or {}).get("email", "")
        empty_state(self.doses_list.inner, "حسابك لسه مش مربوط بملف مريض",
                    f"ادّي الإيميل ده لمقدم الرعاية:  {email}\n"
                    "هو هيربطه بملفك من تطبيق مقدم الرعاية (زر «ربط حساب المريض» أو وهو بيضيفك كمريض جديد).\n"
                    "أول ما يربطه، أدويتك هتظهر هنا لوحدها.").pack(fill="x")

    @property
    def patient_id(self):
        i = self.picker.current()
        return self._patients[i]["patient_id"] if self._patients and i >= 0 else None

    def _auto_refresh(self):
        if not self._busy and self.patient_id is not None:
            self.refresh(quiet=True)
        elif not self._patients:
            # الحساب لسه مش مربوط: نشيّك تاني، يمكن مقدم الرعاية ربطه
            run_async(self.api.my_patients, (), self._on_patients_recheck, self._on_reminder_error)

    def _on_patients_recheck(self, patients):
        if patients and not self._patients:
            self._on_patients(patients)
            self.status.config(text="حسابك اتربط بملفك ✓")

    def refresh(self, quiet: bool = False):
        pid = self.patient_id
        if pid is None:
            return
        self._gen += 1
        self._busy = True
        if not quiet:
            self.status.config(text="جاري التحديث…")
        self.refresh_btn.state(["disabled"])
        run_async(load_dashboard, (self.api, pid, self._gen), self._on_loaded, self._on_error)

    def _on_loaded(self, data):
        if data["gen"] != self._gen:
            return  # رد قديم
        self._busy = False
        self.refresh_btn.state(["!disabled"])
        doses = data["doses"]
        s = stats(doses)
        self.s_total.set(s["total"]); self.s_taken.set(s["taken"])
        self.s_up.set(s["upcoming"]); self.s_over.set(s["overdue"])

        overdue = [d for d in doses if d["state"] == "overdue"]
        if overdue:
            names = "، ".join(dict.fromkeys(d["med_name"] for d in overdue))
            self.banner.config(text=f"عندك {len(overdue)} جرعة متأخرة محتاجة تأكيد: {names}")
            self.banner.pack(fill="x", pady=(8, 0), before=self.cards_row)
        else:
            self.banner.pack_forget()
        self._fill_doses(doses)
        self._fill_meds(data["meds"])
        self.status.config(text=f"آخر تحديث: {datetime.now():%H:%M:%S}")

    # ---------------------------------------------------------- cards
    def _fill_doses(self, doses):
        lst = self.doses_list
        lst.clear()
        if not doses:
            empty_state(lst.inner, "مفيش جرعات النهارده", "مفيش أدوية ليها مواعيد النهارده. استمتع بيومك.").pack(fill="x")
        for d in doses:
            self._dose_card(lst.inner, d).pack(fill="x", pady=(10, 0), padx=2)

    def _dose_card(self, parent, d):
        outer, inner = card(parent, border=STATE_BORDER.get(d["state"], theme.BORDER),
                            bg="#f4fbf7" if d["state"] == "taken" else theme.CARD)
        bg = outer.cget("bg")
        t, p = fmt_time(d["hm"])
        tcol = tk.Frame(inner, bg=bg, width=90)
        tcol.pack(side="right", fill="y")
        tk.Label(tcol, text=t, font=theme.font(18, True), fg=theme.NAVY, bg=bg).pack()
        tk.Label(tcol, text=p, font=theme.font(9), fg=theme.MUTED, bg=bg).pack()
        tk.Frame(inner, bg=theme.BORDER, width=1).pack(side="right", fill="y", padx=14)
        info = tk.Frame(inner, bg=bg)
        info.pack(side="right", fill="both", expand=True)
        label(info, d["med_name"], 12, True, fg=theme.NAVY, bg=bg).pack(fill="x")
        meta = f"الجرعة: {fmt_num(d['dose_amount'])}" + (f"  •  {d['strength']}" if d.get("strength") else "")
        label(info, meta, 9, fg=theme.MUTED, bg=bg).pack(fill="x")
        extra = ""
        if d["state"] == "taken" and d.get("taken_at"):
            extra = f"اتأكدت الساعة {d['taken_at'][11:16]}"
        elif d.get("attempts"):
            extra = f"التذكير: محاولة {d['attempts']} من 3"
        if extra:
            label(info, extra, 9, fg=theme.MUTED, bg=bg).pack(fill="x")

        btn = ttk.Button(inner, text="Taken ✓", style="Taken.TButton")
        btn.pack(side="left", padx=(0, 4))
        if d["state"] in ("taken", "skipped") or d["log_id"] is None:
            btn.state(["disabled"])
        btn.config(command=lambda: self._on_taken_clicked(d, btn))
        chip(inner, STATE_TEXT[d["state"]], theme.STATUS_STYLE[d["state"]]).pack(side="left", padx=10)
        return outer

    def _fill_meds(self, meds):
        lst = self.meds_list
        lst.clear()
        if not meds:
            empty_state(lst.inner, "لسه ماتضافش أي دواء", "لما مقدم الرعاية يضيف أدويتك هتظهر هنا.").pack(fill="x")
        for m in meds:
            self._med_card(lst.inner, m).pack(fill="x", pady=(10, 0), padx=2)

    def _med_card(self, parent, med):
        outer, inner = card(parent)
        bg = theme.CARD
        top = row(inner, bg)
        top.pack(fill="x")
        names = tk.Frame(top, bg=bg)
        names.pack(side="right", fill="x", expand=True)
        label(names, med["med_name"], 12, True, fg=theme.NAVY, bg=bg).pack(fill="x")
        bits = [FORMS.get((med.get("dosage_form") or "").lower(), med.get("dosage_form")), med.get("strength")]
        bits = [b for b in bits if b]
        if bits:
            label(names, "  •  ".join(bits), 9, fg=theme.MUTED, bg=bg).pack(fill="x")
        total = float(med.get("total_quantity") or 0)
        remaining = float(med.get("remaining_quantity") or 0)
        low = total > 0 and remaining / total <= 0.2
        if low:
            chip(top, "مخزون قليل", ("#fdecea", theme.RED)).pack(side="left", padx=4)
        tag = _expiry_tag(med.get("expiry_date"))
        if tag:
            chip(top, *tag).pack(side="left", padx=4)
        progress(inner, remaining, total, low).pack(fill="x", pady=(8, 2))
        label(inner, f"المتبقي {fmt_num(remaining)} من {fmt_num(total)}", 9, fg=theme.MUTED, bg=bg).pack(fill="x")
        scheds = med.get("schedules", [])
        if scheds:
            chips = row(inner, bg)
            chips.pack(fill="x", pady=(6, 0))
            for s in scheds:
                t, p = fmt_time(parse_hm(s.get("scheduled_time", "")))
                active = s.get("is_active", 1)
                chip(chips, f"{t} {p} • {fmt_num(s['dose_amount'])}",
                     ("#e6f0f7", theme.TEAL) if active else ("#eef0f2", theme.MUTED)).pack(side="right", padx=(0, 6))
        else:
            label(inner, "مفيش مواعيد جرعات متسجلة للدواء ده", 9, fg=theme.MUTED, bg=bg).pack(fill="x")
        if med.get("notes"):
            label(inner, f"ملاحظات: {med['notes']}", 9, fg=theme.MUTED, bg=bg, wrap=800).pack(fill="x")
        return outer

    # ------------------------------------------------------------- Taken
    def _on_taken_clicked(self, dose, btn):
        t, p = fmt_time(dose["hm"])
        if not messagebox.askyesno("تأكيد الجرعة",
                                   f"تأكيد إنك خدت {dose['med_name']} (جرعة {fmt_num(dose['dose_amount'])}) ميعاد {t} {p}؟",
                                   parent=self):
            return
        btn.state(["disabled"])
        btn.config(text="جاري التسجيل…")
        self.status.config(text="جاري تسجيل الجرعة…")
        run_async(self.api.mark_taken, (dose["log_id"],), self._on_taken_done, self._on_taken_fail)

    def _on_taken_done(self, _res):
        self.status.config(text="تم تسجيل الجرعة ✓ والتذكيرات اتوقفت")
        self.refresh(quiet=True)

    def _on_taken_fail(self, exc):
        if self._is_expired(exc):
            return
        messagebox.showwarning("مقدرتش أسجّل الجرعة", self._msg(exc), parent=self)
        self.refresh(quiet=True)

    # -------------------------------------------------------- reminders
    def _check_reminders(self):
        """التذكيرات اللي السيرفر بعتها للحساب ده (من /me/notifications)."""
        if self._checking or self.api.token is None:
            return
        self._checking = True
        run_async(_fetch_unread_reminders, (self.api, self._session), self._on_reminders, self._on_reminder_error)

    def _on_reminders(self, res):
        self._checking = False
        session, items = res
        if session != self._session:
            return
        new = [n for n in items if n["notification_id"] not in self._shown_reminders]
        if not new:
            return
        latest = {reminder_key(n): n for n in new}  # آخر تذكير لكل جرعة بس
        lines = [reminder_line(n, with_patient=False) for n in list(latest.values())[:4]]
        self.alarm.show("تذكير بميعاد الدوا", lines,
                        footer="بعد ما تاخد الدوا اضغط Taken عشان التذكيرات تقف.",
                        action_text="افتح جرعات النهارده", on_action=lambda: self.tabs.select(0))
        ids = [n["notification_id"] for n in new]
        self._shown_reminders.update(ids)   # بنعلّمها مقروءة بس بعد ما ظهرت فعلاً
        run_async(_mark_read, (self.api, ids))
        self.refresh(quiet=True)

    def _on_reminder_error(self, exc):
        self._checking = False
        self._is_expired(exc)  # غير كده بنحاول تاني في الدورة الجاية

    # ------------------------------------------------------------ errors
    def _on_error(self, exc):
        """فشل التحميل/التحديث: رسالة في الشريط السفلي من غير popups متكررة."""
        self._busy = False
        self.refresh_btn.state(["!disabled"])
        if not self._is_expired(exc):
            self.status.config(text=f"⚠ {self._msg(exc)}")

    def _is_expired(self, exc) -> bool:
        if isinstance(exc, ApiError) and exc.status_code == 401:
            self.on_expired()
            return True
        return False

    @staticmethod
    def _msg(exc) -> str:
        return exc.message if isinstance(exc, ApiError) else f"خطأ غير متوقع: {exc}"


def _expiry_tag(text):
    try:
        days = (date.fromisoformat((text or "")[:10]) - date.today()).days
    except ValueError:
        return None
    if days < 0:
        return "منتهي الصلاحية", ("#fdecea", theme.RED)
    if days <= 30:
        return "قرب ينتهي", ("#fff4dd", theme.AMBER)
    return None


def _fetch_unread_reminders(api, session):
    """بتشتغل في thread: بتجيب التذكيرات اللي لسه ماتقرتش (من غير ما تعلّمها)."""
    data = api.notifications(only_unread=True)
    items = [n for n in data.get("notifications", []) if n.get("type") == "dose_reminder"]
    return session, list(reversed(items))


def _mark_read(api, ids):
    for i in ids:
        try:
            api.notification_read(i)
        except ApiError:
            pass
    return len(ids)

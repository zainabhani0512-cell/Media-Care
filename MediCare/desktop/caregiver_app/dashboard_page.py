"""لوحة مقدم الرعاية (Caregiver Dashboard) — Tkinter.

- الملخص اليومي: جرعات أي يوم وحالتها ومحاولات التذكير.
- الأدوية والمواعيد: إضافة / تعديل / حذف (مقدم الرعاية بس اللي يقدر).
- التنبيهات: الجرعات اللي ماتأكدتش بعد 3 تذكيرات، وزر "تم الاطلاع".
- آخر 7 أيام: نسبة الالتزام لكل يوم.
"""
from datetime import date, datetime, timedelta
import tkinter as tk
from tkinter import messagebox, ttk

from common import theme
from common.api_client import ApiClient, ApiError
from common.notifier import AlarmWindow, reminder_key, reminder_line
from common.widgets import (AR_DAYS, AR_MONTHS, FORMS, ScrollFrame, StatCard, card, chip, empty_state, fmt_num,
                            fmt_time, label, progress, row)
from common.workers import run_async
from caregiver_app.data import STATE_TEXT, age_from, day_stats, load_alerts, load_patient_view
from caregiver_app.dialogs import LinkAccountDialog, MedicineDialog, PatientDialog, ScheduleDialog
from patient_app.doses import parse_hm

AUTO_REFRESH_MS = 30_000
ALERT_POLL_MS = 15_000
GENDER = {"male": "ذكر", "female": "أنثى"}
STATE_BORDER = {"overdue": "#efb5ae", "missed": "#efb5ae", "taken": "#bfe3cf"}


def ar_date(d: date, with_year: bool = True) -> str:
    s = f"{AR_DAYS[d.weekday()]} {d.day} {AR_MONTHS[d.month - 1]}"
    return f"{s} {d.year}" if with_year else s


class CaregiverDashboard(tk.Frame):
    def __init__(self, parent, api: ApiClient, on_logout, on_expired):
        super().__init__(parent, bg=theme.BG)
        self.api, self.on_logout, self.on_expired = api, on_logout, on_expired
        self._gen = 0
        self._busy = False
        self._checking = False
        self._timers = []
        self._patients: list[dict] = []
        self._popped: set[int] = set()          # تنبيهات ظهرت كمنبه في الجلسة دي
        self._shown_reminders: set[int] = set()
        self._first_alerts = True
        self._day = date.today()
        self._alerts: list[dict] = []
        self.alarm = AlarmWindow(self.winfo_toplevel())
        self._build()

    # --------------------------------------------------------------- UI
    def _build(self):
        bar = tk.Frame(self, bg=theme.NAVY, height=58)
        bar.pack(fill="x")
        bar.pack_propagate(False)
        tk.Label(bar, text="MediCare", font=theme.font(16, True), fg="white", bg=theme.NAVY).pack(side="right", padx=(10, 20))
        tk.Label(bar, text="مقدم الرعاية", font=theme.font(10), fg="#9fd3dd", bg=theme.NAVY).pack(side="right")
        self.picker = ttk.Combobox(bar, state="readonly", width=24, justify="right")
        self.picker.pack(side="right", padx=(20, 8))
        self.picker.bind("<<ComboboxSelected>>", lambda e: self.refresh())
        ttk.Button(bar, text="+ مريض جديد", style="Ghost.TButton", command=self._add_patient).pack(side="right")
        ttk.Button(bar, text="خروج", style="Ghost.TButton", command=self.on_logout).pack(side="left", padx=(20, 6))
        self.refresh_btn = ttk.Button(bar, text="تحديث", style="Ghost.TButton", command=self.refresh)
        self.refresh_btn.pack(side="left", padx=6)
        self.user_label = tk.Label(bar, font=theme.font(10), fg="#dbe6f0", bg=theme.NAVY)
        self.user_label.pack(side="left", padx=10)

        body = tk.Frame(self, bg=theme.BG)
        body.pack(fill="both", expand=True, padx=26, pady=(12, 6))
        info_row = row(body)
        info_row.pack(fill="x")
        self.info = label(info_row, "", 10, fg=theme.MUTED, wrap=850)
        self.info.pack(side="right", fill="x", expand=True)
        self.link_btn = ttk.Button(info_row, text="ربط حساب المريض", style="Secondary.TButton", command=self._link_account)

        self.alert_banner = tk.Label(body, font=theme.font(10, True), fg="#8e2a1f", bg="#fdecea", anchor="e",
                                     justify="right", padx=12, pady=8, cursor="hand2")
        self.alert_banner.bind("<Button-1>", lambda e: self.tabs.select(2))

        cards = row(body)
        cards.pack(fill="x", pady=(10, 10))
        self.cards_row = cards
        self.s_total = StatCard(cards, "جرعات اليوم", theme.NAVY)
        self.s_taken = StatCard(cards, "اتأكدت", theme.GREEN)
        self.s_missed = StatCard(cards, "لم تُؤكد", theme.RED)
        self.s_adh = StatCard(cards, "الالتزام آخر 7 أيام", theme.TEAL)
        for i, c in enumerate((self.s_total, self.s_taken, self.s_missed, self.s_adh)):
            c.pack(side="right", fill="x", expand=True, padx=(0 if i == 0 else 10, 0))

        self.tabs = ttk.Notebook(body)
        self.tabs.pack(fill="both", expand=True)

        # تبويب 1: الملخص اليومي
        day_tab = tk.Frame(self.tabs, bg=theme.BG)
        nav = row(day_tab)
        nav.pack(fill="x", pady=(10, 0))
        self.day_title = label(nav, "", 12, True, fg=theme.NAVY)
        self.day_title.pack(side="right")
        ttk.Button(nav, text="النهارده", style="Secondary.TButton", command=lambda: self._set_day(date.today())).pack(side="left")
        ttk.Button(nav, text="اليوم اللي بعده", style="Small.TButton", command=lambda: self._shift_day(1)).pack(side="left", padx=6)
        self.date_entry = ttk.Entry(nav, width=12, justify="center")
        self.date_entry.pack(side="left")
        self.date_entry.bind("<Return>", self._date_typed)
        ttk.Button(nav, text="اليوم اللي قبله", style="Small.TButton", command=lambda: self._shift_day(-1)).pack(side="left", padx=6)
        self.doses_list = ScrollFrame(day_tab)
        self.doses_list.pack(fill="both", expand=True, pady=(6, 0))
        self.tabs.add(day_tab, text="الملخص اليومي")

        # تبويب 2: الأدوية والمواعيد
        med_tab = tk.Frame(self.tabs, bg=theme.BG)
        mh = row(med_tab)
        mh.pack(fill="x", pady=(10, 0))
        label(mh, "الأدوية ومواعيد الجرعات", 12, True, fg=theme.NAVY).pack(side="right")
        self.add_med_btn = ttk.Button(mh, text="+ إضافة دواء", style="Primary.TButton", command=self._add_medicine)
        self.add_med_btn.pack(side="left")
        self.meds_list = ScrollFrame(med_tab)
        self.meds_list.pack(fill="both", expand=True, pady=(6, 0))
        self.tabs.add(med_tab, text="الأدوية والمواعيد")

        # تبويب 3: التنبيهات
        al_tab = tk.Frame(self.tabs, bg=theme.BG)
        ah = row(al_tab)
        ah.pack(fill="x", pady=(10, 0))
        label(ah, "جرعات ماتأكدتش بعد 3 تذكيرات (كل المرضى)", 12, True, fg=theme.NAVY).pack(side="right")
        self.seen_all_btn = ttk.Button(ah, text="تعليم الكل كـ تم الاطلاع", style="Secondary.TButton", command=self._seen_all)
        self.seen_all_btn.pack(side="left")
        self.alerts_list = ScrollFrame(al_tab)
        self.alerts_list.pack(fill="both", expand=True, pady=(6, 0))
        self.tabs.add(al_tab, text="التنبيهات")

        # تبويب 4: آخر 7 أيام
        h_tab = tk.Frame(self.tabs, bg=theme.BG)
        label(h_tab, "الالتزام بالجرعات في آخر 7 أيام", 12, True, fg=theme.NAVY).pack(fill="x", pady=(10, 0))
        self.hist_list = ScrollFrame(h_tab)
        self.hist_list.pack(fill="both", expand=True, pady=(6, 0))
        self.tabs.add(h_tab, text="آخر 7 أيام")

        self.status = label(body, "", 9, fg=theme.MUTED)
        self.status.pack(fill="x", pady=(6, 0))

    # ----------------------------------------------------------------- flow
    def start(self):
        self.user_label.config(text=self.api.user["full_name"])
        self._popped.clear()
        self._shown_reminders.clear()
        self._first_alerts = True
        self._set_day(date.today(), load=False)
        self.status.config(text="جاري التحميل…")
        self._load_patients()
        self._poll_alarms()
        self._every(AUTO_REFRESH_MS, self._auto_refresh)
        self._every(ALERT_POLL_MS, self._poll_alarms)

    def stop(self):
        for t in self._timers:
            try:
                self.after_cancel(t)
            except tk.TclError:
                pass
        self._timers.clear()
        self._gen += 1
        self.alarm.close()

    def _every(self, ms, fn):
        def tick():
            fn()
            self._timers.append(self.after(ms, tick))
        self._timers.append(self.after(ms, tick))

    def _load_patients(self, select_id=None):
        self._select_after = select_id
        run_async(self.api.my_patients, (), self._on_patients, self._on_error)

    def _on_patients(self, patients):
        keep = self._select_after or self.patient_id
        self._patients = patients
        self.picker.config(values=[p["full_name"] for p in patients])
        if not patients:
            self.picker.set("")
            return self._show_no_patients()
        idx = next((i for i, p in enumerate(patients) if p["patient_id"] == keep), 0)
        self.picker.current(idx)
        self.refresh()

    def _show_no_patients(self):
        self.add_med_btn.state(["disabled"])
        self.link_btn.pack_forget()
        self.info.config(text="")
        self.status.config(text="")
        for lst in (self.doses_list, self.meds_list, self.hist_list):
            lst.clear()
            f = empty_state(lst.inner, "لسه مفيش مرضى", "ابدأ بإضافة مريض، وبعدها ضيف أدويته ومواعيد الجرعات.")
            ttk.Button(f, text="+ إضافة مريض", style="Primary.TButton", command=self._add_patient).pack(pady=12)
            f.pack(fill="x")

    @property
    def patient_id(self):
        i = self.picker.current()
        return self._patients[i]["patient_id"] if self._patients and 0 <= i < len(self._patients) else None

    def _auto_refresh(self):
        if not self._busy and self.patient_id is not None:
            self.refresh(quiet=True)

    def refresh(self, quiet: bool = False):
        pid = self.patient_id
        if pid is None:
            return
        self._gen += 1
        self._busy = True
        self.add_med_btn.state(["!disabled"])
        if not quiet:
            self.status.config(text="جاري التحديث…")
        self.refresh_btn.state(["disabled"])
        self._show_patient_info(pid)
        run_async(load_patient_view, (self.api, pid, self._day, self._gen), self._on_loaded, self._on_error)
        if not quiet:
            self._load_alerts()

    def _show_patient_info(self, pid):
        p = next((x for x in self._patients if x["patient_id"] == pid), None)
        if not p:
            return
        if p.get("patient_user_id"):
            self.link_btn.pack_forget()
        else:
            self.link_btn.pack(side="left")
        parts = []
        age = age_from(p.get("birth_date"))
        if age is not None:
            parts.append(f"{age} سنة")
        if p.get("gender") in GENDER:
            parts.append(GENDER[p["gender"]])
        if p.get("blood_type"):
            parts.append(f"فصيلة {p['blood_type']}")
        if p.get("chronic_conditions"):
            parts.append(f"أمراض مزمنة: {p['chronic_conditions']}")
        parts.append("حساب المريض مربوط ✓" if p.get("patient_user_id")
                     else "مفيش حساب مريض مربوط (التذكيرات بتوصلك إنت)")
        self.info.config(text=f"{p['full_name']}  —  " + "  •  ".join(parts))

    def _on_loaded(self, data):
        if data["gen"] != self._gen:
            return
        self._busy = False
        self.refresh_btn.state(["!disabled"])
        st = day_stats(data["doses"])
        self.s_total.set(st["total"])
        self.s_taken.set(st["taken"])
        self.s_missed.set(st["not_confirmed"])
        self.s_total.title.config(text="جرعات اليوم" if data["day"] == date.today() else "جرعات اليوم المختار")
        self.s_adh.set("—" if data["adherence"] is None else f"{data['adherence']:g}%")
        self._fill_doses(data["doses"])
        self._fill_meds(data["meds"])
        self._fill_history(data["history"])
        self.status.config(text=f"آخر تحديث: {datetime.now():%H:%M:%S}")

    # ---------------------------------------------------------- day view
    def _fill_doses(self, doses):
        lst = self.doses_list
        lst.clear()
        if not doses:
            empty_state(lst.inner, "مفيش جرعات في اليوم ده", "ضيف مواعيد للأدوية من تبويب «الأدوية والمواعيد».").pack(fill="x")
        for d in doses:
            outer, inner = card(lst.inner, border=STATE_BORDER.get(d["state"], theme.BORDER))
            outer.pack(fill="x", pady=(10, 0), padx=2)
            t, p = fmt_time(d["hm"])
            tcol = tk.Frame(inner, bg=theme.CARD, width=90)
            tcol.pack(side="right")
            tk.Label(tcol, text=t, font=theme.font(17, True), fg=theme.NAVY, bg=theme.CARD).pack()
            tk.Label(tcol, text=p, font=theme.font(9), fg=theme.MUTED, bg=theme.CARD).pack()
            tk.Frame(inner, bg=theme.BORDER, width=1).pack(side="right", fill="y", padx=14)
            info = tk.Frame(inner, bg=theme.CARD)
            info.pack(side="right", fill="x", expand=True)
            label(info, d["med_name"], 12, True, fg=theme.NAVY, bg=theme.CARD).pack(fill="x")
            meta = f"الجرعة: {fmt_num(d['dose_amount'])}" + (f"  •  {d['strength']}" if d.get("strength") else "")
            label(info, meta, 9, fg=theme.MUTED, bg=theme.CARD).pack(fill="x")
            if d["state"] == "taken" and d.get("taken_at"):
                label(info, f"اتأكدت الساعة {d['taken_at'][11:16]}", 9, fg=theme.MUTED, bg=theme.CARD).pack(fill="x")
            elif d.get("attempts"):
                extra = " — اتبعت تنبيه ليك" if d["attempts"] >= 3 else ""
                label(info, f"اتبعت {d['attempts']} من 3 تذكيرات{extra}", 9, fg=theme.MUTED, bg=theme.CARD).pack(fill="x")
            chip(inner, STATE_TEXT[d["state"]], theme.STATUS_STYLE[d["state"]]).pack(side="left")

    def _set_day(self, d: date, load: bool = True):
        self._day = d
        self.date_entry.delete(0, "end")
        self.date_entry.insert(0, d.isoformat())
        self.day_title.config(text=("النهارده — " if d == date.today() else "") + ar_date(d))
        if load:
            self.refresh()

    def _shift_day(self, n):
        self._set_day(self._day + timedelta(days=n))

    def _date_typed(self, _e=None):
        try:
            self._set_day(date.fromisoformat(self.date_entry.get().strip()))
        except ValueError:
            messagebox.showwarning("تاريخ غلط", "اكتب التاريخ بالشكل ده: 2026-12-11", parent=self)

    # -------------------------------------------------------- meds view
    def _fill_meds(self, meds):
        lst = self.meds_list
        lst.clear()
        if not meds:
            empty_state(lst.inner, "لسه مفيش أدوية للمريض ده", "اضغط «+ إضافة دواء» وبعدها ضيف مواعيد الجرعات.").pack(fill="x")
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
        ttk.Button(top, text="حذف", style="Danger.TButton", command=lambda: self._delete_medicine(med)).pack(side="left")
        ttk.Button(top, text="تعديل", style="Small.TButton", command=lambda: self._edit_medicine(med)).pack(side="left", padx=6)
        total = float(med.get("total_quantity") or 0)
        remaining = float(med.get("remaining_quantity") or 0)
        low = total > 0 and remaining / total <= 0.2
        if low:
            chip(top, "مخزون قليل", ("#fdecea", theme.RED)).pack(side="left", padx=4)
        exp = _expiry_tag(med.get("expiry_date"))
        if exp:
            chip(top, *exp).pack(side="left", padx=4)
        progress(inner, remaining, total, low).pack(fill="x", pady=(8, 2))
        stock = f"المتبقي {fmt_num(remaining)} من {fmt_num(total)}"
        if med.get("expiry_date"):
            stock += f"  •  الصلاحية {med['expiry_date'][:10]}"
        label(inner, stock, 9, fg=theme.MUTED, bg=bg).pack(fill="x")
        if med.get("notes"):
            label(inner, f"ملاحظات: {med['notes']}", 9, fg=theme.MUTED, bg=bg, wrap=800).pack(fill="x")

        head = row(inner, bg)
        head.pack(fill="x", pady=(10, 4))
        label(head, "المواعيد", 11, True, fg=theme.NAVY, bg=bg).pack(side="right")
        ttk.Button(head, text="+ إضافة موعد", style="Secondary.TButton",
                   command=lambda: self._add_schedule(med)).pack(side="left")
        scheds = med.get("schedules", [])
        if not scheds:
            label(inner, "مفيش مواعيد للدواء ده لسه — من غير موعد مفيش تذكيرات.", 9, fg=theme.MUTED, bg=bg).pack(fill="x")
        for s in scheds:
            self._sched_row(inner, med, s).pack(fill="x", pady=(4, 0))
        return outer

    def _sched_row(self, parent, med, s):
        active = bool(s.get("is_active", 1))
        bg = theme.SOFT if active else "#f0f1f3"
        f = tk.Frame(parent, bg=bg, highlightbackground=theme.BORDER, highlightthickness=1)
        t, p = fmt_time(parse_hm(s.get("scheduled_time", "")))
        tk.Label(f, text=f"{t} {p}", font=theme.font(11, True), fg=theme.NAVY, bg=bg).pack(side="right", padx=10, pady=6)
        details = f"جرعة {fmt_num(s['dose_amount'])}  •  يومياً  •  من {(s.get('start_date') or '—')[:10]}"
        if s.get("end_date"):
            details += f" لحد {s['end_date'][:10]}"
        tk.Label(f, text=details, font=theme.font(9), fg=theme.MUTED, bg=bg).pack(side="right")
        ttk.Button(f, text="حذف", style="Danger.TButton", command=lambda: self._delete_schedule(med, s)).pack(side="left", padx=(6, 4), pady=4)
        ttk.Button(f, text="إيقاف" if active else "تشغيل", style="Small.TButton",
                   command=lambda: self._toggle_schedule(s)).pack(side="left", padx=4)
        ttk.Button(f, text="تعديل", style="Small.TButton", command=lambda: self._edit_schedule(med, s)).pack(side="left", padx=4)
        chip(f, "شغال" if active else "متوقف",
             ("#e3f4ec", theme.GREEN) if active else ("#eef0f2", theme.MUTED)).pack(side="left", padx=8)
        return f

    # ----------------------------------------------------- history view
    def _fill_history(self, rows):
        lst = self.hist_list
        lst.clear()
        for r in reversed(rows):
            outer, inner = card(lst.inner, pady=8)
            outer.pack(fill="x", pady=(8, 0), padx=2)
            d = date.fromisoformat(r["day"])
            tk.Label(inner, text=("النهارده — " if d == date.today() else "") + ar_date(d, False), width=24,
                     font=theme.font(10, True), fg=theme.NAVY, bg=theme.CARD, anchor="e").pack(side="right")
            total, taken = r["total"], r["taken"]
            text = f"{taken} من {total} اتأكدت ({round(100 * taken / total)}%)" if total else "مفيش جرعات"
            tk.Label(inner, text=text, width=26, font=theme.font(9), fg=theme.MUTED, bg=theme.CARD, anchor="w").pack(side="left")
            progress(inner, taken, max(total, 1), total > 0 and taken / total < 0.6).pack(side="right", fill="x",
                                                                                          expand=True, padx=12)
        label(lst.inner, "«اتأكدت» = المريض ضغط Taken. الجرعة اللي ماتأكدتش مش معناها أكيد إنه ماخدهاش، "
                         "معناها إنه ماسجلهاش.", 9, fg=theme.MUTED, wrap=850).pack(fill="x", pady=10)

    # --------------------------------------------------------------- alerts
    def _poll_alarms(self):
        self._load_alerts()
        if self._checking or self.api.token is None:
            return
        self._checking = True
        run_async(_fetch_unread_reminders, (self.api,), self._on_reminders, self._on_reminder_error)

    def _load_alerts(self):
        run_async(load_alerts, (self.api, self._gen), self._on_alerts, self._on_alert_error)

    def _on_alerts(self, data):
        alerts, unseen = data["alerts"], data["unseen"]
        self._alerts = alerts
        self.tabs.tab(2, text=f"التنبيهات ({unseen})" if unseen else "التنبيهات")
        if unseen:
            self.alert_banner.config(text=f"⚠  عندك {unseen} تنبيه جديد: جرعات ماتأكدتش بعد 3 تذكيرات — اضغط للتفاصيل")
            self.alert_banner.pack(fill="x", pady=(8, 0), before=self.cards_row)
        else:
            self.alert_banner.pack_forget()
        self.seen_all_btn.state(["!disabled"] if unseen else ["disabled"])

        lst = self.alerts_list
        lst.clear()
        if not alerts:
            empty_state(lst.inner, "مفيش تنبيهات", "لما جرعة ماتتأكدش بعد 3 تذكيرات هيظهر هنا تنبيه.").pack(fill="x")
        for a in alerts:
            self._alert_card(lst.inner, a).pack(fill="x", pady=(10, 0), padx=2)

        new = [a for a in alerts if not a["is_seen"] and a["alert_id"] not in self._popped]
        self._popped.update(a["alert_id"] for a in alerts)
        if new and not self._first_alerts:
            lines = [f"{a.get('patient_name')}: {a.get('med_name')} — ميعاد {(a.get('scheduled_datetime') or '')[11:16]}"
                     for a in new[:5]]
            self.alarm.show("تنبيه: جرعة ماتأكدتش", lines, footer="المريض ماضغطش Taken بعد 3 تذكيرات.", urgent=True,
                            action_text="عرض التنبيهات", on_action=lambda: self.tabs.select(2))
            if self.patient_id is not None:
                self.refresh(quiet=True)
        self._first_alerts = False

    def _alert_card(self, parent, a):
        seen = bool(a.get("is_seen"))
        outer, inner = card(parent, border=theme.BORDER if seen else "#efb5ae", bg="#fafbfc" if seen else theme.CARD)
        bg = outer.cget("bg")
        info = tk.Frame(inner, bg=bg)
        info.pack(side="right", fill="x", expand=True)
        label(info, f"{a.get('med_name') or 'دواء'} — {a.get('patient_name') or ''}", 11, True, fg=theme.NAVY, bg=bg).pack(fill="x")
        label(info, a.get("message", ""), 9, fg=theme.MUTED, bg=bg, wrap=700).pack(fill="x")
        when = a.get("scheduled_datetime") or a.get("created_at") or ""
        label(info, f"ميعاد الجرعة: {when[:16]}  •  التنبيه اتبعت: {(a.get('created_at') or '')[:16]}", 9,
              fg=theme.MUTED, bg=bg).pack(fill="x")
        if seen:
            chip(inner, "تم الاطلاع", ("#eef0f2", theme.MUTED)).pack(side="left")
        else:
            ttk.Button(inner, text="تم الاطلاع ✓", style="Primary.TButton",
                       command=lambda: self._mark_seen(a["alert_id"])).pack(side="left")
        if a.get("dose_status") == "taken":
            chip(inner, "اتأكدت بعدين", theme.STATUS_STYLE["taken"]).pack(side="left", padx=8)
        return outer

    def _on_alert_error(self, exc):
        self._is_expired(exc)

    def _mark_seen(self, alert_id):
        run_async(self.api.alert_seen, (alert_id,), self._on_seen_done, self._on_action_fail)

    def _seen_all(self):
        ids = [a["alert_id"] for a in self._alerts if not a["is_seen"]]
        self.seen_all_btn.state(["disabled"])
        run_async(_mark_all_seen, (self.api, ids), self._on_seen_done, self._on_action_fail)

    def _on_seen_done(self, _res):
        self._load_alerts()

    def _on_reminders(self, items):
        """تذكيرات الجرعات للمرضى اللي مالهمش حساب مربوط بتيجي لمقدم الرعاية (هو اللي بيدّي الدوا)."""
        self._checking = False
        new = [n for n in items if n["notification_id"] not in self._shown_reminders]
        if not new:
            return
        latest = {reminder_key(n): n for n in new}
        lines = [reminder_line(n) for n in list(latest.values())[:4]]
        self.alarm.show("تذكير بميعاد دوا", lines,
                        footer="المريض ده مالوش حساب مربوط، فالتذكير بيوصلك إنت. اربط حسابه من «ربط حساب المريض» "
                               "عشان التذكيرات توصله هو ويأكد بنفسه.")
        ids = [n["notification_id"] for n in new]
        self._shown_reminders.update(ids)
        run_async(_mark_read, (self.api, ids))

    def _on_reminder_error(self, exc):
        self._checking = False
        self._is_expired(exc)

    # ---------------------------------------------------------- CRUD actions
    def _run(self, fn, args, ok_text: str, reload_patients=False):
        self.status.config(text="جاري الحفظ…")
        self._ok_text, self._reload_patients = ok_text, reload_patients
        run_async(fn, args, self._on_action_ok, self._on_action_fail)

    def _on_action_ok(self, res):
        self.status.config(text=self._ok_text)
        if self._reload_patients:
            self._load_patients(select_id=(res or {}).get("patient_id"))
        else:
            self.refresh(quiet=True)

    def _on_action_fail(self, exc):
        if self._is_expired(exc):
            return
        self.status.config(text="")
        messagebox.showwarning("العملية ماتمتش", self._msg(exc), parent=self)
        self.refresh(quiet=True)
        self._load_alerts()

    def _confirm(self, title: str, text: str) -> bool:
        return messagebox.askyesno(title, text, icon="warning", parent=self)

    def _add_patient(self):
        data = PatientDialog(self).ask()
        if data:
            self._run(self.api.add_patient, (data,), "تم إضافة المريض ✓", reload_patients=True)

    def _link_account(self):
        p = next((x for x in self._patients if x["patient_id"] == self.patient_id), None)
        if not p:
            return
        data = LinkAccountDialog(self, p["full_name"]).ask()
        if data:
            self._run(self.api.link_account, (p["patient_id"], data["patient_email"]),
                      "تم ربط حساب المريض ✓ — التذكيرات هتوصله دلوقتي", reload_patients=True)

    def _add_medicine(self):
        if self.patient_id is None:
            return
        data = MedicineDialog(self).ask()
        if data:
            self._run(self.api.add_medicine, ({**data, "patient_id": self.patient_id},),
                      "تم إضافة الدواء ✓ — ضيف له مواعيد الجرعات")

    def _edit_medicine(self, med):
        data = MedicineDialog(self, med).ask()
        if data:
            self._run(self.api.update_medicine, (med["med_id"], {**data, "patient_id": med["patient_id"]}),
                      "تم تعديل الدواء ✓")

    def _delete_medicine(self, med):
        n = len(med.get("schedules", []))
        if self._confirm("حذف دواء", f"هتحذف «{med['med_name']}»" + (f" و{n} موعد" if n else "")
                         + " وكل سجل الجرعات بتاعه. متأكد؟"):
            self._run(self.api.delete_medicine, (med["med_id"],), "تم حذف الدواء")

    def _add_schedule(self, med):
        data = ScheduleDialog(self, med["med_name"]).ask()
        if data:
            self._run(self.api.add_schedule, ({**data, "med_id": med["med_id"]},), "تم إضافة الموعد ✓")

    def _edit_schedule(self, med, s):
        data = ScheduleDialog(self, med["med_name"], s).ask()
        if data:
            self._run(self.api.update_schedule, (s["schedule_id"], data), "تم تعديل الموعد ✓")

    def _toggle_schedule(self, s):
        new = 0 if s.get("is_active", 1) else 1
        self._run(self.api.update_schedule, (s["schedule_id"], {"is_active": new}),
                  "الموعد اتوقف — التذكيرات بتاعته وقفت" if new == 0 else "الموعد اشتغل تاني ✓")

    def _delete_schedule(self, med, s):
        t, p = fmt_time(parse_hm(s.get("scheduled_time", "")))
        if self._confirm("حذف موعد", f"هتحذف موعد {med['med_name']} الساعة {t} {p} وسجل جرعاته. "
                                     "لو عايز توقفه بس وتحتفظ بالسجل استخدم «إيقاف». متأكد؟"):
            self._run(self.api.delete_schedule, (s["schedule_id"],), "تم حذف الموعد")

    # --------------------------------------------------------------- errors
    def _on_error(self, exc):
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


def _fetch_unread_reminders(api):
    data = api.notifications(only_unread=True)
    return list(reversed([n for n in data.get("notifications", []) if n.get("type") == "dose_reminder"]))


def _mark_read(api, ids):
    for i in ids:
        try:
            api.notification_read(i)
        except ApiError:
            pass
    return len(ids)


def _mark_all_seen(api, ids):
    for i in ids:
        api.alert_seen(i)
    return len(ids)

"""شاشة تسجيل الدخول وإنشاء حساب — مشتركة بين تطبيق المريض وتطبيق مقدم الرعاية (Tkinter).
كل تطبيق بيحدد النصوص ونوع الحساب (role): تطبيق المريض بيعمل حسابات مريض بس،
وتطبيق مقدم الرعاية بيعمل حسابات مقدم رعاية بس."""
import re
import tkinter as tk
from tkinter import ttk

from . import theme
from .api_client import ApiClient, ApiError
from .widgets import label
from .workers import run_async

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ROLE_NAMES = {"patient": "مريض", "caregiver": "مقدم رعاية"}


class LoginPage(tk.Frame):
    def __init__(self, parent, api: ApiClient, settings, on_logged_in, *, expected_role: str = "patient",
                 subtitle: str = "سجّل دخولك عشان تتابع جرعات اليوم",
                 side_text: str = "تابع أدويتك وماتفوّتش جرعة.\nتذكير في الميعاد، وتأكيد بضغطة واحدة."):
        super().__init__(parent, bg=theme.CARD)
        self.api, self.settings, self.on_logged_in = api, settings, on_logged_in
        self.expected_role = expected_role
        self.mode = "login"
        self._build(subtitle, side_text)
        self.set_mode("login")

    # --------------------------------------------------------------- UI
    def _build(self, subtitle, side_text):
        # اللوحة الجانبية (شمال)
        side = tk.Frame(self, bg=theme.NAVY, width=380)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        inner = tk.Frame(side, bg=theme.NAVY)
        inner.place(relx=0.5, rely=0.5, anchor="center")
        tk.Label(inner, text="+", font=theme.font(26, True), fg="white", bg=theme.TEAL, width=3).pack(anchor="e")
        tk.Label(inner, text="MediCare", font=theme.font(24, True), fg="white", bg=theme.NAVY).pack(anchor="e", pady=(16, 4))
        tk.Label(inner, text=side_text, font=theme.font(11), fg="#c9d6e3", bg=theme.NAVY, justify="right").pack(anchor="e")

        # الفورم (يمين)
        wrap = tk.Frame(self, bg=theme.CARD)
        wrap.pack(side="right", fill="both", expand=True)
        self.box = tk.Frame(wrap, bg=theme.CARD, width=380)
        self.box.place(relx=0.5, rely=0.5, anchor="center")

        self.login_form = tk.Frame(self.box, bg=theme.CARD)
        label(self.login_form, "أهلاً بيك", 20, True, fg=theme.NAVY).pack(fill="x")
        label(self.login_form, subtitle, 10, fg=theme.MUTED, wrap=360).pack(fill="x", pady=(0, 14))
        self.email = self._field(self.login_form, "البريد الإلكتروني", ltr=True)
        self.email.insert(0, self.settings.get("email", ""))
        self.password = self._field(self.login_form, "كلمة المرور", ltr=True, secret=True)
        self.email.bind("<Return>", lambda e: self.password.focus_set())
        self.password.bind("<Return>", lambda e: self.submit())

        self.register_form = tk.Frame(self.box, bg=theme.CARD)
        label(self.register_form, "إنشاء حساب جديد", 20, True, fg=theme.NAVY).pack(fill="x")
        label(self.register_form, f"الحساب هيتعمل كحساب {ROLE_NAMES[self.expected_role]}.", 10,
              fg=theme.MUTED).pack(fill="x", pady=(0, 8))
        self.r_name = self._field(self.register_form, "الاسم بالكامل *")
        self.r_email = self._field(self.register_form, "البريد الإلكتروني *", ltr=True)
        self.r_phone = self._field(self.register_form, "رقم الموبايل (اختياري)", ltr=True)
        self.r_pass = self._field(self.register_form, "كلمة المرور * (4 حروف على الأقل)", ltr=True, secret=True)
        self.r_pass2 = self._field(self.register_form, "تأكيد كلمة المرور *", ltr=True, secret=True)
        chain = [self.r_name, self.r_email, self.r_phone, self.r_pass, self.r_pass2]
        for a, b in zip(chain, chain[1:]):
            a.bind("<Return>", lambda e, b=b: b.focus_set())
        self.r_pass2.bind("<Return>", lambda e: self.submit())
        hint = ("بعد ما تعمل الحساب، ادّي الإيميل ده لمقدم الرعاية عشان يربطه بملفك ويضيف أدويتك."
                if self.expected_role == "patient" else "بعد ما تعمل الحساب، تقدر تضيف المرضى وأدويتهم من جوه التطبيق.")
        label(self.register_form, hint, 9, fg=theme.MUTED, wrap=360).pack(fill="x", pady=(6, 0))

        self.bottom = tk.Frame(self.box, bg=theme.CARD)
        self.error = tk.Label(self.bottom, text="", font=theme.font(9), fg=theme.RED, bg="#fdecea", anchor="e",
                              justify="right", wraplength=360, padx=10, pady=6)
        self.button = ttk.Button(self.bottom, style="Primary.TButton", command=self.submit)
        self.button.pack(fill="x", pady=(10, 4))
        self.switch = ttk.Button(self.bottom, style="Link.TButton", command=self._toggle_mode)
        self.switch.pack()
        ttk.Button(self.bottom, text="إعدادات الاتصال بالسيرفر", style="Link.TButton",
                   command=self._toggle_server).pack(anchor="e", pady=(6, 0))
        self.server_box = tk.Frame(self.bottom, bg=theme.CARD)
        label(self.server_box, "عنوان السيرفر", 9, fg=theme.MUTED).pack(fill="x")
        self.server = ttk.Entry(self.server_box, width=42, justify="left")
        self.server.insert(0, self.api.base_url)
        self.server.pack(fill="x")

    def _field(self, parent, text, ltr=False, secret=False):
        label(parent, text, 9, fg=theme.MUTED).pack(fill="x", pady=(6, 2))
        e = ttk.Entry(parent, width=42, justify="left" if ltr else "right", show="•" if secret else "")
        e.pack(fill="x", ipady=3)
        return e

    def _toggle_server(self):
        if self.server_box.winfo_ismapped():
            self.server_box.pack_forget()
        else:
            self.server_box.pack(fill="x", pady=(4, 0))

    # ----------------------------------------------------------- logic
    def _toggle_mode(self):
        self.set_mode("login" if self.mode == "register" else "register")

    def set_mode(self, mode: str):
        self.mode = "register" if mode == "register" else "login"
        for f in (self.login_form, self.register_form, self.bottom):
            f.pack_forget()
        (self.register_form if self.mode == "register" else self.login_form).pack(fill="x")
        self.bottom.pack(fill="x")
        self.show_error("")
        self._idle()
        if self.mode == "register":
            self.switch.config(text="عندك حساب؟ سجّل دخولك")
            self.r_name.focus_set()
        else:
            self.switch.config(text="معندكش حساب؟ إنشاء حساب جديد")
            (self.password if self.email.get() else self.email).focus_set()

    def _idle(self):
        self.button.state(["!disabled"])
        self.switch.state(["!disabled"])
        self.button.config(text="إنشاء الحساب" if self.mode == "register" else "تسجيل الدخول")

    def _busy(self, text):
        self.button.state(["disabled"])
        self.switch.state(["disabled"])
        self.button.config(text=text)

    def show_error(self, text: str):
        self.error.config(text=text)
        if text:
            self.error.pack(fill="x", pady=(10, 0), before=self.button)
        else:
            self.error.pack_forget()

    def reset(self, message: str = ""):
        """بترجع لشاشة الدخول (بعد الخروج أو انتهاء الجلسة)."""
        for e in (self.password, self.r_pass, self.r_pass2):
            e.delete(0, "end")
        self.set_mode("login")
        self.show_error(message)

    def _apply_server(self):
        self.api.base_url = self.server.get().strip().rstrip("/") or self.api.base_url

    def submit(self):
        if self.button.instate(["disabled"]):
            return
        if self.mode == "register":
            return self._submit_register()
        email, pw = self.email.get().strip(), self.password.get()
        if not email or not pw:
            return self.show_error("اكتب البريد الإلكتروني وكلمة المرور.")
        self.show_error("")
        self._apply_server()
        self._busy("جاري الدخول…")
        run_async(self.api.login, (email, pw), self._on_ok, self._on_fail)

    def validate_register(self) -> str:
        name, email = self.r_name.get().strip(), self.r_email.get().strip()
        if not name:
            return "اكتب الاسم."
        if not EMAIL_RE.match(email):
            return "الإيميل مش مكتوب صح (مثال: name@example.com)."
        phone = self.r_phone.get().strip()
        if phone and not re.fullmatch(r"\+?[0-9 ]{7,15}", phone):
            return "رقم الموبايل مش مكتوب صح."
        if len(self.r_pass.get()) < 4:
            return "كلمة المرور لازم تكون 4 حروف أو أرقام على الأقل."
        if self.r_pass.get() != self.r_pass2.get():
            return "كلمتين المرور مش زي بعض."
        return ""

    def _submit_register(self):
        msg = self.validate_register()
        if msg:
            return self.show_error(msg)
        self.show_error("")
        self._apply_server()
        self._busy("جاري إنشاء الحساب…")
        data = {"full_name": self.r_name.get().strip(), "email": self.r_email.get().strip(),
                "password": self.r_pass.get(), "phone": self.r_phone.get().strip() or None,
                "role": self.expected_role}
        run_async(_register_and_login, (self.api, data), self._on_registered, self._on_fail)

    def _on_registered(self, user):
        self.email.delete(0, "end")
        self.email.insert(0, user.get("email", ""))
        for e in (self.r_name, self.r_email, self.r_phone):
            e.delete(0, "end")
        self._on_ok(user)

    def _on_ok(self, user):
        if user.get("role") != self.expected_role:
            run_async(self.api.logout, ())
            got = ROLE_NAMES.get(user.get("role"), user.get("role"))
            want = ROLE_NAMES[self.expected_role]
            return self.reset(f"الحساب ده حساب {got}. التطبيق ده لحسابات {want} بس — استخدم التطبيق التاني.")
        self.settings.set("email", self.email.get().strip() or user.get("email", ""))
        self.settings.set("server", self.api.base_url)
        self.reset()
        self.on_logged_in()

    def _on_fail(self, exc):
        msg = exc.message if isinstance(exc, ApiError) else f"حصل خطأ غير متوقع: {exc}"
        self._idle()
        if self.mode == "login":
            self.password.delete(0, "end")
        self.show_error(msg)


def _register_and_login(api: ApiClient, data: dict) -> dict:
    """بتشتغل في thread: إنشاء الحساب وبعده تسجيل الدخول على طول."""
    api.register(data)
    return api.login(data["email"], data["password"])

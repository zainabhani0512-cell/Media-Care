"""طبقة الاتصال بالـ Backend (Flask) الخاص بالمشروع.

كل دوال الواجهة بتكلم السيرفر من هنا بس، فلو اسم endpoint اتغير
عند فريق الـ Backend نعدله في مكان واحد.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Optional

import requests

DEFAULT_BASE_URL = "http://127.0.0.1:8000"

# رسايل السيرفر (إنجليزي) ← اللي بيظهر للمستخدم
ERRORS_AR = {
    "Invalid email or password": "الإيميل أو كلمة المرور غلط.",
    "Email already registered": "الإيميل ده متسجل قبل كده. سجّل دخول بيه، أو استخدم إيميل تاني.",
    "Invalid email address": "الإيميل مش مكتوب صح.",
    "Password must be at least 4 characters": "كلمة المرور لازم تكون 4 حروف أو أرقام على الأقل.",
    "Full name is required": "اكتب الاسم.",
    "patient_email must belong to a registered patient account":
        "مفيش حساب مريض بالإيميل ده. لازم المريض يعمل حساب الأول من تطبيق المريض.",
    "Only the patient's caregiver can add, edit or delete medicines and schedules":
        "مقدم الرعاية صاحب ملف المريض بس اللي يقدر يضيف أو يعدّل أو يحذف.",
    "Target user is not a caregiver": "الحساب ده مش حساب مقدم رعاية.",
    "Invalid or expired token": "انتهت الجلسة، سجّل دخولك تاني.",
    "Missing Authorization header": "لازم تسجل دخول الأول.",
}
TIMEOUT = 8  # ثواني


class ApiError(Exception):
    """خطأ راجع من السيرفر أو من الاتصال نفسه."""

    def __init__(self, message: str, status_code: Optional[int] = None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class ApiClient:
    def __init__(self, base_url: str = DEFAULT_BASE_URL):
        self.base_url = base_url.rstrip("/")
        self.token: Optional[str] = None
        self.user: Optional[dict] = None
        self._http = requests.Session()

    # ---------------------------------------------------------------- core
    @property
    def user_id(self) -> int:
        return int(self.user["user_id"])

    def _request(self, method: str, path: str, *, params=None, json=None) -> Any:
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        try:
            resp = self._http.request(
                method,
                f"{self.base_url}{path}",
                params=params,
                json=json,
                headers=headers,
                timeout=TIMEOUT,
            )
        except requests.exceptions.ConnectionError:
            raise ApiError("مش قادر أوصل للسيرفر. اتأكد إنه شغال وإن العنوان صح.")
        except requests.exceptions.Timeout:
            raise ApiError("السيرفر اتأخر في الرد. جرّب تاني.")
        except requests.exceptions.RequestException as e:
            raise ApiError(f"مشكلة في الاتصال: {e}")

        if resp.status_code >= 400:
            raise ApiError(self._error_text(resp), resp.status_code)
        try:
            return resp.json()
        except ValueError:
            raise ApiError("السيرفر رجّع رد مش مفهوم.", resp.status_code)

    @staticmethod
    def _error_text(resp: requests.Response) -> str:
        try:
            detail = resp.json().get("detail")
        except Exception:
            detail = None
        if isinstance(detail, list):  # أخطاء التحقق بتاعة pydantic
            detail = "بيانات غير صحيحة"
        detail = str(detail or f"خطأ من السيرفر ({resp.status_code})")
        return ERRORS_AR.get(detail, detail)

    def _rid(self) -> dict:
        # الـ Backend بتاعنا بياخد requester_id في الـ query string
        return {"requester_id": self.user_id}

    # ---------------------------------------------------------------- auth
    def login(self, email: str, password: str) -> dict:
        data = self._request("POST", "/login", json={"email": email, "password": password})
        self.token = data["access_token"]
        self.user = data["user"]
        return self.user

    def register(self, data: dict) -> dict:
        """data: full_name, email, password, phone (اختياري), role"""
        return self._request("POST", "/register", json=data)

    def revoke(self, token: str) -> None:
        """إلغاء token معيّن على السيرفر (بيتنادى في الخلفية وقت الخروج)."""
        try:
            self._http.post(f"{self.base_url}/logout", headers={"Authorization": f"Bearer {token}"}, timeout=TIMEOUT)
        except requests.exceptions.RequestException:
            pass

    def logout(self) -> None:
        try:
            self._request("POST", "/logout")
        except ApiError:
            pass
        self.token = None
        self.user = None

    # ------------------------------------------------------------ patients
    def my_patients(self) -> list[dict]:
        """ملفات المرضى اللي الحساب ده يقدر يشوفها."""
        try:
            return self._request("GET", "/me/patients")["patients"]
        except ApiError as e:
            if e.status_code != 404:  # 404 = الـ endpoint لسه متضافش في السيرفر
                raise
        # بديل شغال مع الـ Backend الحالي (لحسابات مقدم الرعاية بس)
        try:
            return self._request("GET", f"/caregivers/{self.user_id}/patients")["patients"]
        except ApiError as e:
            if e.status_code == 403:
                return []
            raise

    # -------------------------------------------------- medicines / doses
    def schedule(self, patient_id: int) -> list[dict]:
        data = self._request("GET", f"/patients/{patient_id}/schedule", params=self._rid())
        return data["medicines"]

    def daily_summary(self, patient_id: int, day: Optional[str] = None) -> Optional[dict]:
        """ملخص اليوم. بيرجع None لو الـ endpoint مش موجود في السيرفر."""
        params = {**self._rid(), "target_date": day or date.today().isoformat()}
        try:
            return self._request("GET", f"/patients/{patient_id}/daily-summary", params=params)
        except ApiError as e:
            if e.status_code == 404 and "Not Found" in e.message:
                return None
            raise

    def log_status(self, log_id: int) -> dict:
        return self._request("GET", f"/reminders/logs/{log_id}/status", params=self._rid())

    def mark_taken(self, log_id: int, notes: Optional[str] = None) -> dict:
        return self._request(
            "POST", "/doses/taken", params=self._rid(), json={"log_id": log_id, "notes": notes}
        )

    # ----------------------------------------------------- notifications
    def notifications(self, only_unread: bool = True) -> dict:
        return self._request("GET", "/me/notifications", params={"only_unread": only_unread})

    def notification_read(self, notification_id: int) -> dict:
        return self._request("POST", f"/notifications/{notification_id}/read")

    # ========================================================= caregiver
    def add_patient(self, data: dict) -> dict:
        return self._request("POST", "/link-patient", json={**data, "caregiver_user_id": self.user_id})

    def add_medicine(self, data: dict) -> dict:
        return self._request("POST", "/medicines", params=self._rid(), json=data)

    def update_medicine(self, med_id: int, data: dict) -> dict:
        return self._request("PUT", f"/medicines/{med_id}", params=self._rid(), json=data)

    def delete_medicine(self, med_id: int) -> dict:
        return self._request("DELETE", f"/medicines/{med_id}", params=self._rid())

    def add_schedule(self, data: dict) -> dict:
        return self._request("POST", "/schedules", params=self._rid(), json=data)

    def update_schedule(self, schedule_id: int, data: dict) -> dict:
        return self._request("PUT", f"/schedules/{schedule_id}", params=self._rid(), json=data)

    def delete_schedule(self, schedule_id: int) -> dict:
        return self._request("DELETE", f"/schedules/{schedule_id}", params=self._rid())

    def alerts(self, only_unseen: bool = False) -> dict:
        return self._request("GET", f"/caregivers/{self.user_id}/alerts",
                             params={**self._rid(), "only_unseen": only_unseen})

    def alert_seen(self, alert_id: int) -> dict:
        return self._request("POST", f"/alerts/{alert_id}/seen", params=self._rid())

    def history(self, patient_id: int, days: int = 7) -> dict:
        return self._request("GET", f"/patients/{patient_id}/history", params={**self._rid(), "days": days})

    def link_account(self, patient_id: int, patient_email: str) -> dict:
        return self._request("POST", f"/patients/{patient_id}/link-account", params=self._rid(),
                             json={"patient_email": patient_email})

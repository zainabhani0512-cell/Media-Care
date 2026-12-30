"""اختبار التحقق من بيانات «إنشاء حساب جديد» (من غير سيرفر). محتاج شاشة (بيتخطى لوحده لو مفيش)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

tk = pytest.importorskip("tkinter")

from common.api_client import ApiClient  # noqa: E402
from common.login_page import LoginPage  # noqa: E402


class FakeSettings:
    def get(self, key, default=""):
        return default

    def set(self, key, value):
        pass


@pytest.fixture(scope="module")
def root():
    try:
        r = tk.Tk()
    except tk.TclError:
        pytest.skip("مفيش شاشة (display)")
    r.withdraw()
    yield r
    r.destroy()


def make(root, role):
    p = LoginPage(root, ApiClient(), FakeSettings(), lambda: None, expected_role=role)
    p.set_mode("register")
    return p


def fill(p, name="سارة", email="s@x.com", phone="", pw="1234", pw2="1234"):
    for e, v in ((p.r_name, name), (p.r_email, email), (p.r_phone, phone), (p.r_pass, pw), (p.r_pass2, pw2)):
        e.delete(0, "end")
        e.insert(0, v)
    return p.validate_register()


def test_valid(root):
    assert fill(make(root, "patient")) == ""
    assert fill(make(root, "caregiver"), phone="01012345678") == ""


def test_invalid_inputs(root):
    p = make(root, "patient")
    assert fill(p, name="") != ""
    assert fill(p, email="sara") != ""
    assert fill(p, phone="abc") != ""
    assert fill(p, pw="12", pw2="12") != ""
    assert fill(p, pw2="9999") == "كلمتين المرور مش زي بعض."


def test_switch_modes(root):
    p = make(root, "caregiver")
    assert p.mode == "register" and p.button.cget("text") == "إنشاء الحساب"
    p.set_mode("login")
    assert p.mode == "login" and p.button.cget("text") == "تسجيل الدخول"

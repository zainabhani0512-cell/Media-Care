"""اختبارات الـ Backend.  التشغيل من داخل مجلد medicare_auth_fixed:
    py -m pytest -q
كل اختبار بيشتغل على داتابيز جديدة فاضية في مجلد مؤقت (مش بيلمس database.db بتاعكم)."""
import os
import sys
from datetime import date

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


TOKENS: dict = {}  # user_id -> token


class AuthClient:
    """بيضيف الـ token بتاع المستخدم لوحده لما الطلب فيه requester_id
    (زي ما التطبيقات بتعمل)، عشان الاختبارات تفضل مقروءة."""

    def __init__(self, c):
        self.c = c

    def __getattr__(self, method):
        fn = getattr(self.c, method)

        def call(url, **kw):
            rid = (kw.get("params") or {}).get("requester_id")
            if rid in TOKENS and "headers" not in kw:
                kw["headers"] = {"Authorization": f"Bearer {TOKENS[rid]}"}
            return fn(url, **kw)
        return call


class _Resp:
    """رد بنفس شكل requests: status_code و json()."""

    def __init__(self, r):
        self.status_code = r.status_code
        self._data = r.get_json(silent=True)

    def json(self):
        return self._data


class FlaskClient:
    """غلاف بسيط حوالين test_client بتاع Flask بنفس طريقة الاستدعاء اللي الواجهات بتستخدمها."""

    def __init__(self, tc):
        self.tc = tc

    def _call(self, method, url, params=None, json=None, headers=None):
        return _Resp(getattr(self.tc, method)(url, query_string=params, json=json, headers=headers))

    def get(self, url, **kw):
        return self._call("get", url, **kw)

    def post(self, url, **kw):
        return self._call("post", url, **kw)

    def put(self, url, **kw):
        return self._call("put", url, **kw)

    def delete(self, url, **kw):
        return self._call("delete", url, **kw)


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # database.db هتتعمل في المجلد المؤقت
    import main
    main.init_app(start_background=False)
    TOKENS.clear()
    yield AuthClient(FlaskClient(main.app.test_client()))


def register_login(c, name, email, role):
    c.post("/register", json={"full_name": name, "email": email, "password": "1234", "role": role})
    r = c.post("/login", json={"email": email, "password": "1234"})
    assert r.status_code == 200
    uid, tok = r.json()["user"]["user_id"], r.json()["access_token"]
    TOKENS[uid] = tok
    return uid, tok


def H(tok):
    return {"Authorization": f"Bearer {tok}"}


@pytest.fixture()
def setup(client):
    """مقدم رعاية + مريض مربوط + مقدم رعاية غريب + دوا وموعد."""
    cg, cg_tok = register_login(client, "Ahmed", "cg@x.com", "caregiver")
    pu, pu_tok = register_login(client, "Mona", "p@x.com", "patient")
    other, _ = register_login(client, "Other", "o@x.com", "caregiver")
    pid = client.post("/link-patient", headers=H(cg_tok),
                      json={"full_name": "Mona M", "patient_email": "p@x.com"}).json()["patient_id"]
    med = client.post("/medicines", params={"requester_id": cg},
                      json={"patient_id": pid, "med_name": "Concor", "total_quantity": 30}).json()["med_id"]
    sid = client.post("/schedules", params={"requester_id": cg},
                      json={"med_id": med, "dose_amount": 1, "scheduled_time": "08:00",
                            "start_date": date.today().isoformat()}).json()["schedule_id"]
    return dict(cg=cg, cg_tok=cg_tok, pu=pu, pu_tok=pu_tok, other=other, pid=pid, med=med, sid=sid)


# ---------- Auth ----------
def test_login_wrong_password(client):
    register_login(client, "A", "a@x.com", "caregiver")
    r = client.post("/login", json={"email": "a@x.com", "password": "bad"})
    assert r.status_code == 401


def test_duplicate_email(client):
    register_login(client, "A", "a@x.com", "caregiver")
    r = client.post("/register", json={"full_name": "B", "email": "a@x.com", "password": "1", "role": "patient"})
    assert r.status_code == 400


# ---------- الصلاحيات: المتابع بس اللي يعدل ----------
def test_patient_cannot_add_edit_delete_medicine(client, setup):
    s = setup
    r = client.post("/medicines", params={"requester_id": s["pu"]},
                    json={"patient_id": s["pid"], "med_name": "X", "total_quantity": 5})
    assert r.status_code == 403
    r = client.put(f"/medicines/{s['med']}", params={"requester_id": s["pu"]},
                   json={"patient_id": s["pid"], "med_name": "Y", "total_quantity": 5})
    assert r.status_code == 403
    assert client.delete(f"/medicines/{s['med']}", params={"requester_id": s["pu"]}).status_code == 403


def test_patient_cannot_edit_or_delete_schedule(client, setup):
    s = setup
    assert client.put(f"/schedules/{s['sid']}", params={"requester_id": s["pu"]},
                      json={"scheduled_time": "10:00"}).status_code == 403
    assert client.delete(f"/schedules/{s['sid']}", params={"requester_id": s["pu"]}).status_code == 403


def test_other_caregiver_blocked(client, setup):
    s = setup
    assert client.get(f"/patients/{s['pid']}/schedule", params={"requester_id": s["other"]}).status_code == 403
    assert client.delete(f"/schedules/{s['sid']}", params={"requester_id": s["other"]}).status_code == 403


def test_patient_can_view_schedule(client, setup):
    s = setup
    r = client.get(f"/patients/{s['pid']}/schedule", params={"requester_id": s["pu"]})
    assert r.status_code == 200 and r.json()["medicines"][0]["med_name"] == "Concor"


def test_cannot_move_medicine_to_other_patient(client, setup):
    s = setup
    pid2 = client.post("/link-patient", headers=H(s["cg_tok"]), json={"full_name": "Other P"}).json()["patient_id"]
    r = client.put(f"/medicines/{s['med']}", params={"requester_id": s["cg"]},
                   json={"patient_id": pid2, "med_name": "Concor", "total_quantity": 30})
    assert r.status_code == 400


# ---------- المواعيد ----------
def test_caregiver_edits_schedule(client, setup):
    s = setup
    r = client.put(f"/schedules/{s['sid']}", params={"requester_id": s["cg"]},
                   json={"scheduled_time": "10:30", "dose_amount": 2})
    assert r.status_code == 200
    sch = r.json()["schedule"]
    assert sch["scheduled_time"] == "10:30" and sch["dose_amount"] == 2 and sch["frequency"] == "daily"


def test_time_change_regenerates_today_dose(client, setup):
    s = setup
    client.get(f"/patients/{s['pid']}/daily-summary", params={"requester_id": s["pu"]})
    client.put(f"/schedules/{s['sid']}", params={"requester_id": s["cg"]}, json={"scheduled_time": "11:00"})
    logs = client.get(f"/patients/{s['pid']}/daily-summary", params={"requester_id": s["pu"]}).json()["logs"]
    assert [l["scheduled_datetime"][11:16] for l in logs] == ["11:00"]


def test_invalid_schedule_values(client, setup):
    s = setup
    assert client.put(f"/schedules/{s['sid']}", params={"requester_id": s["cg"]},
                      json={"is_active": 5}).status_code == 400
    assert client.put(f"/schedules/{s['sid']}", params={"requester_id": s["cg"]},
                      json={"dose_amount": 0}).status_code == 400


def test_caregiver_deletes_schedule(client, setup):
    s = setup
    assert client.delete(f"/schedules/{s['sid']}", params={"requester_id": s["cg"]}).status_code == 200
    meds = client.get(f"/patients/{s['pid']}/schedule", params={"requester_id": s["cg"]}).json()["medicines"]
    assert meds[0]["schedules"] == []
    assert client.delete(f"/schedules/{s['sid']}", params={"requester_id": s["cg"]}).status_code == 404


# ---------- الجرعات والتذكيرات ----------
def test_patient_marks_taken_and_stock_decreases(client, setup):
    s = setup
    log = client.get(f"/patients/{s['pid']}/daily-summary", params={"requester_id": s["pu"]}).json()["logs"][0]
    r = client.post("/doses/taken", params={"requester_id": s["pu"]}, json={"log_id": log["log_id"]})
    assert r.status_code == 200
    stock = client.get(f"/patients/{s['pid']}/daily-summary", params={"requester_id": s["pu"]}).json()["medicines_stock"]
    assert stock[0]["remaining_quantity"] == 29
    # تأكيد تاني لنفس الجرعة مرفوض
    assert client.post("/doses/taken", params={"requester_id": s["pu"]}, json={"log_id": log["log_id"]}).status_code == 400


def _trigger(client, s, n):
    dt = f"{date.today().isoformat()} 08:00:00"
    for _ in range(n):
        r = client.post("/reminders/trigger", params={"requester_id": s["cg"]},
                        json={"schedule_id": s["sid"], "scheduled_datetime": dt})
    return r.json()


def test_three_reminders_then_caregiver_alert(client, setup):
    s = setup
    res = _trigger(client, s, 3)
    assert res["attempts_count"] == 3 and res["reminder_sent"] and not res["caregiver_alert_id"]
    res = _trigger(client, s, 1)  # بعد التذكير التالت من غير تأكيد: تنبيه للمتابع، مفيش تذكير رابع
    assert res["reminder_sent"] is False and res["attempts_count"] == 3 and res["caregiver_alert_id"]
    alerts = client.get(f"/caregivers/{s['cg']}/alerts", params={"requester_id": s["cg"]}).json()
    assert len(alerts["alerts"]) == 1 and alerts["unseen_count"] == 1
    assert alerts["alerts"][0]["med_name"] == "Concor"


def test_reminders_stop_after_taken(client, setup):
    s = setup
    res = _trigger(client, s, 1)
    client.post("/doses/taken", params={"requester_id": s["pu"]}, json={"log_id": res["log_id"]})
    res = _trigger(client, s, 1)
    assert res["status"] == "taken" and res["reminder_sent"] is False


def test_reminder_notification_goes_to_patient(client, setup):
    s = setup
    _trigger(client, s, 1)
    h = {"Authorization": f"Bearer {s['pu_tok']}"}
    notes = client.get("/me/notifications", headers=h).json()
    assert notes["unread_count"] == 1 and "تذكير" in notes["notifications"][0]["title"]
    nid = notes["notifications"][0]["notification_id"]
    assert client.post(f"/notifications/{nid}/read", headers=h).status_code == 200
    assert client.get("/me/notifications", headers=h).json()["unread_count"] == 0
    # المتابع مايقدرش يعلّم إشعار مش بتاعه
    h2 = {"Authorization": f"Bearer {s['cg_tok']}"}
    assert client.post(f"/notifications/{nid}/read", headers=h2).status_code == 404


def test_alert_mark_seen(client, setup):
    s = setup
    alert_id = _trigger(client, s, 4)["caregiver_alert_id"]
    assert client.post(f"/alerts/{alert_id}/seen", params={"requester_id": s["other"]}).status_code == 403
    assert client.post(f"/alerts/{alert_id}/seen", params={"requester_id": s["cg"]}).status_code == 200
    r = client.get(f"/caregivers/{s['cg']}/alerts", params={"requester_id": s["cg"], "only_unseen": True}).json()
    assert r["alerts"] == [] and r["unseen_count"] == 0


def test_history_adherence(client, setup):
    s = setup
    log = client.get(f"/patients/{s['pid']}/daily-summary", params={"requester_id": s["cg"]}).json()["logs"][0]
    client.post("/doses/taken", params={"requester_id": s["pu"]}, json={"log_id": log["log_id"]})
    h = client.get(f"/patients/{s['pid']}/history", params={"requester_id": s["cg"], "days": 7}).json()
    assert h["adherence_percent"] == 100.0 and h["days"][-1]["taken"] == 1


# ---------- الهوية من الـ token ----------
def test_requires_login(client, setup):
    s = setup
    r = client.c.get(f"/patients/{s['pid']}/schedule")  # من غير token
    assert r.status_code == 401


def test_cannot_impersonate_with_requester_id(client, setup):
    s = setup
    # المتابع الغريب عامل login بحسابه وبيحاول يكتب رقم المتابع الحقيقي
    other_tok = TOKENS[s["other"]]
    r = client.c.get(f"/patients/{s['pid']}/schedule", params={"requester_id": s["cg"]}, headers=H(other_tok))
    assert r.status_code == 403
    r = client.c.delete(f"/medicines/{s['med']}", params={"requester_id": s["cg"]}, headers=H(other_tok))
    assert r.status_code == 403


def test_token_alone_is_enough(client, setup):
    s = setup
    r = client.c.get(f"/patients/{s['pid']}/schedule", headers=H(s["cg_tok"]))
    assert r.status_code == 200


def test_link_patient_needs_login_and_own_account(client, setup):
    s = setup
    assert client.c.post("/link-patient", json={"full_name": "X"}).status_code == 401
    r = client.c.post("/link-patient", headers=H(TOKENS[s["other"]]),
                      json={"caregiver_user_id": s["cg"], "full_name": "X"})
    assert r.status_code == 403
    # مريض مايقدرش يعمل ملف مريض
    assert client.c.post("/link-patient", headers=H(s["pu_tok"]), json={"full_name": "X"}).status_code == 400


def test_caregiver_patients_list_is_private(client, setup):
    s = setup
    assert client.c.get(f"/caregivers/{s['cg']}/patients", headers=H(TOKENS[s["other"]])).status_code == 403
    assert client.c.get(f"/caregivers/{s['cg']}/patients", headers=H(s["cg_tok"])).status_code == 200


# ---------- إنشاء الحساب ----------
def test_register_validation_and_case_insensitive_email(client):
    bad = client.post("/register", json={"full_name": "A", "email": "not-an-email", "password": "1234", "role": "patient"})
    assert bad.status_code == 400
    short = client.post("/register", json={"full_name": "A", "email": "a@x.com", "password": "12", "role": "patient"})
    assert short.status_code == 400
    ok = client.post("/register", json={"full_name": "A", "email": "Ali@X.com", "password": "1234", "role": "patient"})
    assert ok.status_code == 200
    dup = client.post("/register", json={"full_name": "B", "email": "ali@x.com", "password": "1234", "role": "patient"})
    assert dup.status_code == 400
    assert client.post("/login", json={"email": "ALI@x.com", "password": "1234"}).status_code == 200


# ---------- ربط ملف موجود بحساب مريض ----------
def test_link_existing_patient_to_account(client, setup):
    s = setup
    pid2 = client.post("/link-patient", headers=H(s["cg_tok"]), json={"full_name": "Hassan"}).json()["patient_id"]
    hu, hu_tok = register_login(client, "Hassan", "h@x.com", "patient")
    assert client.c.get("/me/patients", headers=H(hu_tok)).json()["patients"] == []
    # المريض نفسه أو متابع تاني مايقدروش يربطوا
    assert client.post(f"/patients/{pid2}/link-account", params={"requester_id": hu},
                       json={"patient_email": "h@x.com"}).status_code == 403
    assert client.post(f"/patients/{pid2}/link-account", params={"requester_id": s["other"]},
                       json={"patient_email": "h@x.com"}).status_code == 403
    # إيميل متابع مش مريض
    assert client.post(f"/patients/{pid2}/link-account", params={"requester_id": s["cg"]},
                       json={"patient_email": "o@x.com"}).status_code == 400
    r = client.post(f"/patients/{pid2}/link-account", params={"requester_id": s["cg"]},
                    json={"patient_email": "H@X.com"})
    assert r.status_code == 200
    assert [p["full_name"] for p in client.c.get("/me/patients", headers=H(hu_tok)).json()["patients"]] == ["Hassan"]


# ---------- توقيت التذكيرات (بساعة متحكم فيها) ----------
def _cycle(hh, mm, ss=0):
    from datetime import datetime as DT
    import scheduler
    return scheduler.run_reminder_cycle(now=DT.combine(date.today(), DT.min.time()).replace(hour=hh, minute=mm, second=ss))


def _notes(client, tok):
    return client.c.get("/me/notifications", headers=H(tok)).json()["notifications"]


def test_reminder_timeline(client, setup):
    """ميعاد 08:00: تذكير 08:00، 08:10، 08:20، وتنبيه للمتابع 08:30 لو مفيش تأكيد."""
    s = setup
    assert _cycle(7, 59) == []                                  # لسه بدري
    r = _cycle(8, 0, 30)
    assert len(r) == 1 and r[0]["attempts_count"] == 1          # أول ما الميعاد ييجي
    assert _cycle(8, 5) == []                                   # مفيش تكرار قبل 10 دقايق
    assert _cycle(8, 10, 30)[0]["attempts_count"] == 2
    assert _cycle(8, 20, 30)[0]["attempts_count"] == 3
    assert _cycle(8, 25) == []                                  # المريض لسه عنده فرصة يرد على التالت
    r = _cycle(8, 30, 30)
    assert r[0]["caregiver_alert_id"] and r[0]["reminder_sent"] is False
    assert _cycle(8, 45) == []                                  # التنبيه مرة واحدة بس
    assert len(_notes(client, s["pu_tok"])) == 3


def test_taken_stops_timeline(client, setup):
    s = setup
    log_id = _cycle(8, 1)[0]["log_id"]
    client.post("/doses/taken", params={"requester_id": s["pu"]}, json={"log_id": log_id})
    assert _cycle(8, 12) == [] and _cycle(8, 40) == []
    assert len(_notes(client, s["pu_tok"])) == 1


def test_late_server_start_still_reminds(client, setup):
    """السيرفر اشتغل 08:35 (بعد الميعاد بـ35 دقيقة): التذكير يتبعت برضه، والباقي يتوزع بعده."""
    s = setup
    assert _cycle(8, 35)[0]["attempts_count"] == 1
    assert _cycle(8, 40) == []
    assert _cycle(8, 45)[0]["attempts_count"] == 2


def test_very_old_dose_not_started(client, setup):
    s = setup
    assert _cycle(10, 0) == []   # الميعاد عدّى بساعتين ومفيش تذكير اتبعت: مانبدأش دلوقتي


def test_inactive_or_not_started_schedule_ignored(client, setup):
    s = setup
    client.put(f"/schedules/{s['sid']}", params={"requester_id": s["cg"]}, json={"is_active": 0})
    assert _cycle(8, 1) == []


def test_unlinked_patient_reminders_go_to_caregiver(client, setup):
    s = setup
    pid2 = client.post("/link-patient", headers=H(s["cg_tok"]), json={"full_name": "Hassan"}).json()["patient_id"]
    med = client.post("/medicines", params={"requester_id": s["cg"]},
                      json={"patient_id": pid2, "med_name": "Aspirin", "total_quantity": 10}).json()["med_id"]
    client.post("/schedules", params={"requester_id": s["cg"]},
                json={"med_id": med, "dose_amount": 1, "scheduled_time": "09:00", "start_date": date.today().isoformat()})
    _cycle(9, 0, 5)
    titles = [n["title"] for n in _notes(client, s["cg_tok"])]
    assert any("Aspirin" in t for t in titles)


# ---------- توحيد شكل الميعاد ----------
def test_time_without_leading_zero_is_one_dose(client, setup):
    s = setup
    sid = client.post("/schedules", params={"requester_id": s["cg"]},
                      json={"med_id": s["med"], "dose_amount": 1, "scheduled_time": "9:05",
                            "start_date": date.today().isoformat()}).json()["schedule_id"]
    sched = [x for x in client.get(f"/patients/{s['pid']}/schedule", params={"requester_id": s["cg"]}).json()
             ["medicines"][0]["schedules"] if x["schedule_id"] == sid][0]
    assert sched["scheduled_time"] == "09:05"
    logs = [l for l in client.get(f"/patients/{s['pid']}/daily-summary", params={"requester_id": s["pu"]}).json()["logs"]
            if l["schedule_id"] == sid]
    assert len(logs) == 1
    client.post("/doses/taken", params={"requester_id": s["pu"]}, json={"log_id": logs[0]["log_id"]})
    assert all(r["schedule_id"] != sid for r in _cycle(9, 6))   # Taken وقف التذكيرات لنفس الجرعة


def test_invalid_time_rejected(client, setup):
    s = setup
    r = client.post("/schedules", params={"requester_id": s["cg"]},
                    json={"med_id": s["med"], "dose_amount": 1, "scheduled_time": "25:00",
                          "start_date": date.today().isoformat()})
    assert r.status_code == 400
    assert client.put(f"/schedules/{s['sid']}", params={"requester_id": s["cg"]},
                      json={"scheduled_time": "ab"}).status_code == 400


def test_old_style_times_fixed_on_startup(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    import database
    from Project_database import get_connection
    database.init_extended_db()
    with get_connection() as con:
        con.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('a','a@x.com','x','caregiver')")
        con.execute("INSERT INTO patients (user_id, full_name) VALUES (1, 'p')")
        con.execute("INSERT INTO medicines (patient_id, med_name, total_quantity, remaining_quantity) VALUES (1,'m',5,5)")
        con.execute("INSERT INTO medicationschedules (med_id, dose_amount, scheduled_time, frequency) VALUES (1,1,'8:00','daily')")
        con.execute("INSERT INTO medicationlogs (schedule_id, scheduled_datetime, status) VALUES (1,'2026-12-11 8:00','missed')")
    database.init_extended_db()
    with get_connection() as con:
        assert con.execute("SELECT scheduled_time FROM medicationschedules").fetchone()[0] == "08:00"
        assert con.execute("SELECT scheduled_datetime FROM medicationlogs").fetchone()[0] == "2026-12-11 08:00:00"


# ---------- الجلسة بتفضل بعد إعادة تشغيل السيرفر ----------
def test_session_survives_server_restart(client, setup):
    s = setup
    import security
    security.active_tokens.clear()          # زي ما السيرفر اتقفل واشتغل تاني
    r = client.c.get("/me", headers=H(s["pu_tok"]))
    assert r.status_code == 200 and r.json()["user_id"] == s["pu"]
    client.c.post("/logout", headers=H(s["pu_tok"]))
    security.active_tokens.clear()
    assert client.c.get("/me", headers=H(s["pu_tok"])).status_code == 401   # بعد الخروج الجلسة بتتلغي فعلاً


# ---------- Flask: شكل الأخطاء ----------
def test_bad_body_returns_422(client):
    r = client.post("/register", json={"email": "a@x.com"})          # ناقص full_name و password
    assert r.status_code == 422 and isinstance(r.json()["detail"], list)
    r = client.c.tc.post("/login", data="not json", content_type="text/plain")
    assert r.status_code == 422


def test_unknown_route_and_index(client):
    r = client.get("/nothing-here")
    assert r.status_code == 404 and r.json()["detail"] == "Not Found"
    routes = client.get("/").json()["endpoints"]
    assert "POST /doses/taken" in routes and "GET /patients/<int:patient_id>/daily-summary" in routes

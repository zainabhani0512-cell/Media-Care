"""اختبارات منطق شاشة مقدم الرعاية (من غير واجهة).  التشغيل من مجلد desktop:  py -m pytest -q"""
import os
import sys
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from caregiver_app.data import build_day, day_stats, dose_state, fill_history  # noqa: E402

TODAY = date(2026, 12, 11)
NOW = datetime(2026, 12, 11, 12, 0)
MEDS = [
    {"med_name": "Concor", "strength": "5mg", "schedules": [
        {"schedule_id": 1, "scheduled_time": "08:00", "dose_amount": 0.5, "is_active": 1, "start_date": "2026-12-01"}]},
    {"med_name": "Omega", "schedules": [
        {"schedule_id": 2, "scheduled_time": "14:00", "dose_amount": 1, "is_active": 1, "start_date": "2026-12-01"},
        {"schedule_id": 3, "scheduled_time": "20:00", "dose_amount": 1, "is_active": 0, "start_date": "2026-12-01"}]},
]


def test_states_by_time_and_day():
    assert dose_state("missed", (8, 0), TODAY, NOW) == "overdue"
    assert dose_state("missed", (14, 0), TODAY, NOW) == "upcoming"
    assert dose_state("missed", (14, 0), TODAY - timedelta(days=1), NOW) == "missed"
    assert dose_state("missed", (8, 0), TODAY + timedelta(days=1), NOW) == "upcoming"
    assert dose_state("taken", (8, 0), TODAY, NOW) == "taken"


def test_build_day_uses_logs_and_skips_inactive():
    summary = {"logs": [{"log_id": 9, "schedule_id": 1, "scheduled_time": "08:00", "med_name": "Concor",
                         "dose_amount": 0.5, "status": "taken", "taken_at": "2026-12-11 08:05:00"}]}
    doses = build_day(MEDS, summary, TODAY, NOW)
    assert [(d["med_name"], d["state"]) for d in doses] == [("Concor", "taken"), ("Omega", "upcoming")]
    assert day_stats(doses) == {"total": 2, "taken": 1, "not_confirmed": 0, "upcoming": 1}


def test_taken_log_wins_over_duplicate():
    summary = {"logs": [
        {"log_id": 1, "schedule_id": 1, "scheduled_time": "08:00", "med_name": "Concor", "dose_amount": 0.5, "status": "taken"},
        {"log_id": 2, "schedule_id": 1, "scheduled_time": "08:00", "med_name": "Concor", "dose_amount": 0.5, "status": "missed"},
    ]}
    d = [x for x in build_day(MEDS, summary, TODAY, NOW) if x["schedule_id"] == 1][0]
    assert d["state"] == "taken" and d["log_id"] == 1


def test_past_day_without_logs_is_not_confirmed():
    doses = build_day(MEDS, {"logs": []}, TODAY - timedelta(days=2), NOW)
    assert {d["state"] for d in doses} == {"missed"} and len(doses) == 2


def test_fill_history_has_7_days():
    rows = fill_history([{"day": "2026-12-10", "total": 4, "taken": 3, "missed": 1, "skipped": 0}], TODAY)
    assert len(rows) == 7 and rows[-1]["day"] == "2026-12-11" and rows[-2]["taken"] == 3 and rows[0]["total"] == 0

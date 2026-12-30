"""منطق تجهيز بيانات شاشة مقدم الرعاية (من غير أي كود واجهة، عشان يتختبر لوحده)."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Optional

from common.api_client import ApiError
from patient_app.doses import is_due_today, parse_hm

# نصوص الحالة من وجهة نظر المتابع: النظام مايقدرش يجزم إن المريض ماخدش الدوا،
# فبنقول "لم تُؤكد" مش "ماخدهاش".
STATE_TEXT = {
    "taken": "اتأكدت",
    "upcoming": "لسه جاية",
    "overdue": "متأخرة — لم تُؤكد",
    "missed": "لم تُؤكد",
    "skipped": "متخطاة",
}


def dose_state(status: str, hm, day: date, now: datetime) -> str:
    if status == "taken":
        return "taken"
    if status == "skipped":
        return "skipped"
    today = now.date()
    if day < today:
        return "missed"
    if day > today or hm is None:
        return "upcoming"
    due = now.replace(hour=hm[0], minute=hm[1], second=0, microsecond=0)
    return "upcoming" if now < due else "overdue"


def build_day(meds: list[dict], summary: Optional[dict], day: date, now: Optional[datetime] = None) -> list[dict]:
    """جرعات يوم معيّن (جرعة لكل موعد) مرتبة بالوقت.
    لو مفيش سجل لموعد كان مستحق في اليوم ده، بيظهر برضه (حالته محسوبة من الوقت)."""
    now = now or datetime.now()
    doses: dict[int, dict] = {}

    chosen: dict[int, dict] = {}
    for log in (summary or {}).get("logs", []):
        sid = log["schedule_id"]
        cur = chosen.get(sid)
        if cur is None or (cur["status"] != "taken" and (log["status"] == "taken" or log["log_id"] > cur["log_id"])):
            chosen[sid] = log
    for sid, log in chosen.items():
        hm = parse_hm(log.get("scheduled_time", ""))
        doses[sid] = {
            "log_id": log["log_id"], "schedule_id": sid, "med_name": log["med_name"],
            "strength": log.get("strength"), "dose_amount": log["dose_amount"], "hm": hm,
            "status": log["status"], "taken_at": log.get("taken_at"),
            "state": dose_state(log["status"], hm, day, now), "attempts": None,
        }

    for m in meds:
        for s in m.get("schedules", []):
            sid = s["schedule_id"]
            if sid in doses or not is_due_today(s, day):
                continue
            hm = parse_hm(s.get("scheduled_time", ""))
            doses[sid] = {
                "log_id": None, "schedule_id": sid, "med_name": m["med_name"], "strength": m.get("strength"),
                "dose_amount": s["dose_amount"], "hm": hm, "status": "missed", "taken_at": None,
                "state": dose_state("missed", hm, day, now), "attempts": None,
            }
    return sorted(doses.values(), key=lambda d: (d["hm"] or (99, 99), d["med_name"]))


def day_stats(doses: list[dict]) -> dict:
    return {
        "total": len(doses),
        "taken": sum(d["state"] == "taken" for d in doses),
        "not_confirmed": sum(d["state"] in ("overdue", "missed") for d in doses),
        "upcoming": sum(d["state"] == "upcoming" for d in doses),
    }


def fill_history(rows: list[dict], to_day: date, days: int = 7) -> list[dict]:
    """الـ API بيرجع الأيام اللي فيها جرعات بس؛ هنا بنكمّل باقي الأيام بأصفار."""
    by_day = {r["day"]: r for r in rows}
    out = []
    for i in range(days - 1, -1, -1):
        d = (to_day - timedelta(days=i)).isoformat()
        r = by_day.get(d, {})
        out.append({"day": d, "total": r.get("total", 0) or 0, "taken": r.get("taken", 0) or 0,
                    "missed": r.get("missed", 0) or 0, "skipped": r.get("skipped", 0) or 0})
    return out


def load_patient_view(api, patient_id: int, day: date, gen: int) -> dict:
    """بتشتغل في thread: كل بيانات المريض المختار مرة واحدة."""
    meds = api.schedule(patient_id)
    summary = api.daily_summary(patient_id, day.isoformat())
    doses = build_day(meds, summary, day)
    if day == date.today():
        for d in doses:
            if d["log_id"] and d["state"] != "taken":
                try:
                    d["attempts"] = api.log_status(d["log_id"])["attempts_count"]
                except ApiError:
                    pass
    try:
        hist = api.history(patient_id, 7)
    except ApiError:
        hist = {"adherence_percent": None, "days": []}
    return {
        "gen": gen, "patient_id": patient_id, "day": day, "meds": meds, "doses": doses,
        "history": fill_history(hist.get("days", []), date.today()),
        "adherence": hist.get("adherence_percent"),
    }


def load_alerts(api, gen: int) -> dict:
    data = api.alerts()
    return {"gen": gen, "alerts": data.get("alerts", []), "unseen": data.get("unseen_count", 0)}


def age_from(birth: Optional[str]) -> Optional[int]:
    try:
        b = date.fromisoformat((birth or "")[:10])
    except ValueError:
        return None
    t = date.today()
    return t.year - b.year - ((t.month, t.day) < (b.month, b.day))

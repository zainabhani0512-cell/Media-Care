"""منطق تجهيز بيانات الشاشة (من غير أي كود واجهة، عشان يتختبر لوحده)."""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional


def parse_hm(text: str) -> Optional[tuple[int, int]]:
    text = (text or "").strip()
    for fmt in ("%H:%M", "%H:%M:%S"):
        try:
            t = datetime.strptime(text, fmt)
            return t.hour, t.minute
        except ValueError:
            pass
    return None


def is_due_today(sched: dict, today: date) -> bool:
    if not sched.get("is_active", 1):
        return False
    try:
        start = date.fromisoformat((sched.get("start_date") or "")[:10]) if sched.get("start_date") else None
        end = date.fromisoformat((sched.get("end_date") or "")[:10]) if sched.get("end_date") else None
    except ValueError:
        return True
    return (start is None or start <= today) and (end is None or end >= today)


def _state(status: str, hm: Optional[tuple[int, int]], now: datetime) -> str:
    if status == "taken":
        return "taken"
    if status == "skipped":
        return "skipped"
    if hm is None:
        return "upcoming"
    due = now.replace(hour=hm[0], minute=hm[1], second=0, microsecond=0)
    return "upcoming" if now < due else "overdue"


def build_doses(meds: list[dict], summary: Optional[dict], now: Optional[datetime] = None) -> list[dict]:
    """بيطلّع قايمة جرعات النهارده (جرعة واحدة لكل schedule) مرتبة بالوقت."""
    now = now or datetime.now()
    today = now.date()

    by_sched = {}
    for m in meds:
        for s in m.get("schedules", []):
            by_sched[s["schedule_id"]] = (m, s)

    doses: dict[int, dict] = {}

    if summary is not None:
        # لو فيه أكتر من log لنفس الـ schedule في نفس اليوم نختار المؤكد، وإلا الأحدث
        chosen: dict[int, dict] = {}
        for log in summary.get("logs", []):
            sid = log["schedule_id"]
            cur = chosen.get(sid)
            if cur is None:
                chosen[sid] = log
            elif cur["status"] != "taken" and (log["status"] == "taken" or log["log_id"] > cur["log_id"]):
                chosen[sid] = log
        for sid, log in chosen.items():
            hm = parse_hm(log.get("scheduled_time", ""))
            doses[sid] = {
                "log_id": log["log_id"], "schedule_id": sid,
                "med_name": log["med_name"], "strength": log.get("strength"),
                "dose_amount": log["dose_amount"], "time": log.get("scheduled_time", "").strip(),
                "hm": hm, "status": log["status"], "taken_at": log.get("taken_at"),
                "state": _state(log["status"], hm, now), "attempts": None,
            }

    # جداول مستحقة النهارده مالهاش log (أو السيرفر مفيهوش ملخص اليوم)
    for sid, (m, s) in by_sched.items():
        if sid in doses or not is_due_today(s, today):
            continue
        hm = parse_hm(s.get("scheduled_time", ""))
        doses[sid] = {
            "log_id": None, "schedule_id": sid, "med_name": m["med_name"], "strength": m.get("strength"),
            "dose_amount": s["dose_amount"], "time": s.get("scheduled_time", "").strip(), "hm": hm,
            "status": "missed", "taken_at": None,
            "state": "unknown" if summary is None else _state("missed", hm, now), "attempts": None,
        }

    return sorted(doses.values(), key=lambda d: (d["hm"] or (99, 99), d["med_name"]))


def stats(doses: list[dict]) -> dict:
    return {
        "total": len(doses),
        "taken": sum(d["state"] == "taken" for d in doses),
        "upcoming": sum(d["state"] in ("upcoming", "unknown") for d in doses),
        "overdue": sum(d["state"] == "overdue" for d in doses),
    }


def load_dashboard(api, patient_id: int, gen: int) -> dict:
    """بتشتغل في thread: بتجيب كل اللي الشاشة محتاجاه مرة واحدة."""
    from common.api_client import ApiError

    meds = api.schedule(patient_id)
    summary = api.daily_summary(patient_id)
    doses = build_doses(meds, summary)
    for d in doses:
        if d["log_id"] and d["state"] != "taken":
            try:
                d["attempts"] = api.log_status(d["log_id"])["attempts_count"]
            except ApiError:
                pass
    return {"gen": gen, "meds": meds, "doses": doses, "has_summary": summary is not None}

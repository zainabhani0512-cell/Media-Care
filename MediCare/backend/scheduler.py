"""نظام التذكيرات التلقائي (Person 3).

القواعد:
- التذكير الأول بيتبعت أول ما ميعاد الجرعة ييجي (السيرفر بيشيّك كل دقيقة).
- لو المريض ماأكدش، تذكير تاني بعد REMINDER_INTERVAL_MINUTES من اللي قبله، وتالت بعده بنفس المدة.
- لو عدّت نفس المدة بعد التذكير التالت ومفيش تأكيد ← تنبيه لمقدم الرعاية.
- أول ما المريض يضغط Taken التذكيرات بتقف.
- التوقيت محسوب من وقت إرسال آخر تذكير (مش من وقت تشغيل السيرفر)، فإعادة تشغيل
  السيرفر أو نوم الجهاز شوية مش بيضيّع التذكيرات.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any, Dict, Optional

from Project_database import create_notification
from database import (
    create_caregiver_alert_if_needed,
    get_active_schedules_with_details,
    get_alert_for_log,
    get_attempts_for_log,
    get_or_create_scheduled_log,
    normalize_hm,
    record_reminder_attempt,
)

log = logging.getLogger("medicare.scheduler")

MAX_REMINDER_ATTEMPTS = 3
REMINDER_INTERVAL_MINUTES = 10   # المدة بين كل تذكير والتاني
CHECK_EVERY_SECONDS = 60         # السيرفر بيشيّك على المواعيد كل قد إيه
MAX_START_DELAY_MINUTES = 60     # جرعة فات ميعادها أكتر من كده ومفيش ولا تذكير اتبعت؟ مانبدأش تذكيرات قديمة

_scheduler_instance = None


def _parse(dt: str) -> Optional[datetime]:
    try:
        return datetime.strptime(dt[:19], "%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        return None


def _send_attempt(schedule: Dict[str, Any], log_id: int, attempt: int, now: datetime) -> None:
    record_reminder_attempt(log_id=log_id, schedule_id=schedule["schedule_id"],
                            patient_id=schedule["patient_id"], attempt_number=attempt, sent_at=now)
    hm = normalize_hm(schedule.get("scheduled_time")) or schedule.get("scheduled_time")
    # التذكير بيروح لحساب المريض لو مربوط، وإلا لمقدم الرعاية (هو اللي بيدي الدوا)
    create_notification(
        user_id=schedule.get("patient_user_id") or schedule["caregiver_user_id"],
        title=f"تذكير جرعة ({attempt}/{MAX_REMINDER_ATTEMPTS}): {schedule['med_name']}",
        message=(f"موعد جرعة {schedule['med_name']} ({schedule['dose_amount']}) للمريض "
                 f"{schedule['patient_name']} في {hm} — محاولة {attempt} من {MAX_REMINDER_ATTEMPTS}."),
        notif_type="dose_reminder",
        patient_id=schedule["patient_id"],
    )


def _alert(schedule: Dict[str, Any], log_id: int) -> Optional[int]:
    return create_caregiver_alert_if_needed(
        caregiver_user_id=schedule["caregiver_user_id"], patient_id=schedule["patient_id"], log_id=log_id,
        schedule_id=schedule["schedule_id"], patient_name=schedule["patient_name"],
        med_name=schedule["med_name"], attempts_count=MAX_REMINDER_ATTEMPTS,
    )


def process_schedule_reminder(schedule: Dict[str, Any], scheduled_datetime: Optional[str] = None,
                              now: Optional[datetime] = None, force: bool = False) -> Dict[str, Any]:
    """خطوة واحدة لجرعة واحدة: تبعت التذكير اللي عليه الدور، أو تنبه مقدم الرعاية، أو ماتعملش حاجة.

    force=True (للتجربة اليدوية من /reminders/trigger): بيتجاهل التوقيت ويعمل الخطوة اللي بعدها على طول.
    """
    now = now or datetime.now()
    if scheduled_datetime is None:
        hm = normalize_hm(schedule.get("scheduled_time")) or now.strftime("%H:%M")
        scheduled_datetime = f"{now:%Y-%m-%d} {hm}:00"
    log_entry = get_or_create_scheduled_log(schedule["schedule_id"], scheduled_datetime)
    log_id = log_entry["log_id"]
    attempts = get_attempts_for_log(log_id)
    count = len(attempts)
    result = {"log_id": log_id, "schedule_id": schedule["schedule_id"], "status": log_entry.get("status", "missed"),
              "reminder_sent": False, "attempts_count": count, "caregiver_alert_id": None, "alert_created": False}

    if log_entry.get("status") == "taken":
        result["message"] = "Dose already taken; reminders stopped."
        return result

    due = _parse(scheduled_datetime)
    interval = timedelta(minutes=REMINDER_INTERVAL_MINUTES)
    last_sent = _parse(attempts[-1]["sent_at"]) if attempts else None

    if count >= MAX_REMINDER_ATTEMPTS:
        existing = get_alert_for_log(log_id)
        if existing:
            result["caregiver_alert_id"] = existing["alert_id"]
            result["message"] = "Caregiver already alerted."
            return result
        if force or last_sent is None or now >= last_sent + interval:
            result["caregiver_alert_id"] = _alert(schedule, log_id)
            result["alert_created"] = True
            result["message"] = "No confirmation after 3 reminders; caregiver alerted."
        else:
            result["message"] = "Waiting for confirmation after the last reminder."
        return result

    if not force:
        if due is None or now < due:
            result["message"] = "Not due yet."
            return result
        if count == 0 and now - due > timedelta(minutes=MAX_START_DELAY_MINUTES):
            result["message"] = "Dose time passed long ago; no reminders started."
            return result
        if last_sent is not None and now < last_sent + interval:
            result["message"] = "Next reminder not due yet."
            return result

    _send_attempt(schedule, log_id, count + 1, now)
    result.update(reminder_sent=True, attempts_count=count + 1,
                  message=f"Reminder attempt {count + 1} of {MAX_REMINDER_ATTEMPTS} sent.")
    return result


def run_reminder_cycle(now: Optional[datetime] = None) -> list[Dict[str, Any]]:
    """بتتنفذ كل دقيقة: لكل موعد شغال النهارده، تعمل الخطوة اللي عليها الدور (لو فيه)."""
    now = now or datetime.now()
    today = now.strftime("%Y-%m-%d")
    results = []
    for sched in get_active_schedules_with_details():
        hm = normalize_hm(sched.get("scheduled_time"))
        if not hm:
            continue
        start = (sched.get("start_date") or "")[:10]
        end = (sched.get("end_date") or "")[:10]
        if (start and today < start) or (end and today > end):
            continue
        if now < datetime.strptime(f"{today} {hm}", "%Y-%m-%d %H:%M"):
            continue
        try:
            r = process_schedule_reminder(sched, f"{today} {hm}:00", now=now)
        except Exception:  # noqa: BLE001 - موعد بايظ مايوقفش باقي المواعيد
            log.exception("reminder failed for schedule %s", sched.get("schedule_id"))
            continue
        if r["reminder_sent"] or r["alert_created"]:
            results.append(r)
    return results


def start_scheduler() -> None:
    global _scheduler_instance
    if _scheduler_instance is not None:
        return
    try:
        from apscheduler.schedulers.background import BackgroundScheduler
    except ImportError:
        print("\n⚠ تحذير: مكتبة APScheduler مش متثبتة، فالتذكيرات التلقائية مش هتشتغل.\n"
              "   ثبّتها بـ:  py -m pip install apscheduler\n", flush=True)
        return
    scheduler = BackgroundScheduler()
    scheduler.add_job(
        run_reminder_cycle, "interval", seconds=CHECK_EVERY_SECONDS, id="medicare_reminders",
        replace_existing=True,
        next_run_time=datetime.now(),   # أول دورة فوراً، مش بعد دقيقة
        coalesce=True,                  # لو الجهاز نام وفاتت كذا دورة: دورة واحدة بس تعوّضهم
        misfire_grace_time=None,        # دورة اتأخرت (الجهاز كان مشغول) تتنفذ برضه مش تتلغي
        max_instances=1,
    )
    scheduler.start()
    _scheduler_instance = scheduler
    print(f"✓ التذكيرات التلقائية شغالة (فحص كل {CHECK_EVERY_SECONDS} ثانية، "
          f"تذكير كل {REMINDER_INTERVAL_MINUTES} دقايق، {MAX_REMINDER_ATTEMPTS} محاولات).", flush=True)


def stop_scheduler() -> None:
    global _scheduler_instance
    if _scheduler_instance is not None:
        _scheduler_instance.shutdown(wait=False)
        _scheduler_instance = None

"""MediCare Backend (Flask) — الأشخاص 1 و 2 و 3.

التشغيل:  py main.py   (السيرفر بيشتغل على http://127.0.0.1:8000)
كل الردود JSON، وأي خطأ بيرجع {"detail": "..."} مع كود الحالة (400 / 401 / 403 / 404 / 422).
"""
import atexit
import os
from datetime import date, timedelta
from functools import wraps
from typing import Optional

from flask import Flask, g, jsonify, request
from pydantic import BaseModel, ValidationError

from errors import ApiError

from Project_database import (
    get_daily_summary,
    add_med,
    add_medication_schedule,
    create_medication_log,
    create_patient,
    create_user,
    delete_medicine,
    get_connection,
    get_patient_by_id,
    get_patient_medicines_with_schedules,
    get_patients_by_user,
    get_user_by_id,
    mark_dose_taken,
    mark_notification_read,
    update_medicine,
)
from database import (
    normalize_hm,
    get_user_by_email_ci,
    link_patient_account,
    delete_schedule,
    get_alert_by_id,
    get_caregiver_alerts,
    get_notification_by_id,
    get_patient_dose_history,
    get_schedule_with_patient,
    get_user_notifications,
    mark_alert_seen,
    update_schedule,
    get_patients_visible_to,
    get_attempts_for_log,
    get_log_by_id,
    init_extended_db,
)
from scheduler import (
    MAX_REMINDER_ATTEMPTS,
    process_schedule_reminder,
    run_reminder_cycle,
    start_scheduler,
    stop_scheduler,
)
from schemas import (
    DoseTakenData,
    LoginData,
    MedicineCreateData,
    MedicineUpdateData,
    PatientAccountLinkData,
    PatientLinkData,
    RegisterData,
    ScheduleCreateData,
    ScheduleUpdateData,
    TriggerReminderData,
    UpdateProfileData,
)
from security import (
    create_token,
    get_current_user_id,
    hash_password,
    revoke_token,
    verify_password,
)


app = Flask(__name__)
app.json.ensure_ascii = False   # العربي يرجع زي ما هو في الـ JSON
app.json.sort_keys = False


def init_app(start_background: bool = True) -> Flask:
    """بتتنفذ مرة واحدة مع تشغيل السيرفر: تجهّز الجداول وتشغّل التذكيرات التلقائية."""
    init_extended_db()
    if start_background:
        start_scheduler()
        atexit.register(stop_scheduler)
    return app


# =========================================================
# أدوات مشتركة: الأخطاء، قراءة البيانات من الطلب
# =========================================================
@app.errorhandler(ApiError)
def handle_api_error(e: ApiError):
    return jsonify({"detail": e.detail}), e.status_code


@app.errorhandler(404)
def handle_not_found(_e):
    return jsonify({"detail": "Not Found"}), 404


@app.errorhandler(405)
def handle_method_not_allowed(_e):
    return jsonify({"detail": "Method Not Allowed"}), 405


def parse_body(model: type[BaseModel]):
    """بيقرا الـ JSON من الطلب ويتأكد من شكله بـ Pydantic (الحقول وأنواعها)؛ لو غلط ← 422."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise ApiError(422, "Request body must be a JSON object")
    try:
        return model.model_validate(payload)
    except ValidationError as e:
        raise ApiError(422, [{"field": ".".join(str(x) for x in err["loc"]), "error": err["msg"]} for err in e.errors()])


def query_int(name: str, default: Optional[int] = None) -> Optional[int]:
    value = request.args.get(name)
    if value is None or value == "":
        return default
    try:
        return int(value)
    except ValueError:
        raise ApiError(422, f"{name} must be an integer")


def query_bool(name: str, default: bool = False) -> bool:
    value = request.args.get(name)
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


@app.get("/")
def index():
    """قايمة بكل الـ endpoints (بديل بسيط لصفحة التوثيق)."""
    routes = sorted(
        (sorted(r.methods - {"HEAD", "OPTIONS"})[0], r.rule) for r in app.url_map.iter_rules() if r.endpoint != "static"
    )
    return {"app": "MediCare Backend (Flask)", "endpoints": [f"{m} {p}" for m, p in routes]}


# =========================================================
# PERSON 1: الهوية والصلاحيات (بيستخدمها الأشخاص التلاتة)
# =========================================================
def login_required(view):
    """Decorator: الطلب لازم يكون معاه «Authorization: Bearer <token>» صالح، وإلا 401.
    رقم المستخدم بيتحط في g.user_id عشان الـ endpoint يستخدمه."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        g.user_id = get_current_user_id(request.headers.get("Authorization"))
        return view(*args, **kwargs)
    return wrapper


def current_requester() -> int:
    """هوية اللي بيعمل الطلب بتيجي من الـ token، مش من رقم بيتكتب في الطلب.
    requester_id (query) لسه مقبول عشان الواجهات، بس لازم يطابق صاحب الـ token، وإلا 403."""
    requester_id = query_int("requester_id")
    if requester_id is not None and requester_id != g.user_id:
        raise ApiError(403, "requester_id does not match the logged-in user")
    return g.user_id


def has_patient_access(requester_id: int, patient_id: int) -> tuple[bool, str]:
    requester = get_user_by_id(requester_id)
    if not requester:
        return False, "Requester not found"

    patient = get_patient_by_id(patient_id)
    if not patient:
        return False, "Patient not found"

    if patient["user_id"] == requester_id or patient.get("patient_user_id") == requester_id:
        return True, f"Allowed ({requester['role']})"

    return False, "Not authorized to access this patient's data"


def ensure_access_or_403(requester_id: int, patient_id: int) -> None:
    allowed, reason = has_patient_access(requester_id, patient_id)
    if not allowed:
        raise ApiError(403, reason)


def ensure_caregiver_or_403(requester_id: int, patient_id: int) -> None:
    """إضافة/تعديل/حذف الأدوية والمواعيد: مسموح لمقدم الرعاية صاحب ملف المريض بس.
    المريض يقدر يشوف بياناته ويأكد الجرعة، لكن مايعدلش الأدوية."""
    ensure_access_or_403(requester_id, patient_id)
    requester = get_user_by_id(requester_id)
    patient = get_patient_by_id(patient_id)
    if requester["role"] != "caregiver" or patient["user_id"] != requester_id:
        raise ApiError(403, "Only the patient's caregiver can add, edit or delete medicines and schedules")


# =========================================================
# PERSON 1: Authentication, User Management & Permissions
# =========================================================
@app.post("/register")
def register():
    data = parse_body(RegisterData)
    role = data.role.lower().strip()
    if role not in ["caregiver", "patient"]:
        raise ApiError(400, "Role must be 'caregiver' or 'patient'")

    email = data.email.strip().lower()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise ApiError(400, "Invalid email address")
    if not data.full_name.strip():
        raise ApiError(400, "Full name is required")
    if len(data.password) < 4:
        raise ApiError(400, "Password must be at least 4 characters")
    if get_user_by_email_ci(email):
        raise ApiError(400, "Email already registered")

    user_id = create_user(
        full_name=data.full_name.strip(),
        email=email,
        password_hash=hash_password(data.password),
        phone=data.phone,
        role=role,
    )
    if user_id is None:
        raise ApiError(400, "Email already registered")

    return {"message": "Registered successfully", "user_id": user_id, "role": role}


@app.post("/login")
def login():
    data = parse_body(LoginData)
    user = get_user_by_email_ci(data.email.strip())
    if not user or not verify_password(data.password, user["password_hash"]):
        raise ApiError(401, "Invalid email or password")

    token = create_token(user["user_id"])
    return {
        "message": "Login successful",
        "access_token": token,
        "token_type": "Bearer",
        "user": {
            "user_id": user["user_id"],
            "full_name": user["full_name"],
            "email": user["email"],
            "phone": user["phone"],
            "role": user["role"],
        },
    }


@app.post("/logout")
def logout():
    authorization = request.headers.get("Authorization")
    if authorization:
        token = authorization.replace("Bearer ", "").strip()
        revoke_token(token)
    return {"message": "Logged out successfully"}


@app.get("/me")
@login_required
def get_me():
    user_id = g.user_id
    user = get_user_by_id(user_id)
    if not user:
        raise ApiError(404, "User not found")
    return {
        "user_id": user["user_id"],
        "full_name": user["full_name"],
        "email": user["email"],
        "phone": user["phone"],
        "role": user["role"],
        "created_at": user["created_at"],
    }


@app.put("/me")
@login_required
def update_me():
    user_id = g.user_id
    data = parse_body(UpdateProfileData)
    user = get_user_by_id(user_id)
    if not user:
        raise ApiError(404, "User not found")

    new_name = data.full_name.strip() if data.full_name else user["full_name"]
    new_phone = data.phone if data.phone is not None else user["phone"]
    new_hash = hash_password(data.password) if data.password else user["password_hash"]

    with get_connection() as con:
        cur = con.cursor()
        cur.execute(
            """
            UPDATE users
            SET full_name = ?, phone = ?, password_hash = ?
            WHERE user_id = ?
            """,
            (new_name, new_phone, new_hash, user_id),
        )

    updated = get_user_by_id(user_id)
    return {
        "message": "Profile updated",
        "user": {
            "user_id": updated["user_id"],
            "full_name": updated["full_name"],
            "email": updated["email"],
            "phone": updated["phone"],
            "role": updated["role"],
        },
    }


@app.post("/link-patient")
@login_required
def link_patient():
    user_id = g.user_id
    data = parse_body(PatientLinkData)
    if data.caregiver_user_id is not None and data.caregiver_user_id != user_id:
        raise ApiError(403, "You can only add patients to your own account")
    data.caregiver_user_id = user_id
    caregiver = get_user_by_id(data.caregiver_user_id)
    if not caregiver:
        raise ApiError(404, "Caregiver user not found")
    if caregiver["role"] != "caregiver":
        raise ApiError(400, "Target user is not a caregiver")

    patient_user_id = None
    if data.patient_email:
        pu = get_user_by_email_ci(data.patient_email.strip())
        if not pu or pu["role"] != "patient":
            raise ApiError(400, "patient_email must belong to a registered patient account")
        patient_user_id = pu["user_id"]

    patient_id = create_patient(
        user_id=data.caregiver_user_id,
        full_name=data.full_name,
        birth_date=data.birth_date,
        gender=data.gender,
        blood_type=data.blood_type,
        chronic_conditions=data.chronic_conditions,
        notes=data.notes,
    )
    if patient_user_id:
        with get_connection() as con:
            con.execute("UPDATE patients SET patient_user_id = ? WHERE patient_id = ?", (patient_user_id, patient_id))
    return {
        "message": "Patient linked successfully",
        "patient_id": patient_id,
        "caregiver_user_id": data.caregiver_user_id,
    }


@app.get("/caregivers/<int:caregiver_user_id>/patients")
@login_required
def list_caregiver_patients(caregiver_user_id: int):
    user_id = g.user_id
    if caregiver_user_id != user_id:
        raise ApiError(403, "Not authorized to view these patients")
    caregiver = get_user_by_id(caregiver_user_id)
    if not caregiver or caregiver["role"] != "caregiver":
        raise ApiError(403, "Caregiver not found or invalid role")

    patients = get_patients_by_user(caregiver_user_id)
    return {"caregiver_user_id": caregiver_user_id, "patients": patients}


@app.post("/patients/<int:patient_id>/link-account")
@login_required
def link_account(patient_id: int):
    """ربط ملف مريض موجود بحساب مريض (role=patient) بالإيميل — لمقدم الرعاية صاحب الملف بس."""
    requester_id = current_requester()
    data = parse_body(PatientAccountLinkData)
    ensure_caregiver_or_403(requester_id, patient_id)
    pu = get_user_by_email_ci(data.patient_email.strip())
    if not pu or pu["role"] != "patient":
        raise ApiError(400, "patient_email must belong to a registered patient account")
    link_patient_account(patient_id, pu["user_id"])
    return {"message": "Patient account linked", "patient_id": patient_id, "patient_user_id": pu["user_id"]}


@app.get("/patients/<int:patient_id>/access")
@login_required
def check_access(patient_id: int):
    requester_id = current_requester()
    allowed, reason = has_patient_access(requester_id, patient_id)
    if not allowed:
        raise ApiError(403, reason)

    patient = get_patient_by_id(patient_id)
    return {
        "access": True,
        "patient_id": patient["patient_id"],
        "patient_name": patient["full_name"],
        "reason": reason,
    }


# =========================================================
# PERSON 2: Medication & Schedule Management + Taken
# =========================================================
@app.post("/medicines")
@login_required
def create_medicine():
    requester_id = current_requester()
    data = parse_body(MedicineCreateData)
    ensure_caregiver_or_403(requester_id, data.patient_id)
    med_id = add_med(
        patient_id=data.patient_id,
        med_name=data.med_name,
        total_quantity=data.total_quantity,
        dosage_form=data.dosage_form,
        strength=data.strength,
        remaining_quantity=data.remaining_quantity,
        expiry_date=data.expiry_date,
        notes=data.notes,
    )
    return {"message": "Medicine added", "med_id": med_id}


@app.put("/medicines/<int:med_id>")
@login_required
def edit_medicine(med_id: int):
    requester_id = current_requester()
    data = parse_body(MedicineUpdateData)
    with get_connection() as con:
        row = con.execute("SELECT patient_id FROM medicines WHERE med_id = ?", (med_id,)).fetchone()
    if not row:
        raise ApiError(404, "Medicine not found")
    if row["patient_id"] != data.patient_id:
        raise ApiError(400, "Cannot move a medicine to another patient")
    ensure_caregiver_or_403(requester_id, row["patient_id"])
    updated = update_medicine(
        med_id=med_id,
        patient_id=data.patient_id,
        med_name=data.med_name,
        total_quantity=data.total_quantity,
        dosage_form=data.dosage_form,
        strength=data.strength,
        remaining_quantity=data.remaining_quantity,
        expiry_date=data.expiry_date,
        notes=data.notes,
    )
    if not updated:
        raise ApiError(404, "Medicine not found")
    return {"message": "Medicine updated", "med_id": med_id}


@app.delete("/medicines/<int:med_id>")
@login_required
def remove_medicine(med_id: int):
    requester_id = current_requester()
    with get_connection() as con:
        row = con.execute("SELECT patient_id FROM medicines WHERE med_id = ?", (med_id,)).fetchone()
    if not row:
        raise ApiError(404, "Medicine not found")

    ensure_caregiver_or_403(requester_id, row["patient_id"])
    deleted = delete_medicine(med_id)
    if not deleted:
        raise ApiError(404, "Medicine not found")
    return {"message": "Medicine deleted", "med_id": med_id}


@app.post("/schedules")
@login_required
def create_schedule():
    requester_id = current_requester()
    data = parse_body(ScheduleCreateData)
    with get_connection() as con:
        med = con.execute("SELECT patient_id FROM medicines WHERE med_id = ?", (data.med_id,)).fetchone()
    if not med:
        raise ApiError(404, "Medicine not found")

    ensure_caregiver_or_403(requester_id, med["patient_id"])
    hm = normalize_hm(data.scheduled_time)
    if not hm:
        raise ApiError(400, "scheduled_time must be HH:MM (e.g. 08:00)")
    schedule_id = add_medication_schedule(
        med_id=data.med_id,
        dose_amount=data.dose_amount,
        scheduled_time=hm,
        frequency=data.frequency,
        start_date=data.start_date,
        end_date=data.end_date,
        is_active=data.is_active,
    )
    default_dt = f"{data.start_date} {hm}:00"
    log_id = create_medication_log(schedule_id=schedule_id, scheduled_datetime=default_dt, status="missed")
    return {"message": "Schedule created", "schedule_id": schedule_id, "initial_log_id": log_id}


@app.put("/schedules/<int:schedule_id>")
@login_required
def edit_schedule(schedule_id: int):
    requester_id = current_requester()
    data = parse_body(ScheduleUpdateData)
    sched = get_schedule_with_patient(schedule_id)
    if not sched:
        raise ApiError(404, "Schedule not found")
    ensure_caregiver_or_403(requester_id, sched["patient_id"])

    changes = data.model_dump(exclude_unset=True)
    if "is_active" in changes and changes["is_active"] not in (0, 1):
        raise ApiError(400, "is_active must be 0 or 1")
    if changes.get("dose_amount") is not None and changes["dose_amount"] <= 0:
        raise ApiError(400, "dose_amount must be > 0")
    if "scheduled_time" in changes:
        hm = normalize_hm(changes["scheduled_time"])
        if not hm:
            raise ApiError(400, "scheduled_time must be HH:MM (e.g. 08:00)")
        changes["scheduled_time"] = hm
    update_schedule(schedule_id, changes)
    return {"message": "Schedule updated", "schedule": get_schedule_with_patient(schedule_id)}


@app.delete("/schedules/<int:schedule_id>")
@login_required
def remove_schedule(schedule_id: int):
    requester_id = current_requester()
    sched = get_schedule_with_patient(schedule_id)
    if not sched:
        raise ApiError(404, "Schedule not found")
    ensure_caregiver_or_403(requester_id, sched["patient_id"])
    delete_schedule(schedule_id)
    return {"message": "Schedule deleted", "schedule_id": schedule_id}


@app.get("/patients/<int:patient_id>/schedule")
@login_required
def patient_schedule(patient_id: int):
    requester_id = current_requester()
    ensure_access_or_403(requester_id, patient_id)
    items = get_patient_medicines_with_schedules(patient_id)
    return {"patient_id": patient_id, "medicines": items}


@app.post("/doses/taken")
@login_required
def confirm_dose_taken():
    requester_id = current_requester()
    data = parse_body(DoseTakenData)
    log_entry = get_log_by_id(data.log_id)
    if not log_entry:
        raise ApiError(404, "Dose log not found")

    ensure_access_or_403(requester_id, log_entry["patient_id"])
    success = mark_dose_taken(data.log_id, notes=data.notes)
    if not success:
        raise ApiError(400, "Dose already marked as taken or invalid log")

    updated_log = get_log_by_id(data.log_id)
    return {
        "message": "Dose marked as taken; reminders stopped.",
        "log": updated_log,
    }


# =========================================================
# PERSON 3: Reminder & Notification System
# =========================================================
@app.post("/reminders/trigger")
@login_required
def trigger_reminder():
    requester_id = current_requester()
    data = parse_body(TriggerReminderData)
    with get_connection() as con:
        sched = con.execute(
            """
            SELECT
                ms.*,
                m.patient_id,
                m.med_name,
                m.strength,
                p.user_id AS caregiver_user_id,
                p.patient_user_id,
                p.full_name AS patient_name
            FROM medicationschedules ms
            JOIN medicines m ON ms.med_id = m.med_id
            JOIN patients p ON m.patient_id = p.patient_id
            WHERE ms.schedule_id = ?
            """,
            (data.schedule_id,),
        ).fetchone()

    if not sched:
        raise ApiError(404, "Schedule not found")

    ensure_access_or_403(requester_id, sched["patient_id"])
    dt_str = data.scheduled_datetime or f"{date.today().isoformat()} {normalize_hm(sched['scheduled_time'])}:00"
    # تجربة يدوية: بتعمل الخطوة اللي بعدها على طول من غير ما تستنى التوقيت
    # (1، 2، 3 = تذكيرات، والمرة الرابعة = تنبيه لمقدم الرعاية)
    result = process_schedule_reminder(dict(sched), dt_str, force=True)
    return result


@app.post("/reminders/run-due")
def run_due_reminders():
    triggered = run_reminder_cycle()
    return {"triggered_count": len(triggered), "results": triggered}


@app.get("/reminders/logs/<int:log_id>/status")
@login_required
def reminder_log_status(log_id: int):
    requester_id = current_requester()
    log_entry = get_log_by_id(log_id)
    if not log_entry:
        raise ApiError(404, "Dose log not found")

    ensure_access_or_403(requester_id, log_entry["patient_id"])
    attempts = get_attempts_for_log(log_id)

    with get_connection() as con:
        alerts = [
            dict(r)
            for r in con.execute("SELECT * FROM caregiver_alerts WHERE log_id = ?", (log_id,)).fetchall()
        ]

    return {
        "log_id": log_id,
        "dose_status": log_entry["status"],
        "taken_at": log_entry["taken_at"],
        "attempts_count": len(attempts),
        "max_attempts": MAX_REMINDER_ATTEMPTS,
        "attempts": attempts,
        "caregiver_alerts": alerts,
    }


@app.get("/caregivers/<int:caregiver_user_id>/alerts")
@login_required
def list_caregiver_alerts(caregiver_user_id: int):
    requester_id = current_requester()
    only_unseen = query_bool("only_unseen", False)
    if requester_id != caregiver_user_id:
        raise ApiError(403, "Not authorized to view these alerts")

    alerts = get_caregiver_alerts(caregiver_user_id, only_unseen=only_unseen)
    return {
        "caregiver_user_id": caregiver_user_id,
        "unseen_count": sum(1 for a in alerts if not a["is_seen"]),
        "alerts": alerts,
    }


@app.post("/alerts/<int:alert_id>/seen")
@login_required
def alert_seen(alert_id: int):
    requester_id = current_requester()
    alert = get_alert_by_id(alert_id)
    if not alert:
        raise ApiError(404, "Alert not found")
    if alert["caregiver_user_id"] != requester_id:
        raise ApiError(403, "Not authorized to update this alert")
    mark_alert_seen(alert_id)
    return {"message": "Alert marked as seen", "alert_id": alert_id}


@app.get("/me/notifications")
@login_required
def my_notifications():
    """إشعارات الحساب اللي عامل login (تذكيرات المريض / تنبيهات المتابع)."""
    user_id = g.user_id
    only_unread = query_bool("only_unread", False)
    items = get_user_notifications(user_id, only_unread=only_unread)
    return {"unread_count": sum(1 for n in items if not n["is_read"]), "notifications": items}


@app.post("/notifications/<int:notification_id>/read")
@login_required
def read_notification(notification_id: int):
    user_id = g.user_id
    notif = get_notification_by_id(notification_id)
    if not notif or notif["user_id"] != user_id:
        raise ApiError(404, "Notification not found")
    mark_notification_read(notification_id)
    return {"message": "Notification marked as read", "notification_id": notification_id}


@app.get("/me/patients")
@login_required
def my_patients():
    """ملفات المرضى المتاحة للحساب اللي عامل login (من غير ما نحدد role)."""
    user_id = g.user_id
    return {"patients": get_patients_visible_to(user_id)}


@app.get("/patients/<int:patient_id>/daily-summary")
@login_required
def patient_daily_summary(patient_id: int):
    """ملخص اليوم (الجرعات + حالتها + المخزون). لو اليوم هو النهارده بنتأكد إن
    لكل جرعة مستحقة النهارده سجل (log) عشان زر Taken يكون له سجل يشتغل عليه."""
    requester_id = current_requester()
    target_date = request.args.get("target_date") or None
    ensure_access_or_403(requester_id, patient_id)
    day = target_date or date.today().isoformat()

    if day == date.today().isoformat():
        with get_connection() as con:
            due = con.execute(
                """
                SELECT ms.schedule_id, ms.scheduled_time
                FROM medicationschedules ms
                JOIN medicines m ON ms.med_id = m.med_id
                WHERE m.patient_id = ? AND ms.is_active = 1
                  AND (ms.start_date IS NULL OR ms.start_date <= ?)
                  AND (ms.end_date IS NULL OR ms.end_date >= ?)
                  AND NOT EXISTS (
                      SELECT 1 FROM medicationlogs ml
                      WHERE ml.schedule_id = ms.schedule_id
                        AND substr(ml.scheduled_datetime, 1, 10) = ?
                  )
                """,
                (patient_id, day, day, day),
            ).fetchall()
        for row in due:
            hm = normalize_hm(row["scheduled_time"])
            if not hm:
                continue
            create_medication_log(
                schedule_id=row["schedule_id"],
                scheduled_datetime=f"{day} {hm}:00",
                status="missed",
            )

    return get_daily_summary(patient_id, day)


@app.get("/patients/<int:patient_id>/history")
@login_required
def patient_history(patient_id: int):
    """ملخص الالتزام لآخر N يوم (للمتابع): عدد الجرعات المأكدة / غير المؤكدة في كل يوم."""
    requester_id = current_requester()
    days = query_int("days", 7)
    ensure_access_or_403(requester_id, patient_id)
    days = max(1, min(days, 90))
    to_d = date.today()
    from_d = to_d - timedelta(days=days - 1)
    rows = get_patient_dose_history(patient_id, from_d.isoformat(), to_d.isoformat())
    total = sum(r["total"] for r in rows)
    taken = sum(r["taken"] or 0 for r in rows)
    return {
        "patient_id": patient_id,
        "from": from_d.isoformat(),
        "to": to_d.isoformat(),
        "adherence_percent": round(100 * taken / total, 1) if total else None,
        "days": rows,
    }


if __name__ == "__main__":
    init_app()
    port = int(os.environ.get("PORT", 8000))
    print(f"MediCare server: http://127.0.0.1:{port}   (اقفل الشباك ده = السيرفر يقف)")
    # use_reloader=False: عشان الـ scheduler مايشتغلش مرتين
    app.run(host="0.0.0.0", port=port, debug=False, use_reloader=False, threaded=True)


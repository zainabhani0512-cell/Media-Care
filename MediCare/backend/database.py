from datetime import datetime
from typing import Any, Dict, List, Optional
from Project_database import (
    DB_PATH,
    add_med,
    add_medication_schedule,
    add_medical_test,
    create_medication_log,
    create_notification,
    create_patient,
    create_user,
    delete_medicine,
    get_connection,
    get_patient_by_id,
    get_patient_medicines_with_schedules,
    get_patients_by_user,
    get_user_by_email,
    get_user_by_id,
    init_db,
    mark_dose_taken,
    mark_notification_read,
    update_medicine,
)


# الحقول اللي مسموح تتعدل في الموعد (update_schedule)
SCHEDULE_FIELDS = ("dose_amount", "scheduled_time", "frequency", "start_date", "end_date", "is_active")

def normalize_hm(value: Optional[str]) -> Optional[str]:
    """أي ميعاد ("8:00" / "08:00" / "8:00 " / "08:00:00") ← "HH:MM". ميعاد غلط ← None.
    مهم: نفس الجرعة لازم تتسجل بنفس المفتاح في كل حتة، وإلا Taken مايوقفش التذكيرات."""
    try:
        parts = str(value or "").strip().split(":")
        h, m = int(parts[0]), int(parts[1][:2])
    except (ValueError, IndexError):
        return None
    if not (0 <= h <= 23 and 0 <= m <= 59):
        return None
    return f"{h:02d}:{m:02d}"


def normalize_existing_times(db_path: str = DB_PATH) -> None:
    """بيظبط المواعيد القديمة اللي اتكتبت "8:00" بدل "08:00"، والسجلات بتاعتها."""
    with get_connection(db_path) as con:
        for row in con.execute("SELECT schedule_id, scheduled_time FROM medicationschedules").fetchall():
            hm = normalize_hm(row["scheduled_time"])
            if hm and hm != row["scheduled_time"]:
                con.execute("UPDATE medicationschedules SET scheduled_time = ? WHERE schedule_id = ?",
                            (hm, row["schedule_id"]))
        for row in con.execute("SELECT log_id, scheduled_datetime FROM medicationlogs").fetchall():
            dt = row["scheduled_datetime"] or ""
            day, _, rest = dt.partition(" ")
            hm = normalize_hm(rest)
            fixed = f"{day} {hm}:00" if hm else dt
            if fixed != dt:
                con.execute("UPDATE medicationlogs SET scheduled_datetime = ? WHERE log_id = ?", (fixed, row["log_id"]))


def ensure_sessions_table(db_path: str = DB_PATH) -> None:
    """جلسات الدخول بتتحفظ في الداتابيز، فإعادة تشغيل السيرفر مش بتخرّج الناس."""
    with get_connection(db_path) as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                token       TEXT PRIMARY KEY,
                user_id     INTEGER NOT NULL,
                created_at  TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
            )
        """)


def init_extended_db(db_path: str = DB_PATH) -> None:
    init_db(db_path)
    ensure_patient_user_column(db_path)
    ensure_sessions_table(db_path)
    with get_connection(db_path) as con:
        cur = con.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS reminder_attempts (
                attempt_id INTEGER PRIMARY KEY AUTOINCREMENT,
                log_id INTEGER NOT NULL,
                schedule_id INTEGER NOT NULL,
                patient_id INTEGER NOT NULL,
                attempt_number INTEGER NOT NULL CHECK (attempt_number BETWEEN 1 AND 3),
                sent_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'sent',
                FOREIGN KEY (log_id) REFERENCES medicationlogs(log_id) ON DELETE CASCADE,
                FOREIGN KEY (schedule_id) REFERENCES medicationschedules(schedule_id) ON DELETE CASCADE,
                FOREIGN KEY (patient_id) REFERENCES patients(patient_id) ON DELETE CASCADE
            );
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS caregiver_alerts (
                alert_id INTEGER PRIMARY KEY AUTOINCREMENT,
                caregiver_user_id INTEGER NOT NULL,
                patient_id INTEGER NOT NULL,
                log_id INTEGER NOT NULL,
                schedule_id INTEGER NOT NULL,
                attempts_count INTEGER NOT NULL DEFAULT 3,
                message TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (caregiver_user_id) REFERENCES users(user_id) ON DELETE CASCADE,
                FOREIGN KEY (patient_id) REFERENCES patients(patient_id) ON DELETE CASCADE,
                FOREIGN KEY (log_id) REFERENCES medicationlogs(log_id) ON DELETE CASCADE,
                FOREIGN KEY (schedule_id) REFERENCES medicationschedules(schedule_id) ON DELETE CASCADE
            );
        """)
    ensure_alert_seen_column(db_path)
    normalize_existing_times(db_path)


def ensure_alert_seen_column(db_path: str = DB_PATH) -> None:
    """عمود is_seen في caregiver_alerts: المتابع يعلّم التنبيه إنه اتشاف."""
    with get_connection(db_path) as con:
        cols = [r["name"] for r in con.execute("PRAGMA table_info(caregiver_alerts)").fetchall()]
        if "is_seen" not in cols:
            con.execute("ALTER TABLE caregiver_alerts ADD COLUMN is_seen INTEGER NOT NULL DEFAULT 0 CHECK (is_seen IN (0, 1))")


def ensure_patient_user_column(db_path: str = DB_PATH) -> None:
    """يربط حساب المريض (role=patient) بملفه: عمود patients.patient_user_id."""
    with get_connection(db_path) as con:
        cols = [r["name"] for r in con.execute("PRAGMA table_info(patients)").fetchall()]
        if "patient_user_id" not in cols:
            con.execute("ALTER TABLE patients ADD COLUMN patient_user_id INTEGER REFERENCES users(user_id)")


def get_patients_visible_to(user_id: int) -> List[Dict[str, Any]]:
    with get_connection() as con:
        rows = con.execute(
            "SELECT * FROM patients WHERE user_id = ? OR patient_user_id = ? ORDER BY patient_id",
            (user_id, user_id),
        ).fetchall()
        return [dict(r) for r in rows]


def get_log_by_id(log_id: int) -> Optional[Dict[str, Any]]:
    with get_connection() as con:
        cur = con.cursor()
        cur.execute(
            """
            SELECT
                ml.*,
                ms.med_id,
                ms.dose_amount,
                ms.scheduled_time,
                ms.frequency,
                m.patient_id,
                m.med_name,
                m.strength,
                m.remaining_quantity,
                p.user_id AS caregiver_user_id,
                p.full_name AS patient_name
            FROM medicationlogs ml
            JOIN medicationschedules ms ON ml.schedule_id = ms.schedule_id
            JOIN medicines m ON ms.med_id = m.med_id
            JOIN patients p ON m.patient_id = p.patient_id
            WHERE ml.log_id = ?
            """,
            (log_id,),
        )
        row = cur.fetchone()
        return dict(row) if row else None


def get_attempts_for_log(log_id: int) -> List[Dict[str, Any]]:
    with get_connection() as con:
        cur = con.cursor()
        cur.execute(
            "SELECT * FROM reminder_attempts WHERE log_id = ? ORDER BY attempt_number ASC",
            (log_id,),
        )
        return [dict(r) for r in cur.fetchall()]


def record_reminder_attempt(log_id: int, schedule_id: int, patient_id: int, attempt_number: int,
                            sent_at: Optional[datetime] = None) -> int:
    now_str = (sent_at or datetime.now()).strftime("%Y-%m-%d %H:%M:%S")
    with get_connection() as con:
        cur = con.cursor()
        cur.execute(
            """
            INSERT INTO reminder_attempts (log_id, schedule_id, patient_id, attempt_number, sent_at, status)
            VALUES (?, ?, ?, ?, ?, 'sent')
            """,
            (log_id, schedule_id, patient_id, attempt_number, now_str),
        )
        return cur.lastrowid


def create_caregiver_alert_if_needed(
    caregiver_user_id: int,
    patient_id: int,
    log_id: int,
    schedule_id: int,
    patient_name: str,
    med_name: str,
    attempts_count: int = 3,
) -> Optional[int]:
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    msg = (
        f"لم يتم تأكيد جرعة الدواء ({med_name}) للمريض ({patient_name}) "
        f"بعد {attempts_count} محاولات تذكير."
    )
    with get_connection() as con:
        cur = con.cursor()
        existing = cur.execute(
            "SELECT alert_id FROM caregiver_alerts WHERE log_id = ?",
            (log_id,),
        ).fetchone()
        if existing:
            return existing["alert_id"]

        cur.execute(
            """
            INSERT INTO caregiver_alerts
                (caregiver_user_id, patient_id, log_id, schedule_id, attempts_count, message, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (caregiver_user_id, patient_id, log_id, schedule_id, attempts_count, msg, now_str),
        )
        alert_id = cur.lastrowid

    create_notification(
        user_id=caregiver_user_id,
        title="تنبيه: جرعة لم تُؤكّد بعد 3 محاولات",
        message=msg,
        notif_type="general",  # التنبيه نفسه بيظهر من caregiver_alerts، مش كتذكير جرعة
        patient_id=patient_id,
    )
    return alert_id


def get_active_schedules_with_details() -> List[Dict[str, Any]]:
    with get_connection() as con:
        cur = con.cursor()
        cur.execute(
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
            WHERE ms.is_active = 1
            ORDER BY ms.schedule_id ASC
            """
        )
        return [dict(r) for r in cur.fetchall()]


def get_or_create_scheduled_log(schedule_id: int, scheduled_datetime: str) -> Dict[str, Any]:
    with get_connection() as con:
        cur = con.cursor()
        existing = cur.execute(
            "SELECT * FROM medicationlogs WHERE schedule_id = ? AND scheduled_datetime = ?",
            (schedule_id, scheduled_datetime),
        ).fetchone()
        if existing:
            return dict(existing)

    new_id = create_medication_log(
        schedule_id=schedule_id,
        scheduled_datetime=scheduled_datetime,
        status="missed",
        notes="Pending confirmation / reminder cycle",
    )
    return get_log_by_id(new_id) or {"log_id": new_id, "schedule_id": schedule_id, "status": "missed"}


# =========================================================
# إضافات: تعديل/حذف المواعيد، التنبيهات، الإشعارات
# =========================================================
def get_schedule_with_patient(schedule_id: int) -> Optional[Dict[str, Any]]:
    with get_connection() as con:
        row = con.execute(
            """
            SELECT ms.*, m.patient_id, m.med_name
            FROM medicationschedules ms
            JOIN medicines m ON ms.med_id = m.med_id
            WHERE ms.schedule_id = ?
            """,
            (schedule_id,),
        ).fetchone()
        return dict(row) if row else None



def update_schedule(schedule_id: int, changes: Dict[str, Any]) -> bool:
    """يعدّل الحقول المبعوتة بس. لو الميعاد اتغير، جرعات النهارده اللي لسه ماتأكدتش
    بتتمسح عشان تتعمل تاني بالميعاد الجديد (وبتتمسح معاها محاولات التذكير بتاعتها)."""
    fields = {k: v for k, v in changes.items() if k in SCHEDULE_FIELDS}
    if not fields:
        return get_schedule_with_patient(schedule_id) is not None
    if "scheduled_time" in fields and fields["scheduled_time"] is not None:
        fields["scheduled_time"] = fields["scheduled_time"].strip()
    old = get_schedule_with_patient(schedule_id)
    if not old:
        return False
    sets = ", ".join(f"{k} = ?" for k in fields)
    with get_connection() as con:
        cur = con.cursor()
        cur.execute(f"UPDATE medicationschedules SET {sets} WHERE schedule_id = ?", (*fields.values(), schedule_id))
        time_changed = "scheduled_time" in fields and fields["scheduled_time"] != (old["scheduled_time"] or "").strip()
        if time_changed or fields.get("is_active") == 0:
            today = datetime.now().strftime("%Y-%m-%d")
            cur.execute(
                """
                DELETE FROM medicationlogs
                WHERE schedule_id = ? AND status != 'taken'
                  AND substr(scheduled_datetime, 1, 10) >= ?
                """,
                (schedule_id, today),
            )
        return True


def delete_schedule(schedule_id: int) -> bool:
    with get_connection() as con:
        cur = con.cursor()
        cur.execute("DELETE FROM medicationschedules WHERE schedule_id = ?", (schedule_id,))
        return cur.rowcount > 0


def get_caregiver_alerts(caregiver_user_id: int, only_unseen: bool = False) -> List[Dict[str, Any]]:
    sql = """
        SELECT ca.*, p.full_name AS patient_name, m.med_name, ml.scheduled_datetime, ml.status AS dose_status
        FROM caregiver_alerts ca
        JOIN patients p ON ca.patient_id = p.patient_id
        LEFT JOIN medicationlogs ml ON ca.log_id = ml.log_id
        LEFT JOIN medicationschedules ms ON ca.schedule_id = ms.schedule_id
        LEFT JOIN medicines m ON ms.med_id = m.med_id
        WHERE ca.caregiver_user_id = ?
    """
    if only_unseen:
        sql += " AND ca.is_seen = 0"
    sql += " ORDER BY ca.alert_id DESC"
    with get_connection() as con:
        return [dict(r) for r in con.execute(sql, (caregiver_user_id,)).fetchall()]


def get_alert_by_id(alert_id: int) -> Optional[Dict[str, Any]]:
    with get_connection() as con:
        row = con.execute("SELECT * FROM caregiver_alerts WHERE alert_id = ?", (alert_id,)).fetchone()
        return dict(row) if row else None


def mark_alert_seen(alert_id: int) -> bool:
    with get_connection() as con:
        cur = con.cursor()
        cur.execute("UPDATE caregiver_alerts SET is_seen = 1 WHERE alert_id = ?", (alert_id,))
        return cur.rowcount > 0


def get_user_notifications(user_id: int, only_unread: bool = False, limit: int = 50) -> List[Dict[str, Any]]:
    sql = "SELECT * FROM notifications WHERE user_id = ?"
    if only_unread:
        sql += " AND is_read = 0"
    sql += " ORDER BY notification_id DESC LIMIT ?"
    with get_connection() as con:
        return [dict(r) for r in con.execute(sql, (user_id, limit)).fetchall()]


def get_notification_by_id(notification_id: int) -> Optional[Dict[str, Any]]:
    with get_connection() as con:
        row = con.execute("SELECT * FROM notifications WHERE notification_id = ?", (notification_id,)).fetchone()
        return dict(row) if row else None


def get_patient_dose_history(patient_id: int, from_date: str, to_date: str) -> List[Dict[str, Any]]:
    """إحصائية يومية (taken / missed / skipped) بين تاريخين، للمتابع."""
    with get_connection() as con:
        rows = con.execute(
            """
            SELECT substr(ml.scheduled_datetime, 1, 10) AS day,
                   COUNT(*) AS total,
                   SUM(ml.status = 'taken') AS taken,
                   SUM(ml.status = 'missed') AS missed,
                   SUM(ml.status = 'skipped') AS skipped
            FROM medicationlogs ml
            JOIN medicationschedules ms ON ml.schedule_id = ms.schedule_id
            JOIN medicines m ON ms.med_id = m.med_id
            WHERE m.patient_id = ? AND substr(ml.scheduled_datetime, 1, 10) BETWEEN ? AND ?
            GROUP BY day ORDER BY day
            """,
            (patient_id, from_date, to_date),
        ).fetchall()
        return [dict(r) for r in rows]


def get_user_by_email_ci(email: str) -> Optional[Dict[str, Any]]:
    """البحث بالإيميل من غير ما يفرق بين الحروف الكبيرة والصغيرة (Mona@x.com = mona@x.com)."""
    with get_connection() as con:
        row = con.execute("SELECT * FROM users WHERE lower(email) = lower(?)", (email.strip(),)).fetchone()
        return dict(row) if row else None


def link_patient_account(patient_id: int, patient_user_id: int) -> bool:
    with get_connection() as con:
        cur = con.cursor()
        cur.execute("UPDATE patients SET patient_user_id = ? WHERE patient_id = ?", (patient_user_id, patient_id))
        return cur.rowcount > 0


def get_alert_for_log(log_id: int) -> Optional[Dict[str, Any]]:
    with get_connection() as con:
        row = con.execute("SELECT * FROM caregiver_alerts WHERE log_id = ? ORDER BY alert_id LIMIT 1", (log_id,)).fetchone()
        return dict(row) if row else None

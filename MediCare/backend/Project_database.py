import sqlite3
from contextlib import contextmanager
from datetime import date, datetime
from typing import Optional, List, Dict, Any

DB_PATH = "database.db"


def _row_to_dict(row: Optional[sqlite3.Row]) -> Optional[Dict[str, Any]]:
    return dict(row) if row is not None else None


@contextmanager
def get_connection(db_path: str = DB_PATH):
    con = sqlite3.connect(db_path, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON;")
    try:
        yield con
        con.commit()
    except sqlite3.Error as e:
        con.rollback()
        raise e
    finally:
        con.close()


def init_db(db_path: str = DB_PATH) -> None:
    with get_connection(db_path) as con:
        cur = con.cursor()

        # USERS TABLE
        cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            phone TEXT,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'caregiver' CHECK (role IN ('caregiver', 'patient')),
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        """)

        # PATIENTS TABLE
        cur.execute("""
        CREATE TABLE IF NOT EXISTS patients (
            patient_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            full_name TEXT NOT NULL,
            birth_date TEXT,
            gender TEXT CHECK (gender IN ('male', 'female')),
            blood_type TEXT,
            chronic_conditions TEXT,
            notes TEXT,
            FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
        );
        """)

        # MEDICINES TABLE
        cur.execute("""
        CREATE TABLE IF NOT EXISTS medicines (
            med_id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id INTEGER NOT NULL,
            med_name TEXT NOT NULL,
            dosage_form TEXT,
            strength TEXT,
            total_quantity INTEGER NOT NULL CHECK (total_quantity > 0),
            remaining_quantity REAL NOT NULL CHECK (remaining_quantity >= 0 AND remaining_quantity <= total_quantity),
            expiry_date TEXT,
            notes TEXT,
            FOREIGN KEY (patient_id) REFERENCES patients(patient_id) ON DELETE CASCADE
        );
        """)

        # MEDICATION SCHEDULES TABLE
        cur.execute("""
        CREATE TABLE IF NOT EXISTS medicationschedules (
            schedule_id INTEGER PRIMARY KEY AUTOINCREMENT,
            med_id INTEGER NOT NULL,
            dose_amount REAL NOT NULL CHECK (dose_amount > 0),
            scheduled_time TEXT NOT NULL,
            frequency TEXT NOT NULL,
            start_date TEXT,
            end_date TEXT,
            is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (1, 0)),
            FOREIGN KEY (med_id) REFERENCES medicines(med_id) ON DELETE CASCADE
        );
        """)

        # MEDICATION LOGS TABLE
        cur.execute("""
        CREATE TABLE IF NOT EXISTS medicationlogs (
            log_id INTEGER PRIMARY KEY AUTOINCREMENT,
            schedule_id INTEGER NOT NULL,
            scheduled_datetime TEXT NOT NULL,
            taken_at TEXT,
            status TEXT NOT NULL CHECK (status IN ('taken', 'missed', 'skipped')),
            notes TEXT,
            FOREIGN KEY (schedule_id) REFERENCES medicationschedules(schedule_id) ON DELETE CASCADE
        );
        """)

        # NOTIFICATIONS TABLE
        cur.execute("""
        CREATE TABLE IF NOT EXISTS notifications (
            notification_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            patient_id INTEGER,
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            type TEXT NOT NULL CHECK (type IN ('dose_reminder', 'low_stock', 'test_reminder', 'general')),
            is_read INTEGER NOT NULL DEFAULT 0 CHECK (is_read IN (1, 0)),
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
            FOREIGN KEY (patient_id) REFERENCES patients(patient_id) ON DELETE SET NULL
        );
        """)

        # MEDICAL TESTS TABLE
        cur.execute("""
        CREATE TABLE IF NOT EXISTS medicaltests (
            test_id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id INTEGER NOT NULL,
            test_name TEXT NOT NULL,
            test_date TEXT NOT NULL,
            result_value TEXT,
            normal_range TEXT,
            file_path TEXT,
            notes TEXT,
            FOREIGN KEY (patient_id) REFERENCES patients(patient_id) ON DELETE CASCADE
        );
        """)

        cur.execute("CREATE INDEX IF NOT EXISTS idx_patients_user ON patients(user_id);")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_medicines_patient ON medicines(patient_id);")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_schedules_medicine ON medicationschedules(med_id);")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_logs_schedule_dt ON medicationlogs(schedule_id, scheduled_datetime);")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_notifications_user_read ON notifications(user_id, is_read);")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_tests_patient_date ON medicaltests(patient_id, test_date);")


# USER CRUD
def create_user(
    full_name: str,
    email: str,
    password_hash: str,
    phone: Optional[str] = None,
    role: str = "caregiver",
) -> Optional[int]:
    try:
        with get_connection() as con:
            cur = con.cursor()
            cur.execute(
                """
                INSERT INTO users (full_name, email, password_hash, phone, role)
                VALUES (?, ?, ?, ?, ?);
                """,
                (full_name.strip(), email.lower().strip(), password_hash, phone, role),
            )
            return cur.lastrowid
    except sqlite3.IntegrityError:
        return None


def get_user_by_email(email: str) -> Optional[Dict[str, Any]]:
    with get_connection() as con:
        cur = con.cursor()
        cur.execute("SELECT * FROM users WHERE email = ?", (email.lower().strip(),))
        return _row_to_dict(cur.fetchone())


def get_user_by_id(user_id: int) -> Optional[Dict[str, Any]]:
    with get_connection() as con:
        cur = con.cursor()
        cur.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        return _row_to_dict(cur.fetchone())


# PATIENTS
def create_patient(
    user_id: int,
    full_name: str,
    birth_date: Optional[str] = None,
    gender: Optional[str] = None,
    blood_type: Optional[str] = None,
    chronic_conditions: Optional[str] = None,
    notes: Optional[str] = None,
) -> int:
    with get_connection() as con:
        cur = con.cursor()
        cur.execute(
            """
            INSERT INTO patients (user_id, full_name, birth_date, gender, blood_type, chronic_conditions, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, full_name, birth_date, gender, blood_type, chronic_conditions, notes),
        )
        return cur.lastrowid


def get_patients_by_user(user_id: int) -> List[Dict[str, Any]]:
    with get_connection() as con:
        cur = con.cursor()
        cur.execute("SELECT * FROM patients WHERE user_id = ? ORDER BY patient_id", (user_id,))
        return [dict(row) for row in cur.fetchall()]


def get_patient_by_id(patient_id: int) -> Optional[Dict[str, Any]]:
    with get_connection() as con:
        cur = con.cursor()
        cur.execute("SELECT * FROM patients WHERE patient_id = ?", (patient_id,))
        return _row_to_dict(cur.fetchone())


# MEDICATIONS AND SCHEDULES
def add_med(
    patient_id: int,
    med_name: str,
    total_quantity: int,
    dosage_form: Optional[str] = None,
    strength: Optional[str] = None,
    remaining_quantity: Optional[float] = None,
    expiry_date: Optional[str] = None,
    notes: Optional[str] = None,
) -> int:
    rem_qty = total_quantity if remaining_quantity is None else remaining_quantity
    with get_connection() as con:
        cur = con.cursor()
        cur.execute(
            """
            INSERT INTO medicines (patient_id, med_name, dosage_form, strength, total_quantity, remaining_quantity, expiry_date, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (patient_id, med_name, dosage_form, strength, total_quantity, rem_qty, expiry_date, notes),
        )
        return cur.lastrowid


def update_medicine(
    med_id: int,
    patient_id: int,
    med_name: str,
    total_quantity: int,
    dosage_form: Optional[str] = None,
    strength: Optional[str] = None,
    remaining_quantity: Optional[float] = None,
    expiry_date: Optional[str] = None,
    notes: Optional[str] = None,
) -> bool:
    rem_qty = total_quantity if remaining_quantity is None else remaining_quantity
    with get_connection() as con:
        cur = con.cursor()
        cur.execute(
            """
            UPDATE medicines
            SET patient_id = ?, med_name = ?, dosage_form = ?, strength = ?, total_quantity = ?, remaining_quantity = ?, expiry_date = ?, notes = ?
            WHERE med_id = ?
            """,
            (patient_id, med_name, dosage_form, strength, total_quantity, rem_qty, expiry_date, notes, med_id),
        )
        return cur.rowcount > 0


def delete_medicine(med_id: int) -> bool:
    with get_connection() as con:
        cur = con.cursor()
        cur.execute("DELETE FROM medicines WHERE med_id = ?", (med_id,))
        return cur.rowcount > 0


def add_medication_schedule(
    med_id: int,
    dose_amount: float,
    scheduled_time: str,
    frequency: str,
    start_date: str,
    end_date: Optional[str] = None,
    is_active: int = 1,
) -> int:
    with get_connection() as con:
        cur = con.cursor()
        cur.execute(
            """
            INSERT INTO medicationschedules
                (med_id, dose_amount, scheduled_time, frequency, start_date, end_date, is_active)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (med_id, dose_amount, scheduled_time.strip(), frequency.strip(), start_date, end_date, is_active),
        )
        return cur.lastrowid


def get_patient_medicines_with_schedules(patient_id: int) -> List[Dict[str, Any]]:
    with get_connection() as con:
        cur = con.cursor()
        cur.execute("SELECT * FROM medicines WHERE patient_id = ? ORDER BY med_id", (patient_id,))
        medicines = [dict(row) for row in cur.fetchall()]

        for med in medicines:
            cur.execute(
                """
                SELECT * FROM medicationschedules
                WHERE med_id = ?
                ORDER BY scheduled_time
                """,
                (med["med_id"],),
            )
            med["schedules"] = [dict(s) for s in cur.fetchall()]

        return medicines


# MEDICATION LOGS AND DAILY SUMMARY
def create_medication_log(
    schedule_id: int,
    scheduled_datetime: str,
    status: str = "missed",
    taken_at: Optional[str] = None,
    notes: Optional[str] = None,
) -> int:
    with get_connection() as con:
        cur = con.cursor()
        cur.execute(
            """
            INSERT INTO medicationlogs (schedule_id, scheduled_datetime, taken_at, status, notes)
            VALUES (?, ?, ?, ?, ?)
            """,
            (schedule_id, scheduled_datetime, taken_at, status, notes),
        )
        return cur.lastrowid


def mark_dose_taken(log_id: int, notes: Optional[str] = None) -> bool:
    with get_connection() as con:
        cur = con.cursor()
        cur.execute(
            """
            SELECT ml.status, ms.dose_amount, m.med_id, m.remaining_quantity
            FROM medicationlogs ml
            JOIN medicationschedules ms ON ml.schedule_id = ms.schedule_id
            JOIN medicines m ON ms.med_id = m.med_id
            WHERE ml.log_id = ?
            """,
            (log_id,),
        )
        record = cur.fetchone()
        if not record or record["status"] == "taken":
            return False

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cur.execute(
            """
            UPDATE medicationlogs
            SET status = 'taken', taken_at = ?, notes = COALESCE(?, notes)
            WHERE log_id = ?
            """,
            (now_str, notes, log_id),
        )

        new_remaining = max(0.0, float(record["remaining_quantity"]) - float(record["dose_amount"]))
        cur.execute(
            """
            UPDATE medicines
            SET remaining_quantity = ?
            WHERE med_id = ?
            """,
            (new_remaining, record["med_id"]),
        )
        return True


def get_daily_summary(patient_id: int, target_date: str) -> Dict[str, Any]:
    with get_connection() as con:
        cur = con.cursor()
        cur.execute(
            """
            SELECT
                ml.log_id,
                ml.schedule_id,
                ml.scheduled_datetime,
                ml.taken_at,
                ml.status,
                ml.notes,
                ms.dose_amount,
                ms.scheduled_time,
                m.med_id,
                m.med_name,
                m.strength
            FROM medicationlogs ml
            JOIN medicationschedules ms ON ml.schedule_id = ms.schedule_id
            JOIN medicines m ON ms.med_id = m.med_id
            WHERE m.patient_id = ? AND substr(ml.scheduled_datetime, 1, 10) = ?
            ORDER BY ml.scheduled_datetime ASC
            """,
            (patient_id, target_date),
        )
        logs = [dict(row) for row in cur.fetchall()]

        cur.execute(
            """
            SELECT med_id, med_name, strength, total_quantity, remaining_quantity, expiry_date
            FROM medicines
            WHERE patient_id = ?
            ORDER BY med_id
            """,
            (patient_id,),
        )
        medicines_stock = [dict(row) for row in cur.fetchall()]

        return {
            "patient_id": patient_id,
            "date": target_date,
            "total_logs": len(logs),
            "taken_count": sum(1 for item in logs if item["status"] == "taken"),
            "missed_count": sum(1 for item in logs if item["status"] == "missed"),
            "skipped_count": sum(1 for item in logs if item["status"] == "skipped"),
            "logs": logs,
            "medicines_stock": medicines_stock,
        }


# NOTIFICATIONS AND MEDICAL TESTS
def create_notification(
    user_id: int,
    title: str,
    message: str,
    notif_type: str = "general",
    patient_id: Optional[int] = None,
) -> int:
    with get_connection() as con:
        cur = con.cursor()
        cur.execute(
            """
            INSERT INTO notifications (user_id, patient_id, title, message, type, is_read)
            VALUES (?, ?, ?, ?, ?, 0)
            """,
            (user_id, patient_id, title.strip(), message.strip(), notif_type),
        )
        return cur.lastrowid


def mark_notification_read(notification_id: int) -> bool:
    with get_connection() as con:
        cur = con.cursor()
        cur.execute("UPDATE notifications SET is_read = 1 WHERE notification_id = ?", (notification_id,))
        return cur.rowcount > 0


def add_medical_test(
    patient_id: int,
    test_name: str,
    test_date: str,
    result_value: Optional[str] = None,
    normal_range: Optional[str] = None,
    file_path: Optional[str] = None,
    notes: Optional[str] = None,
) -> int:
    with get_connection() as con:
        cur = con.cursor()
        cur.execute(
            """
            INSERT INTO medicaltests
                (patient_id, test_name, test_date, result_value, normal_range, file_path, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (patient_id, test_name.strip(), test_date, result_value, normal_range, file_path, notes),
        )
        return cur.lastrowid


if __name__ == "__main__":
    init_db()
    today = date.today().isoformat()

    uid = create_user("caregiver ahmed", "ahmed@medicare.local", "hashed_pw", phone="01000000000", role="caregiver")
    if uid:
        pid = create_patient(uid, "patient mona", birth_date="1985-05-12", gender="female", blood_type="O+")
        mid = add_med(pid, "concor", total_quantity=30, dosage_form="tablets", strength="5mg")
        sid = add_medication_schedule(mid, dose_amount=0.5, scheduled_time="08:00", frequency="daily", start_date=today)
        lid = create_medication_log(sid, f"{today} 08:00:00", status="missed")
        mark_dose_taken(lid, notes="taken after breakfast")
        create_notification(uid, "dose confirmed", "mona took concor 5mg", notif_type="dose_reminder", patient_id=pid)
        add_medical_test(pid, "cbc", today, result_value="13.5 g/dl", normal_range="12.0 - 16.0")
        print("daily summary:", get_daily_summary(pid, today))
    else:
        print("database initialized.")
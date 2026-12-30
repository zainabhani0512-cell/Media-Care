-- =====================================================================
-- MediCare — Database Schema (SQLite)
-- Person 4: Database Design & Structure
--
-- ده نفس الـ schema اللي الـ backend بيعمله تلقائياً لما يشتغل
-- (Project_database.init_db + database.init_extended_db).
-- إنشاء داتابيز فاضية يدوياً:   sqlite3 database.db < schema.sql
-- =====================================================================

PRAGMA foreign_keys = ON;

-- ---------------------------------------------------------------------
-- 1) users: كل الحسابات (مقدم رعاية / مريض)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    user_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name      TEXT NOT NULL,
    email          TEXT NOT NULL UNIQUE,
    phone          TEXT,
    password_hash  TEXT NOT NULL,
    role           TEXT NOT NULL DEFAULT 'caregiver' CHECK (role IN ('caregiver', 'patient')),
    created_at     TEXT DEFAULT CURRENT_TIMESTAMP
);

-- ---------------------------------------------------------------------
-- 2) patients: ملف المريض
--    user_id          = مقدم الرعاية صاحب الملف (هو اللي يضيف ويعدّل ويحذف الأدوية)
--    patient_user_id  = حساب المريض نفسه (role = patient) لو مربوط — اختياري
--    (الجدولين دول مع بعض بيقوموا بدور caregiver_links اللي في البروشور)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS patients (
    patient_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id             INTEGER NOT NULL,
    full_name           TEXT NOT NULL,
    birth_date          TEXT,
    gender              TEXT CHECK (gender IN ('male', 'female')),
    blood_type          TEXT,
    chronic_conditions  TEXT,
    notes               TEXT,
    patient_user_id     INTEGER REFERENCES users(user_id),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

-- ---------------------------------------------------------------------
-- 3) medicines: أدوية المريض والمخزون
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS medicines (
    med_id              INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id          INTEGER NOT NULL,
    med_name            TEXT NOT NULL,
    dosage_form         TEXT,
    strength            TEXT,
    total_quantity      INTEGER NOT NULL CHECK (total_quantity > 0),
    remaining_quantity  REAL NOT NULL CHECK (remaining_quantity >= 0 AND remaining_quantity <= total_quantity),
    expiry_date         TEXT,
    notes               TEXT,
    FOREIGN KEY (patient_id) REFERENCES patients(patient_id) ON DELETE CASCADE
);

-- ---------------------------------------------------------------------
-- 4) medicationschedules: مواعيد الجرعات (الميعاد + الكمية + التكرار)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS medicationschedules (
    schedule_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    med_id          INTEGER NOT NULL,
    dose_amount     REAL NOT NULL CHECK (dose_amount > 0),
    scheduled_time  TEXT NOT NULL,              -- "HH:MM"
    frequency       TEXT NOT NULL,              -- مثال: daily
    start_date      TEXT,
    end_date        TEXT,
    is_active       INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (1, 0)),
    FOREIGN KEY (med_id) REFERENCES medicines(med_id) ON DELETE CASCADE
);

-- ---------------------------------------------------------------------
-- 5) medicationlogs: سجل كل جرعة (اتأكدت ولا لأ) — intake_logs في البروشور
--    status = 'missed' معناها "لم يتم تأكيدها" مش إن المريض أكيد ماخدهاش
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS medicationlogs (
    log_id              INTEGER PRIMARY KEY AUTOINCREMENT,
    schedule_id         INTEGER NOT NULL,
    scheduled_datetime  TEXT NOT NULL,          -- "YYYY-MM-DD HH:MM:SS"
    taken_at            TEXT,
    status              TEXT NOT NULL CHECK (status IN ('taken', 'missed', 'skipped')),
    notes               TEXT,
    FOREIGN KEY (schedule_id) REFERENCES medicationschedules(schedule_id) ON DELETE CASCADE
);

-- ---------------------------------------------------------------------
-- 6) reminder_attempts: محاولات التذكير لكل جرعة (حد أقصى 3)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS reminder_attempts (
    attempt_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    log_id          INTEGER NOT NULL,
    schedule_id     INTEGER NOT NULL,
    patient_id      INTEGER NOT NULL,
    attempt_number  INTEGER NOT NULL CHECK (attempt_number BETWEEN 1 AND 3),
    sent_at         TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'sent',
    FOREIGN KEY (log_id) REFERENCES medicationlogs(log_id) ON DELETE CASCADE,
    FOREIGN KEY (schedule_id) REFERENCES medicationschedules(schedule_id) ON DELETE CASCADE,
    FOREIGN KEY (patient_id) REFERENCES patients(patient_id) ON DELETE CASCADE
);

-- ---------------------------------------------------------------------
-- 7) caregiver_alerts: تنبيه لمقدم الرعاية بعد 3 محاولات من غير تأكيد
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS caregiver_alerts (
    alert_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    caregiver_user_id  INTEGER NOT NULL,
    patient_id         INTEGER NOT NULL,
    log_id             INTEGER NOT NULL,
    schedule_id        INTEGER NOT NULL,
    attempts_count     INTEGER NOT NULL DEFAULT 3,
    message            TEXT NOT NULL,
    created_at         TEXT NOT NULL,
    is_seen            INTEGER NOT NULL DEFAULT 0 CHECK (is_seen IN (0, 1)),
    FOREIGN KEY (caregiver_user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    FOREIGN KEY (patient_id) REFERENCES patients(patient_id) ON DELETE CASCADE,
    FOREIGN KEY (log_id) REFERENCES medicationlogs(log_id) ON DELETE CASCADE,
    FOREIGN KEY (schedule_id) REFERENCES medicationschedules(schedule_id) ON DELETE CASCADE
);

-- ---------------------------------------------------------------------
-- 8) notifications: إشعارات الحسابات (تذكير المريض / تنبيه المتابع / مخزون قليل)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS notifications (
    notification_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id          INTEGER NOT NULL,
    patient_id       INTEGER,
    title            TEXT NOT NULL,
    message          TEXT NOT NULL,
    type             TEXT NOT NULL CHECK (type IN ('dose_reminder', 'low_stock', 'test_reminder', 'general')),
    is_read          INTEGER NOT NULL DEFAULT 0 CHECK (is_read IN (1, 0)),
    created_at       TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    FOREIGN KEY (patient_id) REFERENCES patients(patient_id) ON DELETE SET NULL
);

-- ---------------------------------------------------------------------
-- 9) medicaltests: التحاليل (موجود في التصميم، مش مستخدم في الـ APIs لسه)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS medicaltests (
    test_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id    INTEGER NOT NULL,
    test_name     TEXT NOT NULL,
    test_date     TEXT NOT NULL,
    result_value  TEXT,
    normal_range  TEXT,
    file_path     TEXT,
    notes         TEXT,
    FOREIGN KEY (patient_id) REFERENCES patients(patient_id) ON DELETE CASCADE
);

-- ---------------------------------------------------------------------
-- 10) sessions: جلسات الدخول (token) — عشان إعادة تشغيل السيرفر ماتخرّجش حد
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sessions (
    token       TEXT PRIMARY KEY,
    user_id     INTEGER NOT NULL,
    created_at  TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

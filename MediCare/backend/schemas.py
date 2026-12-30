from typing import Optional
from pydantic import BaseModel


# --- Person 1: Auth & Patients ---
class RegisterData(BaseModel):
    full_name: str
    email: str
    password: str
    phone: Optional[str] = None
    role: str = "caregiver"  # "caregiver" or "patient"


class LoginData(BaseModel):
    email: str
    password: str


class UpdateProfileData(BaseModel):
    full_name: Optional[str] = None
    phone: Optional[str] = None
    password: Optional[str] = None


class PatientLinkData(BaseModel):
    caregiver_user_id: Optional[int] = None  # اختياري: بيتاخد من الـ token
    full_name: str
    birth_date: Optional[str] = None
    gender: Optional[str] = None
    blood_type: Optional[str] = None
    chronic_conditions: Optional[str] = None
    notes: Optional[str] = None
    patient_email: Optional[str] = None  # إيميل حساب المريض (role=patient) لربطه بالملف


class PatientAccountLinkData(BaseModel):
    patient_email: str


# --- Person 2: Medicines, Schedules & Taken ---
class MedicineCreateData(BaseModel):
    patient_id: int
    med_name: str
    total_quantity: int
    dosage_form: Optional[str] = None
    strength: Optional[str] = None
    remaining_quantity: Optional[float] = None
    expiry_date: Optional[str] = None
    notes: Optional[str] = None


class MedicineUpdateData(BaseModel):
    patient_id: int
    med_name: str
    total_quantity: int
    dosage_form: Optional[str] = None
    strength: Optional[str] = None
    remaining_quantity: Optional[float] = None
    expiry_date: Optional[str] = None
    notes: Optional[str] = None


class ScheduleCreateData(BaseModel):
    med_id: int
    dose_amount: float
    scheduled_time: str  # مثال: "08:00"
    frequency: str = "daily"
    start_date: str
    end_date: Optional[str] = None
    is_active: int = 1


class ScheduleUpdateData(BaseModel):
    """كل الحقول اختيارية: اللي يتبعت بس هو اللي يتعدل."""
    dose_amount: Optional[float] = None
    scheduled_time: Optional[str] = None
    frequency: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    is_active: Optional[int] = None


class DoseTakenData(BaseModel):
    log_id: int
    notes: Optional[str] = None


# --- Person 3: Reminders ---
class TriggerReminderData(BaseModel):
    schedule_id: int
    scheduled_datetime: Optional[str] = None  # مثال: "2026-12-10 08:00:00"

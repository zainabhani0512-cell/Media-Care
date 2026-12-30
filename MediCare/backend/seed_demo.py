"""يمسح database.db ويعمل داتا تجريبية جاهزة للتجربة.
التشغيل:  python seed_demo.py
حسابات التجربة (الباسورد 1234):
  مقدم رعاية: ahmed@medicare.local
  مريض:       mona@medicare.local   (مربوطة بملف "منى محمود")
"""
import os

if os.path.exists("database.db"):
    os.remove("database.db")

from datetime import date, timedelta
from database import init_extended_db
from Project_database import (add_med, add_medication_schedule, create_patient, create_user,
                              get_connection)
from security import hash_password

init_extended_db()
pw = hash_password("1234")
caregiver = create_user("أحمد", "ahmed@medicare.local", pw, "01000000000", "caregiver")
patient_user = create_user("منى", "mona@medicare.local", pw, "01111111111", "patient")
pid = create_patient(caregiver, "منى محمود", birth_date="1985-05-12", gender="female", blood_type="O+")
with get_connection() as con:
    con.execute("UPDATE patients SET patient_user_id = ? WHERE patient_id = ?", (patient_user, pid))

start = (date.today() - timedelta(days=3)).isoformat()
meds = [
    ("Concor", "tablets", "5mg", 30, 22.5, None, [("08:00", 0.5)]),
    ("Glucophage", "tablets", "500mg", 60, 8, (date.today() + timedelta(days=20)).isoformat(),
     [("09:00", 1), ("21:00", 1)]),
    ("Omega 3", "capsules", "1000mg", 40, 35, None, [("14:00", 1)]),
]
for name, form, strength, total, rem, exp, scheds in meds:
    mid = add_med(pid, name, total, form, strength, rem, exp)
    for t, amt in scheds:
        add_medication_schedule(mid, amt, t, "daily", start)
print("تم. الحسابات: ahmed@medicare.local / mona@medicare.local — الباسورد 1234")

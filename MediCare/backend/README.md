# MediCare Backend API — Flask (Persons 1, 2 & 3)

هذا المجلد يحتوي على الـ Backend الخاص بمشروع **MediCare** والمربوط بقاعدة بيانات SQLite الخاصة بفريق الداتا (`database.db` و `Project_database.py`).

## 1. هيكل الملفات
- `Project_database.py` & `database.db`: قاعدة البيانات ودوال الوصول الأساسية من فريق الداتا.
- `database.py`: جداول متابعة محاولات التذكير وتنبيهات مقدم الرعاية، ودوال تعديل/حذف المواعيد والتنبيهات والإشعارات.
- `security.py`: تشفير كلمات المرور وإدارة الـ Tokens.
- `schemas.py`: شكل البيانات المطلوبة في كل طلب (Pydantic)، والتحقق منها بيتم في `parse_body` (لو غلط ← 422).
- `scheduler.py`: نظام التذكيرات التلقائي (حتى 3 محاولات كل 10 دقائق، الإيقاف عند التأكيد، وتنبيه مقدم الرعاية).
- `main.py`: تطبيق Flask وكل نقاط الاتصال (Endpoints).
- `errors.py`: شكل موحد للأخطاء: أي خطأ بيرجع `{"detail": "..."}` مع كود الحالة.
- `seed_demo.py`: يعمل داتابيز جديدة ببيانات تجريبية.
- `tests/test_api.py`: اختبارات Pytest.
- `../database/`: تسليم Person 4 — `ERD.png` / `ERD.svg` + `schema.sql`.

## 2. خطوات التشغيل
1. تثبيت المكتبات:
   ```bash
   py -m pip install -r ../requirements.txt
   ```
2. (اختياري) بيانات تجريبية — بتمسح `database.db` القديمة:
   ```bash
   py seed_demo.py
   ```
   الحسابات (الباسورد `1234`): مقدم رعاية `ahmed@medicare.local` — مريض `mona@medicare.local`
3. تشغيل السيرفر:
   ```bash
   py main.py
   ```
   بيشتغل على `0.0.0.0:8000`، فالأجهزة التانية على نفس الشبكة تقدر توصله. (`PORT=9000 py main.py` لتغيير البورت.)
4. التجربة: http://127.0.0.1:8000/ بيعرض قايمة بكل الـ endpoints.
   للتجربة اليدوية استخدم Postman أو Thunder Client: اعمل `POST /login`، انسخ الـ `access_token`،
   وابعته في header اسمه `Authorization` قيمته `Bearer <الـ token>`.
5. الاختبارات:
   ```bash
   py -m pytest -q
   ```
   (بتشتغل على داتابيز مؤقتة ومش بتلمس `database.db`.)

> داتابيز قديمة؟ مش لازم تتمسح: الأعمدة الجديدة (`patients.patient_user_id` و `caregiver_alerts.is_seen`) بتتضاف لوحدها أول ما السيرفر يشتغل.

## 3. الصلاحيات
| العملية | مقدم الرعاية (صاحب ملف المريض) | المريض (حسابه مربوط بالملف) | أي حد تاني |
|---|---|---|---|
| عرض الأدوية والمواعيد والملخص اليومي | ✅ | ✅ | ❌ 403 |
| إضافة / تعديل / حذف دواء | ✅ | ❌ 403 | ❌ 403 |
| إضافة / تعديل / حذف موعد | ✅ | ❌ 403 | ❌ 403 |
| تأكيد جرعة (Taken) | ✅ | ✅ | ❌ 403 |
| عرض التنبيهات وتعليمها "اتشافت" | ✅ (تنبيهاته بس) | ❌ | ❌ |
| إضافة مريض / ربط ملف بحساب مريض | ✅ | ❌ | ❌ |

**الهوية بتيجي من الـ token:** كل الـ endpoints دي محتاجة `Authorization: Bearer <token>`. الـ `requester_id`
لسه مقبول في الـ query عشان الكود القديم، بس لو اتبعت لازم يطابق صاحب الـ token (وإلا 403)،
فمحدش يقدر ينتحل شخصية حد تاني بكتابة رقمه.

## 4. الـ Endpoints
كل الـ endpoints محتاجة `Authorization: Bearer <token>` من `/login` (الـ decorator اسمه `login_required`)، ما عدا `/` و`/register` و`/login` و`/logout` و`/reminders/run-due`.

**Person 1 — Auth & Users**
- `POST /register` — بيتأكد من الإيميل (ومش بيفرق بين الحروف الكبيرة والصغيرة)، والباسورد 4 حروف على الأقل
- `POST /login` — `POST /logout`
- `GET /me` — `PUT /me`
- `POST /link-patient` — مقدم الرعاية يعمل ملف مريض (+ `patient_email` اختياري لربط حساب المريض)
- `POST /patients/{patient_id}/link-account` 🆕 — ربط ملف مريض موجود بحساب مريض بالإيميل `{"patient_email": "..."}`
- `GET /caregivers/{caregiver_user_id}/patients`
- `GET /patients/{patient_id}/access`
- `GET /me/patients` — ملفات المرضى المتاحة للحساب

**Person 2 — Medicines & Schedules** (الإضافة والتعديل والحذف لمقدم الرعاية بس)
- `POST /medicines` — `PUT /medicines/{med_id}` — `DELETE /medicines/{med_id}`
- `POST /schedules`
- `PUT /schedules/{schedule_id}` 🆕 — بتبعت الحقول اللي عايز تغيرها بس (`dose_amount`, `scheduled_time`, `frequency`, `start_date`, `end_date`, `is_active`). لو الميعاد اتغير أو الموعد اتوقف (`is_active=0`)، جرعات النهارده اللي لسه ماتأكدتش بتتمسح وتتعمل تاني بالميعاد الجديد.
- `DELETE /schedules/{schedule_id}` 🆕 — بيمسح الموعد وسجلاته. لو عايز توقفه وتحتفظ بالسجل استخدم `PUT` بـ `is_active: 0`.
- `GET /patients/{patient_id}/schedule` — الأدوية ومواعيدها
- `GET /patients/{patient_id}/daily-summary?target_date=` — جرعات اليوم وحالتها والمخزون
- `POST /doses/taken`

**Person 3 — Reminders & Alerts**
- `POST /reminders/trigger` — `POST /reminders/run-due`
- `GET /reminders/logs/{log_id}/status`
- `GET /caregivers/{id}/alerts?only_unseen=` — فيها `unseen_count` واسم المريض والدواء
- `POST /alerts/{alert_id}/seen` 🆕
- `GET /me/notifications?only_unread=` 🆕 — تذكيرات المريض / إشعارات المتابع
- `POST /notifications/{id}/read` 🆕

**للمتابع**
- `GET /patients/{patient_id}/history?days=7` 🆕 — نسبة الالتزام وعدد الجرعات المؤكدة/غير المؤكدة لكل يوم

## 5. ملاحظات
- **التذكيرات (`scheduler.py`):** السيرفر بيشيّك كل `CHECK_EVERY_SECONDS = 60` ثانية. تذكير أول وقت الميعاد، وتاني وتالت كل `REMINDER_INTERVAL_MINUTES = 10` دقايق من آخر تذكير، وتنبيه لمقدم الرعاية بعد 10 دقايق من التالت لو مفيش تأكيد.
- التذكيرات (`notifications`) بتروح لحساب المريض لو مربوط، وإلا لمقدم الرعاية. التنبيه بيروح لمقدم الرعاية دايماً.
- `POST /reminders/trigger` للتجربة اليدوية: كل ضغطة بتعمل الخطوة اللي بعدها على طول (1، 2، 3 تذكيرات، والرابعة تنبيه).
- جلسات الدخول محفوظة في جدول `sessions`، فإعادة تشغيل السيرفر مش بتخرّج حد.
- المواعيد بتتحفظ دايماً `HH:MM` (لو اتبعت `8:00` بتتحفظ `08:00`)، والمواعيد القديمة بتتظبط لوحدها.
- `missed` في `medicationlogs` معناها "لم يتم تأكيدها"، مش إن المريض أكيد ماخدش الدوا.

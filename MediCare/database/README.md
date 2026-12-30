# MediCare — Database Docs (Person 4)

- `ERD.png` / `ERD.svg`: رسمة الـ ERD (9 جداول + العلاقات). الـ SVG بيكبر من غير ما يبوظ، فاستخدمه في التقرير.
- `schema.sql`: سكريبت إنشاء الداتابيز كاملة. بيدي نفس الجداول والأعمدة والعلاقات اللي الـ backend بيعملها لوحده (اتأكدنا إنهم متطابقين).

## الجداول (مقارنة بأسماء البروشور)
| البروشور | الاسم الفعلي في الكود |
|---|---|
| users | `users` |
| caregiver_links | مفيش جدول منفصل: `patients.user_id` (مقدم الرعاية) + `patients.patient_user_id` (حساب المريض) |
| medications | `medicines` |
| medication_schedules | `medicationschedules` |
| intake_logs | `medicationlogs` |
| — | `reminder_attempts` (محاولات التذكير الثلاثة) |
| — | `caregiver_alerts` (تنبيه المتابع بعد 3 محاولات) |
| — | `notifications` |
| — | `medicaltests` (موجود ومش مستخدم في الـ APIs) |
| — | `sessions` (جلسات الدخول، عشان إعادة تشغيل السيرفر ماتخرّجش حد) |

لازم البروشور والتقرير يستخدموا الأسماء الفعلية، أو تعدّلوا جدول البروشور.

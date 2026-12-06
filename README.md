# پرشین‌سکیور | PersianSecure

سامانه نظارت تصویری ابری (VSaaS) به سبک Genetec Security Center و Milestone XProtect،
به زبان فارسی (RTL) با Django + React. این نسخه، «هستهٔ VMS» است: مدیریت دوربین،
نمای زنده، ضبط و بازپخش، رویدادها/هشدارها، کاربران و نقش‌ها (RBAC) و داشبورد فارسی.

> A Persian, RTL Video-Surveillance-as-a-Service platform (Genetec/Milestone-style),
> built with Django + React. This release is the **Core VMS foundation**.
> Data model and ffmpeg/ONVIF concepts are inspired by the open-source **Shinobi** NVR.

---

## ویژگی‌ها | Features
- 🎥 **مدیریت دوربین**: RTSP و کشف/دریافت اطلاعات از طریق ONVIF، آزمایش اتصال، PTZ.
- 🟩 **نمای زنده**: شبکهٔ ۱/۴/۹/۱۶ با پخش کم‌تأخیر WebRTC (WHEP) و fallback به HLS.
- ⏺ **ضبط و بازپخش**: حالت‌های پیوسته/حرکتی/زمان‌بندی‌شده، نگهداری خودکار، خروجی گرفتن (Export).
- 🚨 **رویدادها و هشدارها**: فید زندهٔ WebSocket، تأیید/رفع، شدت‌بندی.
- 👥 **کاربران و نقش‌ها**: کنترل دسترسی مبتنی بر نقش + گزارش ممیزی (Audit).
- 📊 **داشبورد فارسی**: شاخص‌ها، وضعیت دوربین‌ها، نمودار رویدادها.
- 🌐 چندسازمانی (Multi-tenant)، رابط کاملاً راست‌به‌چپ با فونت وزیرمتن.

### ماژول‌های پیشرفته (فاز ۲) | Advanced modules (phase 2)
- 🔍 **تحلیل تصویر**: پلاک‌خوان (ALPR)، تشخیص شیء و حرکت با موتور تشخیص افزونه‌ای، فهرست پلاک‌های تحت نظر.
- 🚪 **کنترل تردد**: درها (باز/قفل)، دارندگان کارت و اعتبارنامه‌ها، رویدادهای تردد.
- 🗺️ **نقشه‌ها**: بارگذاری پلان و قراردادن نشانگر دوربین/در روی نقشه.
- 🌐 **فدراسیون چندسروری**: اتصال و همگام‌سازی دوربین‌های سایت‌های دیگر.
- ⚖️ **مدیریت مدارک**: پرونده‌ها، زنجیرهٔ حفاظت (custody) و بررسی صحت با SHA256.
> قوانین نرم‌افزاری حرکت، عبور از خط، تغییر شیء و قطع تصویر در «تعریف قوانین» در دسترس‌اند. پلاک‌خوان ایران با مدل محلی ONNX اجرا می‌شود.

## معماری | Architecture
```
React (Vite+TS, MUI RTL, i18n)  ──REST + WebSocket──▶  Django (DRF + Channels)
        │  WebRTC/HLS                                        │  Celery + Redis
        ▼                                                    ▼
     MediaMTX ◀── RTSP/ONVIF ── دوربین‌ها          health-check / index / motion / retention
        └── قطعات ضبط (mp4/fmp4) روی والیوم مشترک ──▶ ایندکس در Postgres
```

اجزای Docker Compose شامل `postgres`، `redis`، `mediamtx`، `backend` (ASGI/uvicorn)،
`celery-worker`، `celery-beat`، `live-analytics` و `frontend` (nginx) هستند.
`live-analytics` حرکت و عبور از خط را روی جریان دوربین با نمونه‌گیری حداکثر ۱۰ فریم در ثانیه بررسی می‌کند.

## اجرا با Docker | Run with Docker
```bash
cp .env.example .env      # مقادیر را تنظیم کنید (رمزها، کلید مخفی)
docker compose up --build
```
- رابط کاربری: http://localhost:8080
- ورود مدیر از مقادیر `DJANGO_SUPERUSER_USERNAME` و `DJANGO_SUPERUSER_PASSWORD` در `.env` خوانده می‌شود.
- پنل مدیریت Django: http://localhost:8080/admin
- سرور رسانه (WebRTC): http://localhost:8889 — (HLS: 8888، RTSP: 8554)

هنگام نخستین اجرا، یک سازمان پیش‌فرض، سه نقش (مدیر/اپراتور/ناظر) و کاربر مدیر ساخته می‌شوند.
برای افزودن دوربین و استریم آزمایشی، در `.env` مقدار `VMS_DEMO_MODE=true` را تنظیم کنید و
`docker compose --profile demo up --build` را اجرا کنید.

## توسعهٔ محلی | Local development
بک‌اند بدون Docker (SQLite + channel layer درون‌حافظه‌ای):
```bash
cd backend
python -m venv .venv && .venv/Scripts/activate   # ویندوز
pip install -r requirements.txt
python manage.py makemigrations accounts cameras recordings events
python manage.py migrate
python manage.py seed_demo
python manage.py runserver 127.0.0.1:8000
```
> اگر متغیر `POSTGRES_HOST` تنظیم نشده باشد، به‌صورت خودکار از SQLite استفاده می‌شود.

فرانت‌اند:
```bash
cd frontend
npm install
npm run dev     # http://localhost:5173  (پروکسی /api و /ws به بک‌اند)
```

## ساختار پروژه | Layout
```
persiansecure/
├── docker-compose.yml   .env.example
├── media_server/mediamtx.yml
├── backend/  (Django: config + apps/{accounts,cameras,recordings,events,dashboard,analytics,mediactl})
└── frontend/ (React: features/{auth,dashboard,liveview,playback,cameras,events,users})
```

## اتصال وب‌سرویس حضور و غیاب

در «کنترل تردد ← حضور و غیاب»، کنار دستگاه «اتصال API» را باز کنید. آدرس وب‌سرویس را در `.env` به‌صورت `ATTENDANCE_API_ALLOWED_ENDPOINTS=default=https://attendance.example.com/api/records` برای نامک سازمان مجاز کنید. چند آدرس را با ویرگول جدا کنید. سپس در تنظیمات دستگاه همین آدرس و در صورت نیاز توکن Bearer را وارد کنید. توکن به HTTPS نیاز دارد و با کلید `DJANGO_SECRET_KEY` رمز می‌شود. پس از ذخیره، «آزمایش اتصال» پاسخ را بررسی می‌کند و «دریافت تردد از API» رکوردهای جدید را ثبت می‌کند.

سرویس دریافت باید به درخواست `GET`، پاسخ `200` و `Content-Type: application/json` بدهد. پاسخ شامل آرایهٔ `records` با حداکثر ۱۰۰۰ رکورد و ۵۱۲ کیلوبایت است.

```json
{"records":[{"person_code":"0012","occurred_at":"2026-12-05T08:15:00+03:30","direction":"in"}]}
```

مقدار `direction` برابر `in` یا `out` است و برای دستگاه تک‌جهته می‌تواند حذف شود. `person_name` اختیاری است. رابط تبدیل می‌تواند همین قالب را با `POST /api/attendance-devices/<id>/ingest/` و توکن Bearer حساب دارای مجوز `access.manage` ارسال کند. آدرس کامل ثبت در پنجرهٔ «اتصال API» نمایش داده می‌شود.

برای WinKart، آدرس، شیوهٔ احراز هویت و قالب پاسخ نسخهٔ نصب‌شده را از تأمین‌کننده بگیرید. اگر قالب یا پروتکل متفاوت است، رابط تبدیل می‌تواند پاسخ را به قالب فوق تبدیل کند. [وب‌سرویس WinKart](https://www.elmosanat.com/products/eos-webservice)

## موتور محلی پلاک‌خوان ایران

در محیط پایتون API و Celery، `pip install -r backend/requirements-plate.txt` را اجرا کنید.
فایل [مدل ONNX پلاک ایران](https://huggingface.co/shahriarhd/iranian-car-plate-recognition-yolov8/blob/c9b650edd82507cc7ca2984971858ff1666b9dcc/iran_lpr_yolov8_640.onnx)
را در `.runtime/plate-ocr/iran_lpr_yolov8_640.onnx` بگذارید، یا با `PLATE_MODEL_PATH` مسیر کامل فایل را تعیین کنید.
در اجرای کانتینری مسیر مدل باید برای API و Celery در دسترس باشد.
مدل دارای مجوز MIT با SHA-256 زیر است.

`548116b7b15a22574fba3598018b9547dd20af95bfb0a622d1843d462a3ba6bd`

قانون «پلاک‌خوانی ایران» روی محدودهٔ رسم‌شده اجرا می‌شود و خوانش کامل پلاک‌های تک‌ردیفه را ثبت می‌کند.
برای نرخ خوانش قابل اتکا، محدوده باید محل توقف یا عبور خودرو را پوشش دهد و تمام حروف و ارقام پلاک در تصویر خوانا باشند.

## نقشهٔ راه (فاز بعد) | Roadmap
تحلیل تصویر (پلاک‌خوان ALPR، تشخیص شیء/چهره)، کنترل تردد (Access Control)، نقشه‌ها،
فدراسیون چندسروری، زنجیرهٔ حفاظت مدارک (Evidence)، و اپ موبایل — هم‌اکنون به‌صورت
اسکلت (stub) در اپ `analytics` و مدل‌ها آماده شده‌اند.

## اعتبار | Credits
مدل داده و مفاهیم ffmpeg/ONVIF با الهام از پروژهٔ متن‌باز
[Shinobi](https://gitlab.com/Shinobi-Systems/Shinobi). پخش زنده مبتنی بر
[MediaMTX](https://github.com/bluenviron/mediamtx).

## اجرای مستقیم روی ویندوز

Python 3.12، Node.js 22 همراه npm، FFmpeg، MediaMTX و redis-server را نصب کنید.
شناسه‌های بسته در WinGet عبارت‌اند از `Python.Python.3.12`، `OpenJS.NodeJS.22`،
`Gyan.FFmpeg`، `bluenviron.mediamtx` و `taizod1024.redis-windows-fork`.

پس از نصب، یک PowerShell تازه باز کنید و از ریشهٔ مخزن اجرا کنید:

```powershell
Copy-Item .env.example .env
# Edit .env to set DJANGO_SECRET_KEY and the admin username/password.
py -3.12 -m venv backend/.venv
& ./backend/.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
npm.cmd --prefix frontend ci
& ./Start-PersianSecure.ps1
```

رابط کاربری در http://127.0.0.1:5173 در دسترس است. اسکریپت از SQLite استفاده
می‌کند و Redis، MediaMTX، سرویس‌های Celery و استریم آزمایشی را روی همین سیستم
راه می‌اندازد. اطلاعات ورود اولیه از `.env` خوانده می‌شود. برای توقف، در همان
PowerShell کلید Ctrl+C را بزنید.

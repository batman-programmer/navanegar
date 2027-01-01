# معماری و مسیر داده نوانگار

## اجزای فعلی

```mermaid
flowchart TD
  U[مرورگر کاربر] --> N[Nginx و HTTPS در تولید]
  N --> A[FastAPI و خروجی Next.js]
  A --> P[(PostgreSQL)]
  A --> F[(Volume فایل خصوصی)]
  W[Worker و TinyASR] --> F
  W --> G[Gateway روی Unix socket]
  G --> P
```

Next.js/TypeScript/Tailwind هنگام ساخت تصویر `api` خروجی استاتیک تولید می‌کنند. FastAPI هم صفحه‌ها و هم API را سرو می‌کند، بنابراین سرور جداگانه Node در زمان اجرا لازم نیست. فونت وزیرمتن از Fontsource در زمان build بسته‌بندی می‌شود. مدل و WASM به مرورگر ارسال نمی‌شوند.

| مسیر | مسئولیت |
|---|---|
| `web/app/page.tsx`, `auth.tsx`, `common.ts` | رابط عمومی، حساب، داشبورد، درخواست‌ها |
| `web/app/draft.ts`, `projects.tsx`, `editor.tsx` | حفظ فایل، فرایند پروژه و ویرایش متن |
| `web/app/admin/` | پنل مدیریت RTL |
| `server/api.py` | API، اعتبارسنجی، نشست و مالکیت، مسیریابی |
| `server/accounts.py`, `google_login.py` | رمز، OTP، بازیابی، OAuth |
| `server/admin.py`, `backoffice.py` | نقش‌های مدیریتی، تعرفه، تخفیف، رویدادها، گزارش |
| `server/projects.py`, `storage.py` | پروژه، صف، اعتبار، تراکنش، نگهداری و پاک‌سازی |
| `server/media.py`, `engine.py`, `bridge.rs` | FFmpeg، TinyASR C API/ctypes، سازگاری Rust، خروجی |
| `server/worker.py` | اندازه‌گیری، پردازش قطعه، پیشرفت، پاک‌سازی |
| `server/database.py`, `pg_config.py`, `postgres.sql` | pool، تنظیم اتصال، schema و تراکنش‌های PostgreSQL |
| `server/pg_relay.py` | پل TCP از طریق Unix socket برای Worker بدون شبکه |
| `Dockerfile`, `compose*.yaml` | ساخت و اجرای سرویس‌های مجزا |
| `deploy/`, `.github/workflows/postgres.yml` | انتشار نسخه، کنترل سلامت، تأیید و برگشت |

## مسیر تبدیل فایل

```mermaid
flowchart TD
  D[انتخاب فایل و پیش‌نویس مرورگر] --> L[ورود و ساخت پروژه]
  L --> C[آپلود قطعات]
  C --> M[اندازه‌گیری واقعی صوت]
  M --> Q[برآورد زمان و هزینه]
  Q --> K{تأیید کاربر}
  K -->|اعتبار کافی یا بخشی از فایل| W[صف و تبدیل قطعه]
  K -->|انصراف| X[توقف]
  W --> R[ذخیره متن زمان‌دار و مصرف]
  R --> E[ویرایش و دانلود]
  R -->|قطعه بعدی| W
```

- سقف‌های جدید در `projects.py`: ارسال ۴ MiB در هر درخواست، حداکثر ۳۲ GiB برای یک پروژه و ۲۰۰ ساعت صوت. سقف ۱۰۰ MiB مربوط به ثابت قدیمی `storage.MAX` و ابزار smoke test است، نه سقف پروژه جدید.
- قطعه پردازش حداکثر ۳۰ دقیقه؛ حداکثر پنج آپلود در حال انجام برای هر کاربر و یک job فعال. قبل از تخصیص فضای فایل، فضای آزاد و آپلودهای رزروشده بررسی می‌شوند. فضای امن پایین‌تر از سقف نظری ممکن است باعث رد فایل شود.
- FFmpeg ورودی مجاز را به mono/16 kHz تبدیل می‌کند؛ زمان از نمونه‌های واقعی اندازه گرفته می‌شود. موتور فایل را قطعه‌قطعه می‌خواند، مدل‌ها در Worker reuse می‌شوند. Tinypar فعلاً فعال نیست. فایل MP3 قطعه برای پخش نگهداری می‌شود و فایل منبع پس از تکمیل پروژه حذف می‌شود.
- اسکن فایل بلند حداکثر یک ساعت و تبدیل هر job حداکثر ۹۰۰ ثانیه فرصت دارد؛ پردازش ۲۰۰ ساعت در شرایط واقعی تست بار نشده و ظرفیت دیسک، CPU و timeout می‌توانند مانع شوند. سقف‌های فعلی هدف قطعی SLA نیستند.
- SQLite، Redis و Celery در runtime فعلی وجود ندارند. PostgreSQL صف و وضعیت را نگه می‌دارد. معماری و بازیابی راه‌اندازی Worker برای **یک Worker** طراحی شده‌اند؛ پیش از افزایش replicas باید lease، claim اتمیک و بازیابی کارهای معلق بازطراحی شوند.

## مدل داده

Schema `navanegar` در `server/postgres.sql` تعریف می‌شود. جدول‌های فعلی: `users`, `credentials`, `sessions`, `challenges`, `oauth`, `projects`, `parts`, `jobs`, `payments`, `tariffs`, `locked`, `offers`, `recipients`, `sales`, `events`, `staff`, `console`. متن قطعات فعلاً در `jobs.rows_json` ذخیره شده است. زمان و مصرف در میلی‌ثانیه و قیمت در واحد پولی فعلی محصول ثبت می‌شوند. UUID برای شناسه‌های دامنه و تراکنش‌های پارامتری برای SQL استفاده می‌شود.

تراکنش‌ها و قفل PostgreSQL از تداخل فعلی عملیات مالی و صف جلوگیری می‌کنند. تبدیل به مدل relational کامل برای segments/subscriptions/usage_ledger و مهاجرت نسخه‌دار schema هنوز لازم است. پرداخت واقعی و دفتر حسابداری نباید با داده‌های نمایشی تلفیق شوند.

## محیط‌ها

| محیط | درگاه روی میزبان | داده |
|---|---|---|
| توسعه / نمونه قدیمی | 8080 loopback در تنظیمات فعلی | PostgreSQL محلی و Volume خصوصی |
| staging | 18080 loopback | پروژه Compose و PostgreSQL محلی جدا |
| production | 28080 loopback | PostgreSQL مدیریت‌شده با TLS و Volume مستقل |

جداسازی فایل‌ها و دیتابیس‌ها بین محیط‌ها ضروری است. staging با امکانات آزمایشی هرگز نباید مستقیماً عمومی شود. در تولید تنها مسیر عمومی از پراکسی HTTPS است. [زیرساخت](INFRASTRUCTURE.md) و [امنیت](SECURITY.md) جزئیات باقی‌مانده را مشخص می‌کنند.

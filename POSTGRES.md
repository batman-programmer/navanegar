# انتقال نوانگار به PostgreSQL

این راهنما برای یک نصب خصوصی و یک پردازشگر است. ورود و پرداخت آزمایشی هنوز فعال‌اند. قبل از شروع، رمز افشاشده را عوض کنید، دسترسی دیتابیس را به سرور محدود کنید و گزارش ورودها را بررسی کنید. رمز و کانکشن‌استرینگ را در چت یا Git قرار ندهید.

## قبل از انتقال

- ابتدا تست PostgreSQL integration روی PostgreSQL 17 را در GitHub Actions اجرا کنید. در محیط تست از دیتابیس‌های موقت روی همان ماشین استفاده می‌شود.
- با همان مسیر پروژه و همان نام پروژهٔ Compose کار کنید تا volume قبلی با نام local همچنان متصل باشد. هرگز از down -v استفاده نکنید.
- روی دیتابیس خالی، برای برنامه کاربر اختصاصی بسازید. مالک دیتابیس می‌تواند دستور زیر را با نام واقعی کاربر اجرا کند تا برنامه در محدودهٔ خودش حق ساخت جدول داشته باشد.

```sql
CREATE SCHEMA navanegar AUTHORIZATION navanegar_app;
```

- کاربر به CONNECT روی دیتابیس و مالکیت این schema نیاز دارد. نام میزبان باید با گواهی TLS مطابقت داشته باشد. فایل CA را از سرویس‌دهنده بگیرید. اگر TLS تأییدشده در دسترس نیست، انتقال را متوقف کنید.
- روی سرور لینوکسی، به‌عنوان root، گواهی را در مسیر زیر بگذارید و فایل رمز را با دسترسی خواندن برای کاربر کانتینر بسازید. در این مثال Docker بدون user namespace اجرا می‌شود.

```bash
install -d -m 700 /etc/navanegar
# /etc/navanegar/ca.pem should contain the provider CA
chmod 644 /etc/navanegar/ca.pem
umask 077
read -rsp 'Database password: ' dbpass
printf '%s' "$dbpass" > /etc/navanegar/pgpass
unset dbpass
chown 10001:10001 /etc/navanegar/pgpass
chmod 400 /etc/navanegar/pgpass
```

مقادیر زیر را با مشخصات واقعی در فایل .env پروژه وارد کنید. تنظیمات قبلی فایل را حفظ کنید. نام کاربر نمونه است.

```dotenv
PGHOST=replace-with-host
PGPORT=5432
PGDATABASE=replace-with-database
PGUSER=navanegar_app
PG_CA_FILE=/etc/navanegar/ca.pem
PG_PASSWORD_FILE=/etc/navanegar/pgpass
```

## تمرین و انتقال

دستورها را مرحله‌به‌مرحله اجرا کنید. با اولین خطا توقف کنید. تا قبل از اعمال تغییر می‌توانید نسخهٔ قبلی را با تنظیمات قبلی اجرا کنید.

```bash
cd /opt/navanegar
pgcompose() { docker compose -f compose.yaml -f compose.postgres.yaml "$@"; }
pgcompose config --quiet
pgcompose build
pgcompose run --rm --no-deps api python -c "import database; assert database.POSTGRES; import psycopg; c=psycopg.connect(**database.config()); print(c.execute('SELECT 1').fetchone()); c.close()"
```

ورودی جدید را ببندید و صبر کنید تا صف و بررسی مدت فایل‌ها تمام شوند. سرویس‌ها را متوقف و از volume کامل شامل دیتابیس و فایل‌ها بکاپ رمزدار بگیرید و قابلیت بازیابی آن را بررسی کنید. در صورت وجود local.db، دستور تمرین به‌صورت فقط‌خواندنی از آن می‌خواند، تمام تغییرات PostgreSQL را برمی‌گرداند و تنها تعداد ردیف‌ها را چاپ می‌کند. در نصب کاملاً جدید بدون local.db دو دستور migrate را رد کنید.

```bash
docker compose stop api worker
pgcompose run --rm --no-deps api python migrate.py
# Only after "Rehearsal rolled back" and checking counts:
pgcompose run --rm --no-deps api python migrate.py --apply
pgcompose up -d --no-build
pgcompose ps
curl -fsS http://127.0.0.1:8080/api/me
```

پس از انتقال در .env مقدار COMPOSE_FILE=compose.yaml:compose.postgres.yaml را روی لینوکس بگذارید تا اجرای عادی docker compose هم هر دو فایل را بخواند. با docker compose config --services وجود سه سرویس api و worker و gateway را چک کنید. برای مشاهدهٔ اتصال، دستور زیر را برای هر دو سرویس اجرا کنید.

```bash
for svc in api worker; do
  pgcompose exec -T "$svc" python - <<'PY'
import storage as s
assert s.POSTGRES
with s.db(read=True) as d:
    print(tuple(d.execute("SELECT current_schema(),ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid()").fetchone()))
PY
done
```

در هر دو خروجی انتظار navanegar و True دارید. ورود مجدد، یک فایل فارسی آزمایشی، کسر اعتبار، ویرایش، دانلود و گزارش مدیر را بررسی کنید. فایل‌ها در volume پیشین می‌مانند. worker با network_mode: none فقط از طریق سوکت خصوصی و یک مسیر ثابت به دیتابیس می‌رسد. ارتباط TLS تا خود PostgreSQL برقرار است. قفل تراکنشی مشترک نوشتن‌ها را فعلاً نوبتی می‌کند. چند worker هم‌زمان اجرا نکنید.

نشست‌ها، کدهای یک‌بارمصرف و درخواست‌های موقت گوگل منتقل نمی‌شوند. رمزهای هش‌شده، اطلاعات کاربر، دسترسی مدیر، تاریخچه، تعرفه، اعتبار، پرداخت و تخفیف‌ها و متن‌ها حفظ می‌شوند. ابزار در مقصد دارای اطلاعات ادغام نمی‌کند. فایل postgres.active مانع اجرای تصادفی نسخهٔ SQLite روی همین volume می‌شود.

## بازیابی

قبل از ثبت نهایی، در صورت شکست تمرین سرویس قبلی را با نسخهٔ قبلی و volume قبلی برگردانید. پس از ثبت نهایی، اگر هنوز دادهٔ جدیدی ایجاد نشده، سرویس‌ها را متوقف و از نسخه و بکاپ کامل پیش از مهاجرت در volume مجزا استفاده کنید. اگر نوشتن جدید داشته‌اید، اول از هر دو مخزن بکاپ بگیرید و تغییرات جدید را تطبیق دهید. بازگشت مستقیم به SQLite باعث از دست رفتن داده‌های جدید می‌شود. فایل قدیمی SQLite، نسخه‌های پشتیبان و کپی‌های آزمایشی تحت پاکسازی روزانهٔ برنامه نیستند. پس از تأیید انتقال، برای آرشیو قدیمی و بکاپ‌ها نیز مهلت حذف مطابق سیاست حریم خصوصی اعمال کنید.

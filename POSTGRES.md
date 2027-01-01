# PostgreSQL مدیریت‌شده برای نوانگار

فایل compose.postgres.yaml برای محیط اصلی است. ورود و پرداخت آزمایشی غیرفعال‌اند. برای انتشار با تصاویر آماده از [راهنمای انتشار](DEPLOY.md) استفاده کنید. دستورهای ساخت دستی این صفحه را هم‌زمان با آن مسیر اجرا نکنید.

پیش از شروع، رمز افشاشده را عوض کنید و دسترسی دیتابیس را به سرور محدود کنید. از داده‌ها و فایل‌های قبلی بکاپ بگیرید. این نسخه فقط PostgreSQL را می‌خواند، از دیتابیس قدیمی داده‌ای وارد نمی‌کند و فایل‌های آن را هم حذف نمی‌کند. اگر حساب‌ها، اعتبار یا متن‌های قبلی را نیاز دارید، پیش از تغییر سرویس، انتقال جداگانه را با نسخهٔ قبلی پروژه (69a006e) روی کپی داده‌ها آزمایش کنید.

## آماده‌سازی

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
COMPOSE_FILE=compose.postgres.yaml
PUBLIC_HOST=nava-negar.ir
# Copy real SMS and SMTP settings from deploy/production.env.example
PGHOST=replace-with-host
PGPORT=5432
PGDATABASE=replace-with-database
PGUSER=navanegar_app
PG_CA_FILE=/etc/navanegar/ca.pem
PG_PASSWORD_FILE=/etc/navanegar/pgpass
```

## راه‌اندازی

این تنظیم، سرویس‌های api و worker و gateway را اجرا می‌کند و PostgreSQL محلی نمی‌سازد. اگر قبلاً دو فایل Compose را در COMPOSE_FILE گذاشته‌اید، مقدار قبلی را با همان یک فایل بالا جایگزین کنید. نام و مسیر پروژه را ثابت نگه دارید تا volume رسانه‌ها تغییر نکند. نسخهٔ قبلی باید هنگام ساخت همچنان قابل استفاده باشد. ابتدا تست‌های PostgreSQL integration را بررسی کنید.

```bash
cd /opt/navanegar
docker compose -f compose.postgres.yaml config --services
docker compose -f compose.postgres.yaml build
docker compose -f compose.postgres.yaml run --rm --no-deps api python -c "from pg_config import config; import psycopg; c=psycopg.connect(**config()); print(c.execute('SELECT current_schema(),ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid()').fetchone()); c.close()"
```

خروجی باید navanegar و True باشد. اگر تأیید TLS، مجوز یا اتصال مشکل دارد، همین‌جا توقف کنید. اگر داده‌هایی باید منتقل شوند ابتدا انتقال و تطبیق رکوردها را تمام کنید. در زمان تغییر نسخه، ورود فایل جدید را متوقف و صف را خالی کنید. از حذف volume خودداری کنید.

```bash
docker compose -f compose.postgres.yaml up -d --no-build
docker compose -f compose.postgres.yaml ps
curl -fsS -H 'Host: nava-negar.ir' -H 'X-Real-IP: 127.0.0.1' -H 'X-Forwarded-Proto: https' http://127.0.0.1:8080/api/ready
for svc in api worker; do
  docker compose -f compose.postgres.yaml exec -T "$svc" python - <<'PY'
import storage as s
with s.db(read=True) as db:
    print(tuple(db.execute("SELECT current_schema(),ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid()").fetchone()))
PY
done
```

در هر دو خروجی انتظار navanegar و True دارید. با یک حساب تست، ثبت‌نام، آپلود فایل فارسی، کسر اعتبار، ویرایش، دانلود و گزارش مدیر را بررسی کنید. فایل‌ها روی volume محلی باقی می‌مانند. worker با network_mode: none فقط از طریق سوکت خصوصی و یک مسیر ثابت به دیتابیس می‌رسد. ارتباط TLS تا خود PostgreSQL برقرار است. قفل تراکنشی مشترک، نوشتن‌ها را فعلاً نوبتی می‌کند. فقط یک worker اجرا کنید.

برای بازگشت قبل از ثبت اطلاعات جدید، نسخه و تنظیمات قبلی را با بکاپ کامل در محیط جداگانه بالا بیاورید. بعد از هرگونه نوشتن جدید در PostgreSQL، ابتدا بکاپ و تطبیق داده‌های جدید لازم است. آرشیو قدیمی و بکاپ‌ها تحت پاکسازی روزانهٔ برنامه نیستند و باید مطابق مهلت نگهداری داده حذف شوند.

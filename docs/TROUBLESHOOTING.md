# خطاهای تجربه‌شده و راه رفع

ابتدا محیط درست (dev، staging یا production) و آخرین کامیت را مشخص کنید. مراحل تشخیصی زیر داده را تغییر نمی‌دهند؛ پیش از تغییر تنظیمات یا حذف فایل با مالک هماهنگ کنید.

| نشانه | علت محتمل / تجربه قبلی | اقدام |
|---|---|---|
| Docker pull با `connection timed out` یا `reset by peer` | دانلود لایه از registry یا شبکه خارجی قطع می‌شود | اتصال registry و فضای دیسک را بررسی کنید؛ برای image پایه از mirror معتبر مطابق راهنمای ارائه‌دهنده، و برای برنامه از GHCR تست‌شده استفاده کنید. |
| فضای Codespaces یا سرور کم شده | build cache، image و مدل Rust/ASR یا رسانه حجیم | `df -h` و `docker system df`، فایل‌های موقت و expiry را بررسی کنید. بدون بررسی volumeها از prune با volume یا حذف DB استفاده نکنید. |
| GitHub: تاریخچه‌ها کاملاً متفاوت | شاخه مهاجرت قبلی تاریخچه مستقل داشت | شاخه از main جدید، cherry-pick تغییرات مشخص، حل تعارض و PR. از force push و بازنویسی main پرهیز کنید. |
| `CONFLICT (content): README.md` | تعارض cherry-pick روی راهنما | `git status`، محتوای هر دو طرف را بررسی، سپس `git add README.md` و `git cherry-pick --continue`. برای برگشت از cherry-pick فقط در صورت نیاز `git cherry-pick --abort`. |
| `TypeError: a bytes-like object is required, not 'str'` در OTP | proof متنی با BYTEA ناسازگار بود | کامیت `14f579d` proof را به hex text تبدیل و تست round-trip اضافه کرد؛ نسخه درست را از `git log` و CI بررسی کنید. |
| `could not translate host name` | نام میزبان اشتباه یا DNS | نام را مستقیم از پنل DB کپی کنید؛ `getent hosts "$DBHOST"` و `pg_isready -h "$DBHOST" -p 5432 -t 10`. پاسخ accepting connections تنها اتصال شبکه را ثابت می‌کند. |
| `server does not support SSL, but SSL was required` | endpoint ابری TLS را ارائه نمی‌کرد | از آروان امکان TLS و CA معتبر بگیرید؛ تا تأیید `verify-full` از اتصال تولید استفاده نکنید. |
| `curl -I` روی GHCR با 405 یا GET `/v2/` با 401 | endpoint پاسخ HTTP دارد؛ درخواست/احراز ناقص است | این پاسخ نشان‌دهنده دسترسی به endpoint است نه مجوز push/pull. وضعیت package و permission را بررسی کنید. |
| `error from registry: denied` | خطای مجوز/ارتباط پکیج GHCR | اتصال package به repo و مجوز package write در workflow را بررسی کنید. کلید یا token را در خروجی منتشر نکنید. |
| staging SSH exit 255 / timeout پورت 22 | اتصال ورودی runner خارجی به سرور برقرار نشد | وضعیت sshd، فایروال آروان و مسیر شبکه بررسی شد. معماری اکنون Pull HTTPS است؛ نیازی به باز کردن SSH برای همه IPها نیست. |
| ورود تکراری یا بازگشت از OAuth | origin/callback یا وضعیت نشست قدیمی | نسخه اصلاحی `d9cedd0`, `6ed39c7`، callback ثبت‌شده، cookie و origin دقیق را بررسی کنید. |
| مدیر نمی‌تواند وارد شود | OTP منقضی یا رمز اشتباه | کد موقت جدید را طبق [عملیات](OPERATIONS.md) از کانتینر درست صادر کنید؛ رمز را حدس یا در کد ثابت نکنید. |
| فایل در حال پردازش گیر کرده | Worker، موتور، timeout یا فضای دیسک | وضعیت Worker، job، `/api/ready` و فضای آزاد را ببینید. متن صوت یا محتوای کاربر را در log قرار ندهید. |
| `No tested release for current main yet` | main هنوز manifest موفق ندارد | `integration`, `images`, `staging` و SHA جاری را در GitHub بررسی کنید. سرور نسخه قبلی را حفظ می‌کند. |
| `Review and install updated deployment files first` | checksum قرارداد فایل‌های انتشار تغییر کرد | فایل‌های نسخه main را بازبینی و طبق [DEPLOY](../DEPLOY.md) نصب کنید. checksum را دور نزنید. |
| `Queue busy. Retry later.` | کار یا آپلود جاری است | صبر کنید تا کارها تمام شوند؛ timer در نوبت بعد تلاش می‌کند. |
| GitHub staging سبز ولی سایت جدید دیده نمی‌شود | manifest منتشر شده اما timer، pull یا health سرور موفق نیست | `systemctl list-timers navanegar-staging.timer`، journal و curl لوپ‌بک را بررسی کنید. انتشار production خودکار نیست. |

## عیب‌یابی سریع

```sh
git status -sb
docker ps
docker system df
df -h /
free -h
systemctl status navanegar-staging.timer --no-pager
journalctl -u navanegar-staging.service -n 40 --no-pager
```

اگر مشکل جدید است، تاریخ، محیط، SHA، مرحله و پیام خطای بدون اطلاعات حساس را ثبت کنید. نتیجه رفع پس از تست مجدد به [تاریخچه](CHANGELOG.md) اضافه شود.

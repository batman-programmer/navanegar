# انتشار نوانگار

نسخهٔ فعلی روی پورت ۸۰۸۰ مستقل می‌ماند. این مسیر دو پروژهٔ جدید Docker Compose روی همان میزبان می‌سازد. اتصال از بیرون فقط با تونل یا پراکسی انجام می‌شود. حساب‌ها و رسانه‌ها بین محیط‌ها کپی نمی‌شوند.

| محیط | درگاه محلی | داده | تأیید |
|---|---|---|---|
| آزمایشی | ۱۸۰۸۰ | PostgreSQL داخلی و فضای مستقل | خودکار پس از قبولی نسخهٔ main و فعال‌سازی |
| اصلی | ۲۸۰۸۰ | PostgreSQL مدیریت‌شده و فضای محلی مستقل | دستور مدیر روی سرور |

## ۱. بررسی در گیت‌هاب

شاخهٔ release/pull-deploy را پوش و برای main درخواست ادغام بسازید. اجرای integration و images باید سبز شود. آزمون دوم با گفتار فارسی تولیدشده، تبدیل واقعی، جداسازی حساب‌ها، پخش، ویرایش، اعتبار و TXT و SRT را بررسی می‌کند. ابتدا روی main محافظت شاخه، بازبینی تغییرات گردش کار و الزام موفقیت هر دو آزمون را تنظیم کنید. ارسال نسخه در حالت پیش‌فرض خاموش است.

## ۲. آماده‌سازی یک‌باره روی سرور

از پوشهٔ جداگانه با نسخهٔ بررسی‌شدهٔ main استفاده کنید. دستورها برای مدیر سرور اوبونتو با Python 3.11 به بالا و Docker Compose v2 دارای --wait است. ابتدا فضای خالی و مصرف حافظه را بسنجید. هر محیط یک پردازشگر مستقل دارد. روی سرور ۴ هسته‌ای اجرای هم‌زمان چند تبدیل می‌تواند سرعت را کم کند.

```bash
df -h / /var/lib/docker
docker system df
docker compose version
git clone --branch main --single-branch https://github.com/batman-programmer/navanegar.git /opt/navanegar-reviewed
cd /opt/navanegar-reviewed
git log -1 --oneline
```

شناسهٔ نسخه را با گیت‌هاب تطبیق دهید و سپس فایل‌های زیر را نصب کنید. در صورت خصوصی بودن مخزن از آدرس SSH خودتان استفاده کنید.

```bash
set -e
install -d -m 700 /opt/navanegar-release/{server,deploy} /etc/navanegar
install -m 600 compose{,.base,.postgres,.images}.yaml /opt/navanegar-release/
install -m 644 server/dev_init.sql /opt/navanegar-release/server/
install -m 600 deploy/deploy.py /opt/navanegar-release/deploy/
touch /etc/navanegar/staging.env
chmod 600 /etc/navanegar/staging.env
docker pull postgres:17-bookworm
```

فایل staging.env خالی بماند. هیچ کلید پیامک یا دادهٔ واقعی وارد محیط آزمایشی نکنید. برای بسته‌های خصوصی روی سرور با حساب دارای مجوز خواندن بسته‌ها و توکن read:packages دستور `docker login ghcr.io -u USERNAME` را اجرا کنید. رمز را در اعلان ورود وارد کنید. اگر سرور به رجیستری دسترسی ندارد ابتدا دسترسی را حل کنید. نصب خودکار به دانلود مستقیم از GHCR نیاز دارد.

## ۳. دریافت خودکار نسخه با HTTPS

گیت‌هاب پس از موفقیت integration و images، فایل manifest.txt را در یک پیش‌انتشار مخصوص شناسهٔ دقیق commit قرار می‌دهد. سرور هر پنج دقیقه از API گیت‌هاب وضعیت main را بررسی می‌کند. فقط manifest دارای همان شناسه و هش معتبر فایل‌های نصب‌شده قابل اجراست. در مخزن عمومی این درخواست‌ها به توکن گیت‌هاب نیاز ندارند. برای تصاویر خصوصی GHCR سرور همچنان به مجوز خواندن بسته‌ها نیاز دارد. هیچ فایل یا کلید کاربر در انتشار قرار نمی‌گیرد.

در Settings → Environments محیط staging را بسازید و دسترسی شاخه را فقط به main محدود کنید. در Settings → Secrets and variables → Actions متغیر مخزن ENABLE_STAGING را روی true بگذارید. گردش کار PostgreSQL integration را روی main اجرا کنید. مرحله staging فقط انتشار manifest را تأیید می‌کند؛ سلامت اجرای روی سرور جداگانه بررسی می‌شود.

اگر مسیر SSH قبلی را آماده کرده‌اید، دیگر نیازی به DEPLOY_KEY، DEPLOY_KNOWN_HOSTS یا DEPLOY_HOST ندارید. مجوز sudo مخصوص navstage را غیرفعال کنید و کلید اختصاصی قدیمی را از secrets حذف کنید. هیچ مجوز یا کلید دیگری را تغییر ندهید.

پس از ادغام و موفقیت آزمون‌ها، روی سرور از نسخهٔ بررسی‌شدهٔ main، فایل‌های release را طبق بخش ۲ نصب کنید. اگر قبلاً پوشهٔ worktree جداگانه ساخته‌اید، با دستورهای زیر نسخهٔ جدید را از main دریافت کنید (پوشهٔ اصلی سایت دست‌نخورده می‌ماند).

```bash
git -C /opt/navanegar fetch origin
git -C /opt/navanegar-reviewed checkout --detach origin/main
cd /opt/navanegar-reviewed
git log -1 --oneline
```

پس از تطبیق شناسهٔ commit با گیت‌هاب:

```bash
install -m 600 compose{,.base,.postgres,.images}.yaml /opt/navanegar-release/
install -m 644 server/dev_init.sql /opt/navanegar-release/server/
install -m 600 deploy/deploy.py /opt/navanegar-release/deploy/
install -m 644 deploy/navanegar-staging.service deploy/navanegar-staging.timer /etc/systemd/system/
if [ -f /etc/sudoers.d/navanegar-stage ]; then
  mv -n /etc/sudoers.d/navanegar-stage /root/navanegar-stage.sudoers.disabled
fi
visudo -c
systemctl daemon-reload
systemctl start navanegar-staging.service
journalctl -u navanegar-staging.service -n 40 --no-pager
curl -fsS http://127.0.0.1:18080/api/ready
```

اگر آزمون سلامت موفق بود، زمان‌بندی را فعال کنید.

```bash
systemctl enable --now navanegar-staging.timer
systemctl list-timers navanegar-staging.timer
```

اگر هنوز پیش‌انتشار مربوط به main وجود ندارد، سرویس منتظر می‌ماند. مرحله انتشار را در گیت‌هاب بررسی و دوباره سرویس را اجرا کنید. اگر دسترسی به API یا GHCR مشکل دارد، انتشار متوقف می‌شود. در صورت تغییر فایل‌های قراردادی انتشار، ابتدا فایل‌های جدید را دستی بازبینی و نصب کنید. برای توقف دریافت خودکار از دستور `systemctl disable --now navanegar-staging.timer` استفاده کنید. پیش از بازگشت دستی محیط staging، زمان‌بندی را متوقف کنید تا نسخهٔ جدید دوباره نصب نشود.

در ویندوز اجرا کنید و تا پایان بررسی پنجره را باز نگه دارید.

```powershell
ssh -N -L 18080:127.0.0.1:18080 root@37.152.189.101
```

در http://127.0.0.1:18080 با دادهٔ آزمایشی ثبت‌نام، تبدیل، ویرایش، خروجی و پنل مدیر را بررسی کنید. پورت ۱۸۰۸۰ را به دامنه متصل نکنید.

## ۴. پیش از اولین انتشار اصلی

- [ ] رمز افشاشدهٔ دیتابیس را عوض کنید. مجوز کاربر برنامه، گواهی CA و اتصال verify-full را طبق POSTGRES.md بررسی کنید. در صورت خطای عدم پشتیبانی SSL انتشار متوقف بماند.
- [ ] نمونهٔ deploy/production.env.example را با دسترسی ۶۰۰ در /etc/navanegar/production.env کپی و مقادیر واقعی را روی سرور تکمیل کنید. رمز PostgreSQL فقط در فایل pgpass باشد. ارسال واقعی کاوه‌نگار و SMTP امن را آزمایش کنید. ورود گوگل اختیاری است و نشانی برگشت آن https://nava-negar.ir/api/google/callback است.
- [ ] اگر داده‌ای از سیستم قبلی لازم است، انتقال حساب و رسانه را پیش از پذیرش کاربران تمرین کنید. هرگز دو پردازشگر را روی یک دیتابیس قرار ندهید. بکاپ رمزدار، آزمون بازیابی، حذف فایل و متن پس از حداکثر ۱۰ روز در همهٔ ذخیره‌سازها و هشدار فضای دیسک را بررسی کنید.
- [ ] حساب مدیر را در محیط خصوصی آماده کنید. ثبت‌نام، بازیابی، خروج، سطح دسترسی، هزینه، صف طولانی، موبایل، حریم خصوصی، پشتیبانی و محدودیت ارسال پیامک را بررسی کنید. تا نصب و آزمون درگاه پرداخت واقعی فروش غیرفعال می‌ماند.
- [ ] برای تغییرات پایگاه داده فقط تغییرات سازگار با نسخهٔ قبلی را همراه انتشار خودکار بفرستید. تغییرات ناسازگار به مهاجرت و برنامهٔ بازیابی جداگانه نیاز دارند.

## ۵. تأیید دستی و بازگشت

رشتهٔ ۶۴ کاراکتری Approval fingerprint را از خلاصهٔ کار staging همان اجرای موفق بگیرید. روی سرور به جای FINGERPRINT بگذارید.

```bash
python3 -I /opt/navanegar-release/deploy/deploy.py promote FINGERPRINT
```

نسخهٔ تأییدشده باید هنوز روی محیط آزمایشی باشد. برنامه روی ۲۸۰۸۰ داخلی اجرا می‌شود. برای دسترسی عمومی ابتدا گواهی معتبر دامنه، DNS و تمدید خودکار را آماده کنید. نمونهٔ deploy/nginx.conf.example برای اتصال مستقیم مرورگر به Nginx است. اگر CDN دارید، پیش از فعال‌سازی، تشخیص آی‌پی واقعی را با منابع مورد اعتماد تنظیم کنید. بعد از نصب تنظیمات، `nginx -t` و سپس `systemctl reload nginx` را اجرا و https://nava-negar.ir/api/ready را بررسی کنید. خروجی باید production و ok برابر true باشد.

هنگام به‌روزرسانی وقفه‌ای کوتاه رخ می‌دهد. اگر صف مشغول باشد سرویس قبلی دوباره شروع می‌شود و باید بعداً انتشار را تکرار کنید. بعد از خرابی آزمون سلامت، برنامه برای بازگرداندن کانتینرهای قبلی تلاش می‌کند. بار اول نسخهٔ خراب متوقف می‌شود. این فرایند داده‌ها را بازیابی نمی‌کند. برای بازگشت دستی فقط دستور محیط مورد نظر را اجرا کنید.

```bash
python3 -I /opt/navanegar-release/deploy/deploy.py rollback production
python3 -I /opt/navanegar-release/deploy/deploy.py rollback staging
```

تصاویر نسخهٔ قبلی و فایل‌های /var/lib/navanegar-release را حفظ کنید. تغییر فایل‌های Compose، اسکریپت انتشار یا dev_init.sql نیاز به بازبینی و نصب دستی مجدد دارد. تغییر زیرساخت را ابتدا روی میزبان مجزا با بکاپ تست کنید. از حذف volume یا پاکسازی کامل Docker خودداری کنید.

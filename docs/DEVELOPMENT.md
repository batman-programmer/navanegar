# راهنمای توسعه و انتشار نسخه جدید

## شروع کار روی کامپیوتر توسعه‌دهنده

از ریشه مخزن، ابتدا وضعیت و شاخه را ببینید. Docker و Compose v2 لازم است. محیط توسعه را عمومی نکنید.

```sh
git status -sb
docker compose up --build -d
docker compose ps
```

آدرس `http://127.0.0.1:8080` و پنل `/admin/` است. `docker compose down` سرویس‌ها را متوقف می‌کند؛ `down -v` داده‌ها را حذف می‌کند و دستور روزمره نیست. [README](../README.md) راهنمای تکمیلی است.

## چرخه توسعه

```mermaid
flowchart TD
  I[نیاز و معیار پذیرش] --> B[شاخه ویژگی]
  B --> T[تست و بازبینی]
  T --> PR[Pull Request]
  PR --> M[Merge به main]
  M --> S[CI و انتشار staging]
  S --> Q[تست دستی و تأیید مالک]
  Q --> P[Production]
```

- از main به‌روز شاخه جدید برای هر کار بسازید؛ تغییرات کوچک، commit معنادار و تست همراه داشته باشند. مستقیماً روی سرور تولید ویرایش کد نکنید.
- پس از push شاخه، PR بسازید و تا موفقیت تست و بررسی تغییرات merge نکنید. دسترسی شبکه ممکن است مانع Git شود؛ دستور push را در ترمینال مالک انجام دهید.
- قرارداد انتشار از محتواهای Compose و کنترلر hash می‌شود. اگر فایل‌های قرارداد تغییر کنند، نسخه جدید قبل از نصب نیاز به بازبینی و نصب دستی فایل‌ها روی `/opt/navanegar-release` دارد؛ هیچ script دانلودی ناشناخته با root اجرا نشود.
- هر قابلیت جدید مستندات، تست مالکیت، خطاهای فارسی، UX موبایل و حالت‌های خالی/پردازش/موفقیت را نیز به‌روز کند. تغییر schema نیازمند مهاجرت نسخه‌دار و بررسی rollback داده است.

## تست‌ها و کنترل کیفیت

| تست | اجرا / محل |
|---|---|
| انتشار و rollback | `python -m unittest discover -s deploy -v` |
| سیاست محیط | از `server/`: `python -m unittest -v test_runtime` |
| API، ادمین، دیتابیس، هسته، تولید | از `server/`: `python check_postgres.py` فقط در CI یا DB موقت لوپ‌بک با تنظیمات workflow |
| تبدیل واقعی با فایل فارسی | روی Compose توسعه: `python verify.py sample-fa.wav` |
| TypeScript و خروجی UI | از `web/`: `npm install` و `npm run build` |

تست‌ها روی داده مصنوعی یا صوت غیرحساس اجرا شوند؛ `check_postgres.py` مخصوص دیتابیس موقت است و به سرویس تولید وصل نشود. GitHub Actions در `.github/workflows/postgres.yml` ابتدا `integration` و سپس `images` را اجرا می‌کند، با eSpeak فارسی خروجی موتور را بررسی می‌کند. تست واقعی با صدای طبیعی، موبایل ۳۶۰ پیکسل، فایل‌های طولانی، شکست شبکه و مرورگرهای مختلف همچنان باید در staging انجام شود.

## نحوه انتشار

`main` با `ENABLE_STAGING=true` و محیط GitHub `staging` مشخصات نسخه تست‌شده را به GHCR + Release می‌فرستد؛ PR معمولی نباید انتشار دهد. سرور پس از راه‌اندازی timer، نسخه دقیق main را از HTTPS و digestهای ثبت‌شده دریافت می‌کند. نیاز به SSH ورودی از GitHub Actions نیست. staging خودکار و production فقط با تأیید صریح fingerprint چاپ‌شده در staging منتشر می‌شود.

**سبز شدن job staging در GitHub فقط انتشار manifest است، نه سلامت سرور.** کنترل سلامت از journal و `/api/ready` سرور انجام می‌شود. اجرای راه‌اندازی، تایید نسخه، توقف timer و rollback در [DEPLOY.md](../DEPLOY.md) آمده است. Rollback image به معنی بازگردانی دیتابیس نیست.

## مدیریت API

در توسعه `/api/openapi.json` فهرست دقیق قرارداد جاری API را می‌دهد؛ در تولید به صورت پیش‌فرض غیرفعال است. گروه‌های `/api/auth`, `/api/google`, `/api/projects`, `/api/jobs`, `/api/admin` و `/api/me`, `/api/logout`, `/api/ready` مسیرهای اصلی هستند. تست احراز هویت و خطاها قبل از تغییر مسیرهای API الزامی است. API مشتریان خارجی و نسخه‌بندی عمومی هنوز وجود ندارد.

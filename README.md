# کیت کد کانال «تک‌پالس» — سیستم چندایجنتی خودکار

این پوشه بر اساس سند «بسته تحویل پروژه: کانال تلگرام تکنولوژی + سیستم چندایجنتی خودکار» بازسازی شده است.

## ساختار فایل‌ها

```
code/
├── requirements.txt      # وابستگی‌ها
├── .env.example          # قالب تنظیمات
├── .env                  # تنظیمات واقعی (توکن‌ها را اینجا بگذارید)
├── config.py             # خواندن تنظیمات + ستون‌های محتوا + تقویم
├── llm.py                # کلاینت مدل زبانی (GLM / OpenAI-compatible)
├── prompts.py            # پرامپت‌های سیستمی همه ایجنت‌ها
├── agents.py             # ایجنت‌های D1..D4 + برنامه‌ریز A1 + تعامل E1 + گزارش A6
├── manager.py            # ایجنت مدیر: کنترل کیفیت + اجرای نوبت‌ها + جلوگیری از تکرار
├── telegram_publish.py   # sendMessage / sendPhoto / sendPoll + ثبت در data/published.json
├── scheduler.py          # زمان‌بند دائمی (APScheduler، منطقه تهران)
└── run_once.py           # اجرای یک‌باره برای تست
├── check_llm.py          # تست سریع اتصال مدل زبانی
```

## نصب و راه‌اندازی (قدم ۳ تا ۵ سند)

```powershell
cd "C:\Users\babaghazal\Desktop\agent telegram\code"
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

سپس فایل `.env` را باز کنید و این چهار مقدار را پر کنید:

| کلید | مقدار |
|---|---|
| `TELEGRAM_BOT_TOKEN` | توکن ربات از `@BotFather` |
| `CHANNEL_ID` | شناسه عددی کانال (مثل `-1001234567890`) یا یوزرنیم `@TakPulse` |
| `LLM_API_KEY` | API Token از Cloudflare Workers AI (یا کلید هر API سازگار با OpenAI) |
| `LLM_BASE_URL` / `LLM_MODEL` | `https://api.cloudflare.com/client/v4/accounts/<ACCOUNT_ID>/ai/v1` و `@cf/openai/gpt-oss-120b` (بخش «مدل زبانی پیشنهادی» را ببینید) |

## اجرا

```powershell
# تست بدون انتشار (فقط تولید و ذخیره در output/YYYY-MM-DD/)
python run_once.py --dry-run

# تست یک ستون مشخص
python run_once.py --slot tutorial --dry-run

# تست با موضوع و منبع دلخواه (مفید برای خبر)
python run_once.py --slot ai_news --topic "..." --context-file news.txt --dry-run

# چرخه کامل امروز: تولید + انتشار در کانال
python run_once.py

# اجرای دائمی طبق تقویم (۰۸:۰۰ / ۱۰:۳۰ / ۱۳:۰۰ / ۱۶:۰۰ / ۲۰:۰۰ و جمعه‌ها ۱۸:۰۰)
python scheduler.py
```

> نکته: اگر نمی‌خواهید فعلاً چیزی در کانال منتشر شود، در `.env` مقدار `AUTO_PUBLISH=false` بگذارید؛
> پست‌ها در `output/YYYY-MM-DD/` ذخیره می‌شوند و خودتان دستی می‌فرستید.

## تقویم انتشار

| ساعت (تهران) | ستون | ایجنت | هشتگ |
|---|---|---|---|
| ۰۸:۰۰ | خبر روز AI | D1 | `#AI_News` |
| ۱۰:۳۰ | نکته سخت‌افزار | D3 | `#Hardware_Tip` |
| ۱۳:۰۰ | آموزش شبکه | D4 | `#Network_101` |
| ۱۶:۰۰ | آموزش اصلی (AI/برنامه‌نویسی) | D2 | `#Tutorial` |
| ۲۰:۰۰ | تعامل (نظرسنجی/سؤال روز) | E1 | `#Engagement` |
| جمعه ۱۸:۰۰ | خلاصه هفته + تحلیل آمار | A6 | `#Weekly_Report` |

## منطق کیفیت (ایجنت مدیر)

برای هر پست این موارد بررسی می‌شود و در صورت رد شدن، یک بار با بازخورد به ایجنت اصلاح‌گر برگردانده می‌شود:

- طول متن در بازه مجاز هر ستون (بر اساس پرامپت‌ها با کمی رواداری)
- وجود هشتگ ستون (به‌صورت خودکار هم در صورت نبود اضافه می‌شود)
- وجود لینک منبع برای پست خبری
- وجود دعوت به تعامل (سؤال) در پایان پست

اگر بعد از یک بار اصلاح هنوز ایرادی باشد، پست در `output/` ذخیره می‌شود ولی منتشر **نمی‌شود** (وضعیت `needs_review`).

## ضدتکرار

- hash هر پست منتشرشده در `data/published.json` ذخیره می‌شود؛ محتوای تکراری دوباره ارسال نمی‌شود.
- موضوعات هر روز در `data/topics.json` و برنامه روزانه در `data/plans/` نگه‌داری می‌شود تا برنامه‌ریز موضوعات ۱۴ روز گذشته را تکرار نکند.

## مدل زبانی پیشنهادی: Cloudflare Workers AI + GLM-4.7-Flash

**چرا این گزینه؟** رایگان، بدون کارت بانکی، در دسترس مستقیم از ایران (تست‌شده)، پایدار (زیرساخت Cloudflare) و سهمیهٔ روزانه‌اش برای کانال ما بیش از حد کافی است.

| مورد | مقدار |
|---|---|
| سهمیه رایگان | ۱۰٬۰۰۰ neuron در روز (ریست ۰۰:۰۰ UTC) |
| مدل اصلی | `@cf/openai/gpt-oss-120b` (پاسخ‌های ساختاریافته‌تر و دقیق‌تر برای آموزش‌ها) |
| مدل‌های جایگزین | `@cf/zai-org/glm-4.7-flash` (سریع، چندزبانه) و `@cf/google/gemma-4-26b-a4b-it` |
| هزینه هر ۱M توکن | gpt-oss-120b: ۳۱٬۸۱۸ ورودی / ۶۸٬۱۸۲ خروجی — GLM-4.7-Flash: ۵٬۵۰۰ / ۳۶٬۴۰۰ neuron |
| مصرف تقریبی کانال | ~۶–۱۵ فراخوانی در روز ≈ ۱٬۰۰۰ تا ۳٬۰۰۰ neuron (کمتر از ۳۰٪ سهمیه) |

### راه‌اندازی (۳ دقیقه)
1. وارد [dash.cloudflare.com](https://dash.cloudflare.com) شوید (حساب رایگان، بدون کارت).
2. از منو به **Workers AI** بروید و **Use REST API** را بزنید.
3. **Create a Workers AI API Token** → **Create API Token** → توکن را کپی کنید.
4. **Account ID** همان صفحه را کپی کنید.
5. در `.env` این دو مقدار را جایگزین کنید:

```env
LLM_API_KEY=<API_TOKEN>
LLM_BASE_URL=https://api.cloudflare.com/client/v4/accounts/<ACCOUNT_ID>/ai/v1
LLM_MODEL=@cf/openai/gpt-oss-120b
LLM_FALLBACK_MODELS=@cf/zai-org/glm-4.7-flash,@cf/google/gemma-4-26b-a4b-it
LLM_EXTRA_BODY={"reasoning_effort":"low"}
```

6. اتصال را تست کنید: `.venv\Scripts\python.exe check_llm.py`

> اگر مدل اصلی خطای ۴۲۹/۵xx یا پاسخ خالی داد، کد خودکار مدل بعدی را در `LLM_FALLBACK_MODELS` امتحان می‌کند.
> `LLM_EXTRA_BODY` سطح استدلال مدل را سبک نگه می‌دارد (سریع‌تر و کم‌مصرف‌تر). اگر درگاهی پارامتر اضافی را نپذیرد، کد خودکار بدون آن دوباره تلاش می‌کند.
> برای GLM می‌توانید موقتاً `{"chat_template_kwargs":{"enable_thinking":false}}` بگذارید.

### اگر `api.telegram.org` از شبکهٔ شما مسدود بود
- VPN سیستمی (حالت TUN/system-wide) را روشن کنید، یا
- یک پروکسی محلی را با متغیر `HTTPS_PROXY=http://127.0.0.1:<port>` به برنامه بدهید، یا
- در Cloudflare یک Worker ساده به‌عنوان reverse proxy برای `api.telegram.org` بسازید و آدرس آن را در `.env` جلوی `TELEGRAM_API_BASE=` بگذارید (پیش‌فرض `https://api.telegram.org`).

### گزینه‌های جایگزین (تست‌شده از ایران، ۲۰۲۶-۱۲)

| سرویس | سهمیه رایگان | ثبت‌نام | نکته |
|---|---|---|---|
| OVHcloud AI Endpoints | ۲ درخواست/دقیقه به ازای هر مدل — بدون کلید | ندارد | برای تست سریع خوب؛ با `LLM_FALLBACK_MODELS` |
| Kilo Gateway | ~۲۰ RPM هر IP — بدون کلید | ندارد | مدل‌های `:free`؛ بعضی مدل‌ها rate-limit بالا دستی دارند |
| SambaNova Cloud | ۲۰ درخواست و ۲۰۰K توکن در روز | رایگان، بدون کارت | کیفیت خوب ولی سقف روزانه‌اش برای ۶ پست + تلاش مجدد تنگ است |
| Agnes AI | ۲۰ RPM | رایگان | مدل `agnes-2.0-flash` |
| Z.AI مستقیم | `GLM-4.7-Flash` رایگان | نیاز به ثبت‌نام | سقف مشخصی اعلام نکرده؛ گاهی پاسخ «busy» می‌دهد |

- ❌ مسدود/غیرقابل استفاده از ایران: Groq، OpenRouter، Cerebras، Google Gemini (سیاست رسمی)، GitHub Models (از ۳۰ ژوئیه ۲۰۲۶ تعطیل شد)، NVIDIA NIM (ثبت‌نام مسدود)، Mistral API رایگان (پلن Experiment دیگر API رایگان ندارد).
- با `LLM_AUTH=false` هدر Authorization فرستاده نمی‌شود و `LLM_API_KEY` لازم نیست (درگاه‌های بدون کلید).

## نکات و گام‌های بعدی (بخش ۸ سند)

1. **ایجنت Visual**: تولید خودکار کاور و ارسال با `sendPhoto` (تابع `send_photo` آماده است).
2. **ایجنت رصد اخبار (RSS/جستجو)**: `ai_news` بدون ورودی خبری واقعی، خبر نمی‌سازد؛ فعلاً با `--context-file` یا `--topic` منابع خبری را بدهید تا بعداً اتصال RSS اضافه شود.
3. **ایجنت پاسخگویی** به کامنت‌های کانال
4. **داشبورد آمار** (دریافت آمار واقعی کانال از Bot API)
5. **آرشیو و بازنشر هوشمند** پست‌های پربازدید بعد از ۳۰ روز

## اجرای دائمی با cron سیستمی (جایگزین scheduler.py)

```cron
45 7 * * * cd /opt/channel-bot && .venv/bin/python scheduler.py >> logs/run.log 2>&1
```

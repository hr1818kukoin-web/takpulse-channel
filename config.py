"""تنظیمات پروژه: خواندن .env، ستون‌های محتوایی و تقویم انتشار.

بر اساس سند «بسته تحویل پروژه: کانال تلگرام تکنولوژی + سیستم چندایجنتی خودکار».
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import time
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:  # اگر python-dotenv نصب نبود، برنامه بدون آن هم اجرا می‌شود
    def load_dotenv(*args, **kwargs):  # type: ignore
        return False

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name) or default).strip()


def get_tz():
    """منطقه زمانی تنظیم‌شده؛ اگر داده‌های منطقه زمانی نصب نباشد، UTC+03:30."""
    try:
        from zoneinfo import ZoneInfo

        return ZoneInfo(TZ)
    except Exception:
        from datetime import timedelta, timezone

        return timezone(timedelta(hours=3, minutes=30))


# ---------- تنظیمات اصلی (از .env) ----------
TELEGRAM_BOT_TOKEN = _env("TELEGRAM_BOT_TOKEN")
CHANNEL_ID = _env("CHANNEL_ID")  # شناسه عددی (مثل -1001234567890) یا @username کانال
# آدرس Bot API تلگرام؛ اگر دسترسی مستقیم به api.telegram.org مسدود بود، آدرس پروکسی/Worker خود را بگذارید
TELEGRAM_API_BASE = _env("TELEGRAM_API_BASE", "https://api.telegram.org")
LLM_API_KEY = _env("LLM_API_KEY")
LLM_BASE_URL = _env("LLM_BASE_URL", "https://open.bigmodel.cn/api/paas/v4")
LLM_MODEL = _env("LLM_MODEL", "glm-4-flash")
# درگاه‌های بدون کلید (مثل OVHcloud یا Kilo): LLM_AUTH=false تا هدر Authorization فرستاده نشود
LLM_AUTH = _env("LLM_AUTH", "true").lower() not in {"0", "false", "no", "off"}
# مدل‌های جایگزین برای چرخش خودکار در صورت 429/خطا (با ویرگول جدا شوند؛ اختیاری)
LLM_FALLBACK_MODELS = [m.strip() for m in _env("LLM_FALLBACK_MODELS").split(",") if m.strip()]


def _json_object(raw: str) -> dict:
    """تبدیل رشته JSON به dict؛ در صورت خطا dict خالی."""
    if not raw:
        return {}
    try:
        value = json.loads(raw)
        return value if isinstance(value, dict) else {}
    except ValueError:
        return {}


# پارامترهای اضافی JSON که به بدنهٔ درخواست chat/completions اضافه می‌شوند (اختیاری)
# مثال برای Cloudflare/GLM: {"chat_template_kwargs":{"enable_thinking":false}}
LLM_EXTRA_BODY = _json_object(_env("LLM_EXTRA_BODY"))
TZ = _env("TZ", "Asia/Tehran")

# اگر false باشد، پست‌ها فقط در پوشه output/ ذخیره می‌شوند و منتشر نمی‌شوند
AUTO_PUBLISH = _env("AUTO_PUBLISH", "true").lower() in {"1", "true", "yes", "on"}
# امضای اختیاری انتهای پست‌ها (مثلاً @TakPulse)
CHANNEL_HANDLE = _env("CHANNEL_HANDLE")

# ---------- مسیرها ----------
OUTPUT_DIR = BASE_DIR / "output"
DATA_DIR = BASE_DIR / "data"
PUBLISHED_FILE = DATA_DIR / "published.json"
TOPICS_FILE = DATA_DIR / "topics.json"
PLANS_DIR = DATA_DIR / "plans"


@dataclass(frozen=True)
class Slot:
    """یک نوبت انتشار در تقویم هفتگی."""

    key: str
    title: str
    agent: str
    kind: str  # news | tip | tutorial | engagement | report
    emoji: str
    color: str
    hashtag: str
    at: time
    days: tuple[int, ...] | None = None  # None = هر روز؛ 4 = جمعه (python weekday)
    style: str = ""


# ---------- ستون‌های محتوایی و تقویم هفتگی (بخش ۱ سند) ----------
SLOTS: tuple[Slot, ...] = (
    Slot(
        key="ai_news",
        title="خبر روز AI",
        agent="D1",
        kind="news",
        emoji="🤖",
        color="بنفش",
        hashtag="#AI_News",
        at=time(8, 0),
        style="خبر کوتاه + لینک منبع",
    ),
    Slot(
        key="hardware_tip",
        title="نکته سخت‌افزار",
        agent="D3",
        kind="tip",
        emoji="🖥",
        color="سبز",
        hashtag="#Hardware_Tip",
        at=time(10, 30),
        style="نکته کوتاه",
    ),
    Slot(
        key="network_101",
        title="آموزش شبکه",
        agent="D4",
        kind="tutorial",
        emoji="🌐",
        color="آبی",
        hashtag="#Network_101",
        at=time(13, 0),
        style="آموزش + دستور/شماتیک",
    ),
    Slot(
        key="tutorial",
        title="آموزش اصلی (AI/برنامه‌نویسی)",
        agent="D2",
        kind="tutorial",
        emoji="📚",
        color="فیروزه‌ای",
        hashtag="#Tutorial",
        at=time(16, 0),
        style="آموزش بلند + کد",
    ),
    Slot(
        key="engagement",
        title="تعامل",
        agent="E1",
        kind="engagement",
        emoji="💬",
        color="نارنجی",
        hashtag="#Engagement",
        at=time(20, 0),
        style="نظرسنجی یا سؤال روز",
    ),
    Slot(
        key="weekly_report",
        title="خلاصه هفته + تحلیل آمار",
        agent="A6",
        kind="report",
        emoji="📊",
        color="خاکستری",
        hashtag="#Weekly_Report",
        at=time(18, 0),
        days=(4,),  # فقط جمعه
        style="گزارش",
    ),
)

SLOTS_BY_KEY: dict[str, Slot] = {s.key: s for s in SLOTS}

# ترتیب روزهای هفته برای APScheduler (python weekday: mon=0 ... sun=6)
DAY_NAMES = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def slots_for_weekday(weekday: int) -> list[Slot]:
    """نوبت‌های انتشار یک روز هفته (0=دوشنبه ... 4=جمعه ... 6=یکشنبه)."""
    return [s for s in SLOTS if s.days is None or weekday in s.days]

"""ایجنت مدیر: برنامه‌ریزی روز، تولید با ایجنت‌ها، کنترل کیفیت و انتشار.

جریان کار هر نوبت:
  ۱) موضوع از برنامه‌ریز محتوا (A1) گرفتن
  ۲) فراخوانی ایجنت نویسنده همان ستون (D1..D4 / E1 / A6)
  ۳) کنترل کیفیت (طول، هشتگ، لینک منبع خبر، دعوت به تعامل)
  ۴) در صورت رد شدن: یک بار اصلاح با بازخورد مدیر
  ۵) ذخیره در output/YYYY-MM-DD/ و انتشار در تلگرام (اگر AUTO_PUBLISH روشن باشد)
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import agents
import config
import telegram_publish as tg
from config import SLOTS_BY_KEY, Slot, slots_for_weekday

DEFAULT_TOPICS: dict[str, str] = {
    "ai_news": "مهم‌ترین خبر روز هوش مصنوعی",
    "hardware_tip": "یک نکته کاربردی برای انتخاب یا عیب‌یابی قطعات سخت‌افزاری",
    "network_101": "یک مفهوم پایه شبکه با مثال عملی",
    "tutorial": "یک آموزش گام‌به‌گام کاربردی برنامه‌نویسی یا هوش مصنوعی",
    "engagement": "نظرسنجی یا سؤال روز درباره فناوری، هوش مصنوعی یا برنامه‌نویسی",
    "weekly_report": "گزارش هفتگی کانال",
}

# بازه مجاز تعداد کلمه برای کنترل کیفیت (با کمی رواداری نسبت به پرامپت‌ها)
WORD_LIMITS: dict[str, tuple[int, int]] = {
    "news": (100, 420),
    "tip": (35, 220),
    "tutorial": (90, 900),
    "engagement": (15, 300),
    "report": (80, 700),
}

TAG_RE = re.compile(r"<[^>]+>")
URL_RE = re.compile(r"https?://\S+")
URL_ATTR_RE = re.compile(r"""href=["'](https?://[^"']+)["']""", re.IGNORECASE)
URL_TEXT_RE = re.compile(r"""https?://[^\s<>"']+""")
PLACEHOLDER_HOSTS = {"example.com", "example.org", "example.net", "test.com", "localhost"}
HTML_ENTITIES = {
    "&amp;": "&",
    "&lt;": "<",
    "&gt;": ">",
    "&quot;": '"',
    "&#39;": "'",
    "&nbsp;": " ",
}


# ---------- ابزارهای زمانی و فایل ----------
def now_local() -> datetime:
    return datetime.now(config.get_tz())


def today_str() -> str:
    return now_local().strftime("%Y-%m-%d")


def _read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _out_dir(day: str) -> Path:
    directory = config.OUTPUT_DIR / day
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def missing_config(need_telegram: bool = True) -> list[str]:
    """کلیدهای تنظیماتی که خالی مانده‌اند."""
    missing: list[str] = []
    if config.LLM_AUTH and not config.LLM_API_KEY:
        missing.append("LLM_API_KEY")
    if need_telegram:
        if not config.TELEGRAM_BOT_TOKEN:
            missing.append("TELEGRAM_BOT_TOKEN")
        if not config.CHANNEL_ID:
            missing.append("CHANNEL_ID")
    return missing


# ---------- موضوعات و برنامه روزانه ----------
def load_recent_topics(days: int = 14, today: date | None = None) -> list[dict]:
    today = today or now_local().date()
    cutoff = today - timedelta(days=days)
    items = _read_json(config.TOPICS_FILE, [])
    if not isinstance(items, list):
        return []
    result = []
    for item in items:
        if not isinstance(item, dict):
            continue
        try:
            item_date = date.fromisoformat(str(item.get("date", "")))
        except ValueError:
            continue
        if item_date >= cutoff:
            result.append(item)
    return result


def record_topic(column: str, topic: str, day: str | None = None) -> None:
    day = day or today_str()
    items = _read_json(config.TOPICS_FILE, [])
    if not isinstance(items, list):
        items = []
    items.append({"date": day, "column": column, "topic": topic})
    # فقط ۶۰ روز اخیر را نگه می‌داریم تا فایل بزرگ نشود
    cutoff = now_local().date() - timedelta(days=60)
    kept = []
    for item in items:
        try:
            if date.fromisoformat(str(item.get("date", ""))) >= cutoff:
                kept.append(item)
        except ValueError:
            continue
    _write_json(config.TOPICS_FILE, kept)


def get_plan(day: str) -> dict[str, str]:
    """برنامه موضوعی روز را از برنامه‌ریز A1 می‌گیرد و کش می‌کند."""
    plan_file = config.PLANS_DIR / f"{day}.json"
    cached = _read_json(plan_file, None)
    if isinstance(cached, dict) and cached:
        return cached

    try:
        plan = agents.plan_topics(load_recent_topics(), day)
    except Exception as exc:
        print(f"[هشدار] برنامه‌ریز محتوا ناموفق بود ({exc})؛ موضوعات پیش‌فرض استفاده می‌شود.")
        plan = {}

    for key in agents.PLANNER_COLUMNS:
        plan.setdefault(key, DEFAULT_TOPICS[key])
    _write_json(plan_file, plan)
    return plan


# ---------- کنترل کیفیت ----------
def _plain_text(html: str) -> str:
    text = TAG_RE.sub(" ", html)
    for entity, char in HTML_ENTITIES.items():
        text = text.replace(entity, char)
    return " ".join(text.split())


def _word_count(html: str) -> int:
    return len(_plain_text(html).split())


def _clean_url(url: str) -> str:
    return url.strip().rstrip(".,;:!?)]}»،؛…")


def _extract_urls(html: str) -> set[str]:
    """لینک‌ها را هم از href و هم از متن قابل‌مشاهده بیرون می‌کشد."""
    urls: set[str] = set()
    for match in URL_ATTR_RE.findall(html or ""):
        cleaned = _clean_url(match)
        if cleaned:
            urls.add(cleaned)
    plain = TAG_RE.sub(" ", html or "")
    for entity, char in HTML_ENTITIES.items():
        plain = plain.replace(entity, char)
    for match in URL_TEXT_RE.findall(plain):
        cleaned = _clean_url(match)
        if cleaned:
            urls.add(cleaned)
    return urls


def _host(url: str) -> str:
    return urlparse(url).netloc.lower().removeprefix("www.")


def quality_issues(slot: Slot, content: dict, context: str = "") -> list[str]:
    """چک‌لیست کیفیت مدیر؛ لیست ایرادها (خالی = قبول)."""
    issues: list[str] = []

    if content.get("kind") == "poll":
        question = str(content.get("question", "")).strip()
        options = [str(o).strip() for o in content.get("options", []) if str(o).strip()]
        if len(question) < 8:
            issues.append("متن سؤال نظرسنجی خیلی کوتاه است.")
        if len(question) > 300:
            issues.append("متن سؤال نظرسنجی بیش از ۳۰۰ نویسه است.")
        if not (2 <= len(options) <= 10):
            issues.append("نظرسنجی باید بین ۲ تا ۱۰ گزینه داشته باشد.")
        if any(len(o) > 100 for o in options):
            issues.append("هر گزینه نظرسنجی حداکثر ۱۰۰ نویسه باشد.")
        return issues

    text = str(content.get("text", "") or "")
    if not text.strip():
        return ["متن پست خالی است."]

    words = _word_count(text)
    low, high = WORD_LIMITS[slot.kind]
    if words < low:
        issues.append(f"متن کوتاه است ({words} کلمه؛ حداقل {low}).")
    if words > high:
        issues.append(f"متن بلند است ({words} کلمه؛ حداکثر {high}).")
    if slot.hashtag not in text:
        issues.append(f"هشتگ ستون ({slot.hashtag}) در متن نیست.")
    if slot.kind == "news":
        if not context.strip():
            issues.append("منبع خبری ورودی وجود ندارد؛ بدون منبع واقعی خبر منتشر نمی‌شود.")
        else:
            text_urls = _extract_urls(text)
            source_urls = {_clean_url(u) for u in _extract_urls(context)}
            if not text_urls:
                issues.append("لینک منبع خبر در متن نیست.")
            else:
                if any(_host(u) in PLACEHOLDER_HOSTS for u in text_urls):
                    issues.append("لینک منبع در متن جعلی/نمونه است.")
                if source_urls:
                    matched = any(
                        tu.rstrip("/") == su.rstrip("/") for tu in text_urls for su in source_urls
                    )
                    if not matched:
                        issues.append("لینک منبع در متن با لینک‌های منابع خبری ورودی مطابقت ندارد.")
    if "؟" not in text and "?" not in text:
        issues.append("دعوت به تعامل (سؤال پایانی) در متن نیست.")
    return issues


# ---------- تولید و اصلاح ----------
def _finalize(slot: Slot, text: str) -> str:
    """قالب‌بندی نهایی: تضمین هشتگ ستون و افزودن امضای کانال."""
    text = (text or "").strip()
    if slot.hashtag not in text:
        text = f"{slot.hashtag}\n\n{text}"
    if config.CHANNEL_HANDLE and config.CHANNEL_HANDLE not in text:
        text = f"{text}\n\n🔹 {config.CHANNEL_HANDLE}"
    return text


def generate_for_slot(slot: Slot, topic: str, context: str = "") -> dict:
    """فراخوانی ایجنت نویسنده مناسب ستون."""
    if slot.key == "ai_news":
        return {"kind": "text", "text": _finalize(slot, agents.write_ai_news(topic, context))}
    if slot.key == "hardware_tip":
        return {"kind": "text", "text": _finalize(slot, agents.write_hardware(topic))}
    if slot.key == "network_101":
        return {"kind": "text", "text": _finalize(slot, agents.write_network(topic))}
    if slot.key == "tutorial":
        return {"kind": "text", "text": _finalize(slot, agents.write_tutorial(topic, context))}
    if slot.key == "engagement":
        content = agents.write_engagement(topic)
        if content["kind"] == "text":
            content["text"] = _finalize(slot, content["text"])
        return content
    if slot.key == "weekly_report":
        return {"kind": "text", "text": _finalize(slot, agents.write_weekly_report(weekly_stats()))}
    raise ValueError(f"ستون ناشناخته: {slot.key}")


def _fix_content(slot: Slot, content: dict, issues: list[str], topic: str, context: str = "") -> dict:
    """بازگرداندن محتوای ردشده به ایجنت با دلیل، برای یک بار اصلاح."""
    if slot.kind == "engagement":
        hint = f"{topic}\n(نسخه قبلی این ایرادها را داشت: {'؛ '.join(issues)})"
        fixed = agents.write_engagement(hint)
        if fixed["kind"] == "text":
            fixed["text"] = _finalize(slot, fixed["text"])
        return fixed
    if slot.kind == "news":
        # اصلاح خبر باید با همان منابع ورودی انجام شود تا لینک منبع حفظ شود
        fixed_news = agents.write_ai_news(topic, context, feedback="\n".join(f"- {issue}" for issue in issues))
        return {"kind": "text", "text": _finalize(slot, fixed_news)}
    fixed_text = agents.fix_text(slot.key, content.get("text", ""), issues)
    return {"kind": "text", "text": _finalize(slot, fixed_text)}


def _content_digest(content: dict) -> str:
    if content.get("kind") == "poll":
        raw = str(content.get("question", "")) + "|" + "|".join(str(o) for o in content.get("options", []))
        return tg.content_hash(raw)
    return tg.content_hash(str(content.get("text", "")))


# ---------- آمار هفته (برای A6) ----------
def weekly_stats() -> dict:
    """آمار ساده هفته از روی پست‌های ثبت‌شده (هفته از شنبه شروع می‌شود)."""
    today = now_local().date()
    week_start = today - timedelta(days=(today.weekday() + 2) % 7)
    published = tg.load_published()
    by_column: dict[str, int] = {}
    total = 0
    for meta in published.values():
        if not isinstance(meta, dict):
            continue
        try:
            post_date = date.fromisoformat(str(meta.get("date", "")))
        except ValueError:
            continue
        if post_date >= week_start:
            column = str(meta.get("column", "نامشخص"))
            by_column[column] = by_column.get(column, 0) + 1
            total += 1

    return {
        "week_start": week_start.isoformat(),
        "date": today.isoformat(),
        "total_posts_this_week": total,
        "by_column": by_column,
        "note": "آمار بازدید و رشد اعضا هنوز از تلگرام دریافت نمی‌شود؛ این گزارش فقط بر اساس تعداد پست‌های منتشرشده است.",
    }


# ---------- اجرای یک نوبت ----------
def run_slot(
    slot_key: str,
    *,
    topic: str | None = None,
    context: str = "",
    dry_run: bool = False,
) -> dict:
    """یک ستون را تولید (و در صورت فعال بودن، منتشر) می‌کند و نتیجه را برمی‌گرداند."""
    slot = SLOTS_BY_KEY[slot_key]
    day = today_str()

    if topic is None:
        if slot.key in agents.PLANNER_COLUMNS:
            topic = get_plan(day).get(slot.key) or DEFAULT_TOPICS[slot.key]
        else:
            topic = DEFAULT_TOPICS[slot.key]
        if slot.key == "ai_news" and context.strip():
            # موضوع خبر باید از خود منابع خبری بیاید، نه موضوع عمومی برنامه‌ریز
            topic = "مهم‌ترین خبر روز هوش مصنوعی از میان منابع خبری ورودی"

    content = generate_for_slot(slot, topic, context)
    issues = quality_issues(slot, content, context)

    if issues:
        content = _fix_content(slot, content, issues, topic, context)
        issues = quality_issues(slot, content, context)

    if slot.key in agents.PLANNER_COLUMNS:
        record_topic(slot.key, topic, day)

    # ذخیره خروجی در output/YYYY-MM-DD/
    if content.get("kind") == "poll":
        draft_path = _out_dir(day) / f"{slot.key}.json"
        draft_path.write_text(json.dumps(content, ensure_ascii=False, indent=2), encoding="utf-8")
    else:
        draft_path = _out_dir(day) / f"{slot.key}.md"
        draft_path.write_text(str(content.get("text", "")), encoding="utf-8")

    result: dict[str, Any] = {
        "slot": slot.key,
        "title": slot.title,
        "topic": topic,
        "date": day,
        "status": "draft",
        "draft": str(draft_path),
        "issues": issues,
    }

    if issues:
        result["status"] = "needs_review"  # بعد از یک بار اصلاح هنوز معیارها را ندارد
        return result

    if dry_run or not config.AUTO_PUBLISH:
        result["status"] = "generated"  # پیش‌نویس آماده است؛ انتشار انجام نشد
        return result

    digest = _content_digest(content)
    if tg.is_published(digest):
        result["status"] = "duplicate"  # ضدتکرار: این محتوا قبلاً منتشر شده است
        return result

    if content.get("kind") == "poll":
        response = tg.send_poll(content["question"], content["options"])
    else:
        response = tg.send_message(content["text"])

    message_id = (response.get("result") or {}).get("message_id")
    tg.mark_published(
        digest,
        {
            "column": slot.key,
            "title": slot.title,
            "date": day,
            "kind": content.get("kind", "text"),
            "message_id": message_id,
        },
    )
    result["status"] = "published"
    result["message_id"] = message_id
    return result


# ---------- اجرای کل روز ----------
def run_day(
    *,
    only: list[str] | None = None,
    dry_run: bool = False,
    topic: str | None = None,
    context: str = "",
) -> list[dict]:
    """نوبت‌های امروز (یا ستون‌های مشخص‌شده) را پشت سر هم اجرا می‌کند."""
    if only:
        slots = [SLOTS_BY_KEY[key] for key in only]
    else:
        slots = slots_for_weekday(now_local().weekday())

    if topic and len(slots) > 1:
        raise ValueError("گزینه topic فقط وقتی یک ستون انتخاب شده باشد معتبر است.")

    results: list[dict] = []
    for slot in slots:
        try:
            results.append(
                run_slot(
                    slot.key,
                    topic=topic if len(slots) == 1 else None,
                    context=context,
                    dry_run=dry_run,
                )
            )
        except Exception as exc:  # یک ستون خراب، بقیه روز را متوقف نکند
            results.append({"slot": slot.key, "title": slot.title, "status": "error", "error": str(exc)})
    return results

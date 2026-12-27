"""ایجنت‌های روزانه محتوا: D1..D4، برنامه‌ریز A1، ایجنت تعامل E1 و گزارش هفته A6."""
from __future__ import annotations

import json
import re
from typing import Any

import llm
import prompts

# ستون‌هایی که برنامه‌ریز برایشان موضوع پیشنهاد می‌دهد
PLANNER_COLUMNS = ("ai_news", "hardware_tip", "network_101", "tutorial")

# پرامپت سیستمی هر ستون (برای تولید و اصلاح)
SYSTEM_PROMPTS: dict[str, str] = {
    "ai_news": prompts.D1_AI_NEWS,
    "hardware_tip": prompts.D3_HARDWARE,
    "network_101": prompts.D4_NETWORK,
    "tutorial": prompts.D2_TUTORIAL,
    "engagement": prompts.ENGAGEMENT,
    "weekly_report": prompts.ANALYTICS,
}


def extract_json(text: str) -> Any:
    """اولین آبجکت یا آرایه JSON را از پاسخ مدل بیرون می‌کشد."""
    if not text:
        return None
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.S)
    try:
        return json.loads(cleaned)
    except Exception:
        pass
    for opener, closer in (("{", "}"), ("[", "]")):
        start = text.find(opener)
        end = text.rfind(closer)
        if start != -1 and end > start:
            try:
                return json.loads(text[start:end + 1])
            except Exception:
                continue
    return None


# ---------- A1 — برنامه‌ریز محتوا ----------
def plan_topics(recent: list[dict], today: str) -> dict[str, str]:
    """برای هر ستون محتوایی امروز یک موضوع پیشنهاد می‌دهد (بدون تکرار ۱۴ روز گذشته)."""
    lines = [
        f"- [{item.get('column', '?')}] {item.get('topic', '')}"
        for item in recent[-40:]
        if item.get("topic")
    ]
    recent_text = "\n".join(lines) or "(موضوعی ثبت نشده است)"
    user = (
        f"تاریخ امروز (به وقت تهران): {today}\n\n"
        f"موضوعات اخیر (تکرار نکن):\n{recent_text}\n\n"
        "برای هر یک از این چهار ستون دقیقاً یک موضوع پیشنهاد بده: "
        "ai_news، hardware_tip، network_101، tutorial\n"
        'خروجی فقط JSON: [{"column": "...", "topic": "...", "angle": "..."}]'
    )
    raw = llm.chat(prompts.A1_PLANNER, user, temperature=0.9)
    data = extract_json(raw)

    plan: dict[str, str] = {}
    if isinstance(data, list):
        for item in data:
            if not isinstance(item, dict):
                continue
            column = item.get("column")
            topic = item.get("topic")
            if column in PLANNER_COLUMNS and topic:
                plan[column] = str(topic).strip()
    elif isinstance(data, dict):
        for column in PLANNER_COLUMNS:
            value = data.get(column)
            if isinstance(value, dict):
                value = value.get("topic")
            if value:
                plan[column] = str(value).strip()
    return plan


# ---------- D1..D4 — نویسندگان محتوا ----------
def write_ai_news(topic: str, context: str = "", feedback: str = "") -> str:
    source = context.strip()
    if source:
        user = (
            "از میان خبرهای منابع زیر، مهم‌ترین خبر روز هوش مصنوعی را انتخاب کن و پست را بر اساس آن بنویس. "
            "لینک منبع را عیناً از همین منابع بردار. موضوع پیشنهادی برنامه‌ریز فقط راهنماست؛ اگر در منابع پشتیبانی نمی‌شود آن را نادیده بگیر.\n\n"
            f"موضوع پیشنهادی: {topic}\n\n"
            "اطلاعات و منابع ورودی (فقط از این‌ها استفاده کن؛ خبری از خودت نساز):\n"
            f"{source}"
        )
    else:
        user = (
            f"موضوع/زاویه پیشنهادی: {topic}\n\n"
            "اطلاعات و منابع ورودی (فقط از این‌ها استفاده کن؛ چون خالی است خبری از خودت نساز):\n(ورودی خبری در دسترس نیست)"
        )
    if feedback.strip():
        user += f"\n\nبازخورد کنترل کیفیت (نسخه قبلی این ایرادها را داشت؛ اصلاح کن):\n{feedback.strip()}"
    return llm.chat(prompts.D1_AI_NEWS, user, temperature=0.4)


def write_tutorial(topic: str, context: str = "") -> str:
    user = f"موضوع آموزش: {topic}"
    if context.strip():
        user += f"\n\nمنابع/یادداشت ورودی:\n{context.strip()}"
    return llm.chat(prompts.D2_TUTORIAL, user, temperature=0.5)


def write_hardware(topic: str) -> str:
    user = f"موضوع نکته سخت‌افزاری: {topic}"
    return llm.chat(prompts.D3_HARDWARE, user, temperature=0.6)


def write_network(topic: str) -> str:
    user = f"موضوع آموزش شبکه: {topic}"
    return llm.chat(prompts.D4_NETWORK, user, temperature=0.5)


# ---------- E1 — ایجنت تعامل (نظرسنجی یا پست متنی) ----------
def write_engagement(topic: str) -> dict:
    raw = llm.chat(prompts.ENGAGEMENT, f"موضوع/مناسبت: {topic}", temperature=0.9)
    data = extract_json(raw)
    if isinstance(data, dict):
        if data.get("type") == "poll" and data.get("question") and isinstance(data.get("options"), list):
            options = [str(o).strip()[:100] for o in data["options"] if str(o).strip()]
            question = str(data["question"]).strip()[:300]
            if question and len(options) >= 2:
                return {"kind": "poll", "question": question, "options": options[:10]}
        if data.get("text"):
            return {"kind": "text", "text": str(data["text"]).strip()}
    # اگر مدل JSON معتبر نداد، همان متن را به‌عنوان پست متنی نگه می‌داریم
    return {"kind": "text", "text": raw.strip()}


# ---------- A6 — گزارش هفتگی ----------
def write_weekly_report(stats: dict) -> str:
    user = "آمار این هفته (JSON):\n" + json.dumps(stats, ensure_ascii=False, indent=2)
    return llm.chat(prompts.ANALYTICS, user, temperature=0.6)


# ---------- اصلاح محتوا طبق بازخورد کنترل کیفیت ----------
def fix_text(column_key: str, text: str, issues: list[str]) -> str:
    """نسخه اصلاح‌شده پست را با همان پرامپت ستون و بازخورد ایرادها می‌خواهد."""
    system = SYSTEM_PROMPTS[column_key]
    issues_text = "\n".join(f"- {issue}" for issue in issues)
    user = (
        "پست زیر توسط کنترل کیفیت رد شد.\n"
        f"مشکلات:\n{issues_text}\n\n"
        f"متن فعلی پست:\n{text}\n\n"
        "نسخه اصلاح‌شده را فقط به‌صورت متن نهایی پست (بدون هیچ توضیح اضافه) بنویس."
    )
    return llm.chat(system, user, temperature=0.4)

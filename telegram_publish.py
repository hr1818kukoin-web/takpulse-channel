"""ارسال به کانال تلگرام با Bot API (sendMessage / sendPhoto / sendPoll) + ضدتکرار.

پست‌های منتشرشده بر اساس هش متن در data/published.json ثبت می‌شوند تا هیچ
مطلبی دو بار منتشر نشود.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

import requests

import config

API_ROOT = "{base}/bot{token}/{method}"


# ---------- ذخیره‌سازی ضدتکرار ----------
def load_published() -> dict:
    try:
        data = json.loads(config.PUBLISHED_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_published(data: dict) -> None:
    config.PUBLISHED_FILE.parent.mkdir(parents=True, exist_ok=True)
    config.PUBLISHED_FILE.write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def content_hash(text: str) -> str:
    normalized = " ".join(text.split())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:24]


def is_published(key: str) -> bool:
    return key in load_published()


def mark_published(key: str, meta: dict) -> None:
    data = load_published()
    entry = dict(meta)
    entry.setdefault("published_at", datetime.now().isoformat(timespec="seconds"))
    data[key] = entry
    _save_published(data)


# ---------- فراخوانی API ----------
def _call(method: str, payload: dict, files: dict | None = None) -> dict:
    if not config.TELEGRAM_BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN تنظیم نشده است.")
    url = API_ROOT.format(
        base=config.TELEGRAM_API_BASE.rstrip("/"), token=config.TELEGRAM_BOT_TOKEN, method=method
    )
    response = requests.post(url, data=payload, files=files, timeout=60)
    try:
        data = response.json()
    except Exception:
        response.raise_for_status()
        raise RuntimeError(f"پاسخ نامعتبر از تلگرام: {response.text[:300]}")
    if not data.get("ok"):
        raise RuntimeError(
            f"خطای Telegram API در {method}: {data.get('description')} "
            f"(کد {data.get('error_code')})"
        )
    return data


def _needs_plain_retry(error: RuntimeError) -> bool:
    msg = str(error).lower()
    return any(part in msg for part in ("parse", "entit", "unsupported start tag", "can't find end tag"))


def send_message(text: str, chat_id: str | None = None) -> dict:
    """ارسال پیام متنی با HTML؛ اگر HTML نامعتبر بود، یک بار ساده (بدون تگ) می‌فرستد."""
    chat_id = chat_id or config.CHANNEL_ID
    try:
        return _call(
            "sendMessage",
            {"chat_id": chat_id, "text": text, "parse_mode": "HTML"},
        )
    except RuntimeError as exc:
        if _needs_plain_retry(exc):
            plain = re.sub(r"<[^>]+>", "", text)
            return _call("sendMessage", {"chat_id": chat_id, "text": plain})
        raise


def send_photo(photo_path: str | Path, caption: str = "", chat_id: str | None = None) -> dict:
    chat_id = chat_id or config.CHANNEL_ID
    path = Path(photo_path)
    with path.open("rb") as file_obj:
        return _call(
            "sendPhoto",
            {"chat_id": chat_id, "caption": caption, "parse_mode": "HTML"},
            files={"photo": (path.name, file_obj)},
        )


def send_poll(question: str, options: list[str], chat_id: str | None = None) -> dict:
    chat_id = chat_id or config.CHANNEL_ID
    payload = {
        "chat_id": chat_id,
        "question": question[:300],
        "options": json.dumps([str(o)[:100] for o in options[:10]], ensure_ascii=False),
        "is_anonymous": "true",
    }
    return _call("sendPoll", payload)

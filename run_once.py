"""اجرای یک‌باره چرخه تولید و انتشار برای تست دستی.

نمونه‌ها:
    python run_once.py                      # همه نوبت‌های امروز
    python run_once.py --dry-run            # فقط تولید و ذخیره، بدون انتشار
    python run_once.py --slot tutorial --dry-run
    python run_once.py --slot ai_news --context-file news.txt
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import config
import manager
from config import SLOTS_BY_KEY


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    parser = argparse.ArgumentParser(description="اجرای یک‌باره چرخه تولید محتوا و انتشار")
    parser.add_argument(
        "--slot",
        action="append",
        choices=list(SLOTS_BY_KEY),
        help="فقط این ستون(ها) اجرا شود؛ می‌توان چند بار تکرار کرد",
    )
    parser.add_argument("--dry-run", action="store_true", help="فقط تولید و ذخیره؛ بدون انتشار در تلگرام")
    parser.add_argument("--topic", help="موضوع دلخواه (وقتی فقط یک ستون انتخاب شده)")
    parser.add_argument("--context-file", help="فایل متنی حاوی اخبار/منابع ورودی برای ایجنت خبر و آموزش")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="اگر وضعیت هیچ نوبتی «published» (یا در dry-run «generated») نبود، کد خروج غیرصفر برگردان",
    )
    args = parser.parse_args()

    will_publish = (not args.dry_run) and config.AUTO_PUBLISH
    missing = manager.missing_config(need_telegram=will_publish)
    if missing:
        print("این تنظیمات در .env خالی است:", ", ".join(missing))
        if "LLM_API_KEY" in missing:
            print("LLM_API_KEY برای تولید محتوا (حتی با --dry-run) لازم است.")
        else:
            print("برای انتشار در تلگرام این کلیدها لازم است؛ یا با --dry-run تست کن یا AUTO_PUBLISH=false بگذار.")
        return 1

    context = ""
    if args.context_file:
        context = Path(args.context_file).read_text(encoding="utf-8")

    results = manager.run_day(only=args.slot, dry_run=args.dry_run, topic=args.topic, context=context)
    print(json.dumps(results, ensure_ascii=False, indent=2))
    if args.strict:
        ok_statuses = {"published"} if will_publish else {"generated"}
        if any(str(item.get("status")) not in ok_statuses for item in results) or not results:
            return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

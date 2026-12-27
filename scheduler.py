"""زمان‌بند دائمی: طبق تقویم هفتگی، هر روز پست‌ها را تولید و در کانال منتشر می‌کند.

اجرا:
    python scheduler.py
(منطقه زمانی از متغیر TZ در .env خوانده می‌شود؛ پیش‌فرض Asia/Tehran است)
"""
from __future__ import annotations

import sys

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

import config
import manager
from config import DAY_NAMES


def _run(slot_key: str) -> None:
    try:
        result = manager.run_slot(slot_key)
        print(f"[زمان‌بند] {slot_key}: {result.get('status')} | {result.get('draft', '')}")
    except Exception as exc:
        print(f"[زمان‌بند] خطا در اجرای {slot_key}: {exc}")


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    missing = manager.missing_config(need_telegram=True)
    if missing:
        print("تنظیمات ناقص است؛ این کلیدها را در .env بگذار:", ", ".join(missing))
        return 1

    tz = config.get_tz()
    scheduler = BlockingScheduler(timezone=tz)

    print("زمان‌بندی فعال شد (به وقت محلی تنظیم‌شده):")
    for slot in config.SLOTS:
        day_of_week = "*" if slot.days is None else ",".join(DAY_NAMES[d] for d in slot.days)
        days_label = "هر روز" if slot.days is None else day_of_week
        trigger = CronTrigger(
            day_of_week=day_of_week,
            hour=slot.at.hour,
            minute=slot.at.minute,
            timezone=tz,
        )
        scheduler.add_job(
            _run,
            trigger,
            args=[slot.key],
            id=slot.key,
            replace_existing=True,
            misfire_grace_time=3600,
            coalesce=True,
            max_instances=1,
        )
        print(f"  + {slot.title} | {slot.at.strftime('%H:%M')} | {days_label}")

    print("زمان‌بند در حال اجراست. برای توقف Ctrl+C را بزن.")
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

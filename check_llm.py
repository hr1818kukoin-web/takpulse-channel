"""تست سریع اتصال به مدل زبانی: کدام مدل جواب می‌دهد و چقدر طول می‌کشد.

اجرا:
    .venv\\Scripts\\python.exe check_llm.py
"""
from __future__ import annotations

import sys
import time

import config
import llm


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    print("Base URL :", config.LLM_BASE_URL)
    print("AUTH     :", config.LLM_AUTH, "| KEY:", "set" if config.LLM_API_KEY else "empty")
    print("Models   :", llm._models())
    if config.LLM_EXTRA_BODY:
        print("Extra    :", config.LLM_EXTRA_BODY)
    print("در حال تست...")

    started = time.time()
    try:
        out = llm.chat(
            "تو یک دستیار فارسی هستی. کوتاه و دقیق جواب بده.",
            "در یک جمله بگو کاربرد اصلی هوش مصنوعی در آموزش چیست؟",
            temperature=0.3,
            max_tokens=800,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"ناموفق در {time.time() - started:.1f} ثانیه:\n{exc}")
        return 1

    print(f"موفق در {time.time() - started:.1f} ثانیه:\n{out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

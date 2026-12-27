"""کلاینت مدل زبانی (GLM یا هر API سازگار با OpenAI) — با requests مستقیم.

درخواست به endpoint استاندارد `{LLM_BASE_URL}/chat/completions` فرستاده می‌شود؛
بنابراین به نصب SDK جداگانه‌ای نیاز نیست.

قابلیت‌ها:
- درگاه‌های بدون کلید با LLM_AUTH=false (مثل OVHcloud AI Endpoints یا Kilo Gateway)
- چرخش خودکار بین LLM_MODEL و LLM_FALLBACK_MODELS وقتی مدلی ۴۲۹ (سقف سهمیه)،
  ۵xx یا پاسخ خالی (مدل‌های reasoning) بدهد.
- پارامترهای اضافی بدنه با LLM_EXTRA_BODY (JSON) مثل خاموش‌کردن thinking در GLM.
"""
from __future__ import annotations

import requests

import config

RETRYABLE_STATUSES = {404, 408, 429, 500, 502, 503, 504}
EXTRA_BODY_REJECTED = {400, 422}


def _models() -> list[str]:
    models = [config.LLM_MODEL]
    for name in config.LLM_FALLBACK_MODELS:
        if name and name not in models:
            models.append(name)
    return models


def chat(system: str, user: str, *, temperature: float = 0.7, max_tokens: int = 3000) -> str:
    """یک پیام به مدل می‌فرستد و متن پاسخ را برمی‌گرداند."""
    if config.LLM_AUTH and not config.LLM_API_KEY:
        raise RuntimeError("LLM_API_KEY تنظیم نشده است. فایل .env را کامل کن.")
    if not config.LLM_BASE_URL:
        raise RuntimeError("LLM_BASE_URL تنظیم نشده است.")

    url = config.LLM_BASE_URL.rstrip("/") + "/chat/completions"
    headers = {"Content-Type": "application/json"}
    if config.LLM_AUTH:
        headers["Authorization"] = f"Bearer {config.LLM_API_KEY}"

    payload = {
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }

    errors: list[str] = []
    for model in _models():
        payload["model"] = model
        try:
            response = requests.post(url, json={**payload, **config.LLM_EXTRA_BODY}, headers=headers, timeout=120)
            if response.status_code in EXTRA_BODY_REJECTED and config.LLM_EXTRA_BODY:
                # بعضی درگاه‌ها/مدل‌ها پارامتر اضافی (مثل chat_template_kwargs) را نمی‌پذیرند
                response = requests.post(url, json=payload, headers=headers, timeout=120)
        except requests.RequestException as exc:
            errors.append(f"{model}: خطای ارتباط ({exc})")
            continue

        if response.status_code >= 400:
            errors.append(f"{model}: HTTP {response.status_code} — {response.text[:200]}")
            if response.status_code in RETRYABLE_STATUSES:
                continue  # مدل بعدی را امتحان کن
            break  # خطای غیرقابل‌تلاش (مثلاً 401/403)؛ مدل بعدی هم بعید است درست شود

        try:
            data = response.json()
            content = data["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError):
            errors.append(f"{model}: پاسخ نامعتبر — {response.text[:200]}")
            continue

        content = (content or "").strip()
        if not content:
            errors.append(f"{model}: پاسخ خالی (احتمالاً همه توکن‌ها صرف reasoning شد)")
            continue
        return content

    raise RuntimeError("همه مدل‌ها ناموفق بودند:\n" + "\n".join(errors[-5:]))

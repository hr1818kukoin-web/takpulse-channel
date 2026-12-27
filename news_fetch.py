"""دریافت تازه‌ترین اخبار AI از فیدهای RSS برای ستون «خبر روز AI».

خروجی یک فایل متنی است که به‌عنوان context به ایجنت D1 (نویسنده خبر) داده می‌شود.
اگر بعضی فیدها در دسترس نبودند یا خطا دادند، از بقیه فیدها استفاده می‌شود.

اجرا:
    python news_fetch.py --out news_context.txt
    python news_fetch.py --limit 6 --hours 36 --out news_context.txt
"""
from __future__ import annotations

import argparse
import html
import re
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse

import requests

DEFAULT_FEEDS: tuple[tuple[str, str], ...] = (
    ("TechCrunch AI", "https://techcrunch.com/category/artificial-intelligence/feed/"),
    ("The Verge AI", "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml"),
    ("Ars Technica", "https://feeds.arstechnica.com/arstechnica/technology-lab"),
    ("MIT Technology Review AI", "https://www.technologyreview.com/topic/artificial-intelligence/feed"),
)

USER_AGENT = "Mozilla/5.0 (compatible; TakPulseBot/1.0; +https://t.me/TakPulseIR)"
TAG_RE = re.compile(r"<[^>]+>")
SPACE_RE = re.compile(r"\s+")


@dataclass
class Item:
    title: str
    link: str
    source: str
    summary: str = ""
    published: datetime | None = None


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _clean_text(raw: str, limit: int = 500) -> str:
    text = TAG_RE.sub(" ", raw or "")
    text = html.unescape(text)
    text = SPACE_RE.sub(" ", text).strip()
    if len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return text


def _parse_date(raw: str) -> datetime | None:
    value = (raw or "").strip()
    if not value:
        return None
    try:
        parsed = parsedate_to_datetime(value)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except (TypeError, ValueError, IndexError):
        pass
    try:
        iso = value.replace("Z", "+00:00")
        parsed = datetime.fromisoformat(iso)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except ValueError:
        return None


def _child_text(element: ET.Element, names: tuple[str, ...]) -> str:
    for child in element:
        if _local(child.tag) in names and (child.text or "").strip():
            return (child.text or "").strip()
    return ""


def _item_link(element: ET.Element) -> str:
    fallback = ""
    for child in element:
        if _local(child.tag) != "link":
            continue
        href = (child.attrib.get("href") or "").strip()
        if href:
            rel = (child.attrib.get("rel") or "alternate").lower()
            if rel == "alternate":
                return href
            fallback = fallback or href
        text = (child.text or "").strip()
        if text:
            return text
    return fallback


def parse_feed(source: str, content: bytes) -> list[Item]:
    """پارس فید RSS 2.0 یا Atom؛ لیست آیتم‌ها (ممکن است خالی باشد)."""
    try:
        root = ET.fromstring(content)
    except ET.ParseError:
        return []

    items: list[Item] = []
    for element in root.iter():
        if _local(element.tag) not in {"item", "entry"}:
            continue
        title = _clean_text(_child_text(element, ("title",)), limit=220)
        link = _item_link(element) or _child_text(element, ("guid", "id"))
        if not title or not link.startswith(("http://", "https://")):
            continue
        summary = _clean_text(
            _child_text(element, ("description", "summary", "content", "encoded")),
            limit=450,
        )
        published = _parse_date(
            _child_text(element, ("pubdate", "published", "updated", "date"))
        )
        items.append(Item(title=title, link=link, source=source, summary=summary, published=published))
    return items


def fetch_feed(source: str, url: str, timeout: int = 20) -> list[Item]:
    response = requests.get(
        url,
        timeout=timeout,
        headers={"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*"},
    )
    response.raise_for_status()
    name = source or urlparse(url).netloc or url
    return parse_feed(name, response.content)


def collect(
    feeds: list[tuple[str, str]],
    *,
    limit: int = 8,
    per_feed: int = 3,
    hours: int = 48,
) -> tuple[list[Item], list[str]]:
    """آیتم‌های تازه را از فیدها جمع می‌کند؛ خروجی: (آیتم‌ها، خطاها)."""
    all_items: list[Item] = []
    errors: list[str] = []

    for source, url in feeds:
        try:
            fetched = fetch_feed(source, url)
        except Exception as exc:  # یک فید خراب نباید کل کار را متوقف کند
            errors.append(f"{source}: {type(exc).__name__} — {str(exc)[:120]}")
            continue
        if not fetched:
            errors.append(f"{source}: آیتم معتبری پیدا نشد")
            continue
        fetched.sort(key=lambda it: it.published or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
        all_items.extend(fetched[: max(per_feed * 2, per_feed)])

    # حذف تکراری‌ها بر اساس عنوان نرمال‌شده
    seen: set[str] = set()
    unique: list[Item] = []
    for item in all_items:
        key = SPACE_RE.sub(" ", item.title).strip().lower()
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)

    unique.sort(key=lambda it: it.published or datetime.min.replace(tzinfo=timezone.utc), reverse=True)

    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    fresh = [it for it in unique if it.published and it.published >= cutoff]
    older = [it for it in unique if not (it.published and it.published >= cutoff)]

    selected: list[Item] = []
    per_source_count: dict[str, int] = {}
    # اولویت به آیتم‌های تازه با سقف per_feed برای هر منبع (تنوع منابع)
    for item in fresh + older:
        if per_source_count.get(item.source, 0) >= per_feed and len(selected) < limit:
            continue
        selected.append(item)
        per_source_count[item.source] = per_source_count.get(item.source, 0) + 1
        if len(selected) >= limit:
            break

    # اگر با سقف per_feed به limit نرسیدیم، از باقی‌مانده پر کنیم
    if len(selected) < limit:
        chosen = {id(it) for it in selected}
        for item in fresh + older:
            if id(item) in chosen:
                continue
            selected.append(item)
            if len(selected) >= limit:
                break
    return selected, errors


def format_context(items: list[Item], collected_at: datetime | None = None) -> str:
    collected_at = collected_at or datetime.now(timezone.utc)
    lines = [
        "منابع خبری دریافتی از فیدهای RSS — فقط از همین آیتم‌ها استفاده کن و لینک هر خبر را عیناً از همین‌جا بردار.",
        f"زمان جمع‌آوری: {collected_at.strftime('%Y-%m-%d %H:%M UTC')}",
        "",
    ]
    for index, item in enumerate(items, start=1):
        lines.append(f"[{index}] {item.title}")
        lines.append(f"منبع: {item.source}")
        if item.published:
            lines.append(f"تاریخ انتشار: {item.published.strftime('%Y-%m-%d %H:%M UTC')}")
        lines.append(f"لینک: {item.link}")
        if item.summary:
            lines.append(f"خلاصه: {item.summary}")
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def load_feeds(raw: str | None = None) -> list[tuple[str, str]]:
    """فهرست فیدها؛ اگر خام داده شود (مثل «نام|آدرس,آدرس»)، همان استفاده می‌شود."""
    if not raw:
        return list(DEFAULT_FEEDS)
    feeds: list[tuple[str, str]] = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        if "|" in part:
            name, url = part.split("|", 1)
            feeds.append((name.strip() or url.strip(), url.strip()))
        else:
            feeds.append((urlparse(part).netloc or part, part))
    return feeds


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    parser = argparse.ArgumentParser(description="دریافت اخبار AI از فیدهای RSS")
    parser.add_argument("--out", default="news_context.txt", help="مسیر فایل خروجی متنی")
    parser.add_argument("--limit", type=int, default=8, help="حداکثر تعداد خبر در خروجی")
    parser.add_argument("--per-feed", type=int, default=3, help="حداکثر تعداد خبر از هر منبع")
    parser.add_argument("--hours", type=int, default=48, help="بازه تازگی خبر (ساعت)")
    parser.add_argument("--feeds", default="", help="فهرست فید دلخواه: «نام|آدرس,آدرس»")
    args = parser.parse_args()

    feeds = load_feeds(args.feeds)
    items, errors = collect(feeds, limit=args.limit, per_feed=args.per_feed, hours=args.hours)
    for err in errors:
        print(f"[هشدار] {err}", file=sys.stderr)
    if not items:
        print("هیچ خبری از فیدها دریافت نشد.", file=sys.stderr)
        return 1

    text = format_context(items)
    with open(args.out, "w", encoding="utf-8") as file_obj:
        file_obj.write(text)
    print(f"{len(items)} خبر در {args.out} ذخیره شد.")
    for index, item in enumerate(items, start=1):
        date = item.published.strftime("%Y-%m-%d %H:%M") if item.published else "بدون تاریخ"
        print(f"  [{index}] {item.source} | {date} | {item.title[:90]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

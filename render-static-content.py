#!/usr/bin/env python3
"""Render news and archive cards into HTML so crawlers see content without JavaScript."""
import html
import json
import re
from datetime import datetime
from pathlib import Path

SITE = "https://www.nwesmomroco.com"
DEFAULT_IMAGE = "/og-default.jpg"
LABELS = {
    "politics": "سياسة",
    "policy": "سياسة",
    "business": "اقتصاد",
    "technology": "تكنولوجيا",
    "sports": "رياضة",
    "general": "أخبار المغرب",
}


def read_json(path, default):
    file = Path(path)
    if not file.exists():
        return default
    try:
        return json.loads(file.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return default


def article_list(value):
    if isinstance(value, list):
        return value
    if isinstance(value, dict) and isinstance(value.get("articles"), list):
        return value["articles"]
    return []


def category(article):
    value = str(article.get("category") or "general").lower()
    return "politics" if value == "policy" else value


def article_url(article):
    local = str(article.get("local_url") or "").strip()
    source = str(article.get("url") or "").strip()

    # Do not send homepage/archive visitors or crawlers to thin noindex RSS pages.
    # Link those cards directly to the publisher's original article instead.
    if local and not local.startswith(("https://", "http://")):
        local_path = Path(local.lstrip("/"))
        if local_path.is_file():
            page = local_path.read_text(encoding="utf-8", errors="ignore")
            if re.search(
                r'<meta\\s+name=["\\']robots["\\']\\s+content=["\\'][^"\\']*noindex',
                page,
                re.I,
            ):
                return source if source.startswith(("https://", "http://")) else "#"
        return local if local.startswith("/") else "/" + local

    value = source or local or "#"
    if not value or value == "#":
        return "#"
    if value.startswith(("https://", "http://")):
        return value
    return value if value.startswith("/") else "/" + value


def format_date(value):
    if not value:
        return "التاريخ غير متوفر"
    raw = str(value).strip()
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        months = ["يناير", "فبراير", "مارس", "أبريل", "ماي", "يونيو",
                  "يوليوز", "غشت", "شتنبر", "أكتوبر", "نونبر", "دجنبر"]
        return f"{parsed.day} {months[parsed.month - 1]} {parsed.year}"
    except (ValueError, TypeError):
        return raw


def esc(value):
    return html.escape(str(value or ""), quote=True)


def home_card(article):
    title = esc(article.get("title"))
    url = esc(article_url(article))
    image = esc(article.get("image") or DEFAULT_IMAGE)
    desc = esc(article.get("description") or "")
    label = esc(LABELS.get(category(article), "أخبار المغرب"))
    date = esc(format_date(article.get("date") or article.get("datePublished")))
    domain = esc(article.get("domain") or "NewsMorocco")
    original = '<span class="original-badge">أصلي</span>' if article.get("content_type") == "original" else ""
    external = ' target="_blank" rel="noopener noreferrer"' if article_url(article).startswith(("http://", "https://")) else ""
    return (
        f'<article class="news-card"><a href="{url}"{external}>'
        f'<img src="{image}" alt="{title}" loading="lazy">'
        f'<div class="news-body">{original}'
        f'<div class="news-category">{label}</div>'
        f'<h2>{title}</h2><p>{desc}</p>'
        f'<div class="news-meta"><time>{date}</time> · {domain}</div>'
        '</div></a></article>'
    )

def archive_card(article):
    title = esc(article.get("title"))
    url = esc(article_url(article))
    raw_image = str(article.get("image") or DEFAULT_IMAGE)
    if not raw_image.startswith(("https://", "http://", "/")):
        raw_image = "/" + raw_image
    image = esc(raw_image)
    desc = esc(article.get("description") or "")
    label = esc(LABELS.get(category(article), "أخبار المغرب"))
    date = esc(article.get("date") or "")
    image_html = (
        '<img src="' + image + '" alt="' + title
        + '" loading="lazy" onerror="this.style.display=\'none\'">'
        if article.get("image") else ""
    )
    return (
        '<article class="card">' + image_html
        + '<div class="card-body"><span class="tag">' + label + '</span>'
        + '<h2>' + title + '</h2><p>' + desc + '</p>'
        + '<div class="date">' + date + '</div>'
        + '<a class="read" href="' + url + '">اقرأ المقال</a>'
        + '</div></article>'
    )


def replace_marker(raw, name, content):
    start = "<!-- " + name + "_START -->"
    end = "<!-- " + name + "_END -->"
    if raw.count(start) != 1 or raw.count(end) != 1:
        raise RuntimeError("Expected exactly one marker pair for " + name)
    pattern = re.compile(re.escape(start) + r".*?" + re.escape(end), re.S)
    return pattern.sub(start + "\n" + content + "\n" + end, raw, count=1)


def main():
    feed = article_list(read_json("news.json", {}))
    priority = article_list(read_json("priority-news.json", {}))
    manual = article_list(read_json("manual-news.json", {}))
    combined = []
    seen = set()
    for item in priority + feed + manual:
        if not isinstance(item, dict) or not item.get("title"):
            continue
        key = article_url(item)
        if key == "#" or key in seen:
            continue
        seen.add(key)
        combined.append(item)

    combined.sort(
        key=lambda item: (
            item.get("content_type") == "original",
            str(item.get("date") or item.get("datePublished") or ""),
        ),
        reverse=True,
    )

    home_path = Path("index.html")
    home = home_path.read_text(encoding="utf-8")
    home_sets = {
        "NEWS_GRID": combined[:12],
        "MOST_READ": priority[:6],
        "POLITICS": [a for a in combined if category(a) == "politics"][:3],
        "BUSINESS": [a for a in combined if category(a) == "business"][:3],
        "TECHNOLOGY": [a for a in combined if category(a) == "technology"][:3],
        "SPORTS": [a for a in combined if category(a) == "sports"][:3],
    }
    for marker, items in home_sets.items():
        cards = "\n".join(home_card(item) for item in items)
        if not cards:
            cards = '<p class="empty">لا توجد أخبار متاحة حالياً.</p>'
        home = replace_marker(home, marker, cards)
    home_path.write_text(home, encoding="utf-8")

    archive = article_list(read_json("articles-index.json", []))
    archive_html = "\n".join(archive_card(item) for item in archive)
    if not archive_html:
        archive_html = '<div class="status">لا توجد مقالات منشورة حالياً.</div>'
    archive_path = Path("articles/index.html")
    archive_page = archive_path.read_text(encoding="utf-8")
    archive_page = replace_marker(archive_page, "ARCHIVE_CARDS", archive_html)
    archive_path.write_text(archive_page, encoding="utf-8")

    if "NEWS_GRID_START -->" not in home or "ARCHIVE_CARDS_START -->" not in archive_page:
        raise RuntimeError("Static rendering markers were not preserved")
    print(
        "Static HTML rendered:",
        len(home_sets["NEWS_GRID"]), "homepage news cards;",
        len(archive), "archive cards;",
        "category highlights:", {key: len(value) for key, value in home_sets.items() if key != "NEWS_GRID"},
    )


if __name__ == "__main__":
    main()

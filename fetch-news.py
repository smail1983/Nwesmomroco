import html
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
import hashlib
import base64
import os

# NewsMorocco priorities: Moroccan breaking/politics first, Moroccan sports,
# technology/AI, then important international news.
FEEDS = {
    "policy": [
        "عاجل المغرب سياسة حكومة ملك", "أخبار المغرب اليوم سياسة", "البرلمان المغربي اليوم",
        "الحكومة المغربية اليوم", "Morocco politics breaking news", "Morocco government news"
    ],
    "sports": [
        "عاجل الرياضة المغرب", "المنتخب المغربي اليوم", "كرة القدم المغربية اليوم",
        "الرجاء الوداد الجيش الملكي المغرب", "Morocco football breaking", "Morocco sports today"
    ],
    "general": [
        "عاجل المغرب", "آخر أخبار المغرب اليوم", "أخبار المغرب اليوم عاجل",
        "Morocco breaking news today", "Morocco latest news"
    ],
    "technology": [
        "عاجل الذكاء الاصطناعي اليوم", "أخبار الذكاء الاصطناعي AI اليوم", "تكنولوجيا اليوم",
        "الذكاء الاصطناعي المغرب", "AI breaking news", "artificial intelligence latest news",
        "technology breaking news"
    ],
    "business": [
        "عاجل اقتصاد المغرب اليوم", "اقتصاد المغرب اليوم", "الأسواق المغرب اليوم",
        "Morocco economy breaking news", "Morocco business today"
    ],
    "international": [
        "عاجل العالم اليوم", "أهم الأخبار الدولية اليوم", "international breaking news today",
        "world breaking news today", "Reuters world breaking news"
    ]
}

SITE_URL = "https://www.nwesmomroco.com"
FALLBACK_IMAGE = "/og-default.jpg"
GEMINI_QUOTA_EXHAUSTED = False
RECENT_DAYS = 2

# Prefer established news agencies and reputable Moroccan/international outlets.
TRUSTED_SOURCES = {
    "reuters", "associated press", "ap", "afp", "bbc", "al jazeera", "france 24",
    "snrt", "map", "maghress", "hespress", "le360", "telquel", "medias24",
    "2m", "alyaoum24", "h24info", "le matin", "assabah", "l economiste",
    "morocco world news", "the guardian", "financial times", "bloomberg", "cnn",
    "dw", "euronews", "politico", "the associated press"
}

# Headlines containing these terms are treated cautiously and heavily penalized.
RUMOR_TERMS = re.compile(
    r"شائعة|إشاعة|غير مؤكد|لم يتأكد|قد يكون|يُعتقد|يعتقد|ربما|أنباء غير مؤكدة|مصدر مجهول|"
    r"rumou?r|unconfirmed|alleged|allegedly|speculation|possibly|may have",
    re.IGNORECASE
)

URGENT_TERMS = re.compile(r"عاجل|آخر الأخبار|breaking|urgent|latest|now|today", re.IGNORECASE)


def fetch_feed(query):
    query = f"{query} when:{RECENT_DAYS}d"
    params = urllib.parse.urlencode({"q": query, "hl": "ar", "gl": "MA", "ceid": "MA:ar"})
    url = "https://news.google.com/rss/search?" + params
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 NewsMorocco/5.0"})
    with urllib.request.urlopen(req, timeout=25) as response:
        return response.read()


def text_of(parent, tag):
    node = parent.find(tag)
    return (node.text or "").strip() if node is not None else ""


def clean_text(value):
    value = html.unescape(value or "")
    value = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def clean_title(title, source):
    title = clean_text(title)
    source = clean_text(source)
    if source:
        title = re.sub(rf"\s*[|–—-]\s*{re.escape(source)}\s*$", "", title, flags=re.IGNORECASE).strip()
    title = re.sub(r"\s*\|\s*Page\s*\d+(?:\s*\|\s*MAP)?\s*$", "", title, flags=re.IGNORECASE)
    title = re.sub(r"\s*[|–—-]\s*(?:Page\s*\d+|MAP)\s*$", "", title, flags=re.IGNORECASE)
    return re.sub(r"\s{2,}", " ", title).strip(" |–—-")


def source_is_trusted(source):
    normalized = clean_text(source).lower()
    return any(name in normalized for name in TRUSTED_SOURCES)


def item_image(item):
    for child in list(item):
        tag = child.tag.split("}")[-1].lower()
        if tag in {"content", "thumbnail", "enclosure"}:
            url = child.attrib.get("url") or child.attrib.get("href") or ""
            media_type = child.attrib.get("type", "")
            if url and ("image" in media_type or tag in {"content", "thumbnail"}):
                return url
    description = text_of(item, "description")
    match = re.search(r'<img[^>]+(?:src|url)=["\']([^"\']+)', description, flags=re.I)
    return match.group(1) if match else ""


def generate_news_image(article):
    """Generate one editorial image for a new article that has no source image."""
    global GEMINI_QUOTA_EXHAUSTED
    if GEMINI_QUOTA_EXHAUSTED:
        return ""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return ""

    title = clean_text(article.get("title", ""))
    description = clean_text(article.get("description", ""))
    category = clean_text(article.get("category", "أخبار"))
    prompt = (
        "Create a realistic, professional editorial news photograph for a Moroccan "
        "digital newspaper. Wide landscape 16:9 composition, no text, no letters, "
        "no logos, no watermark, visually accurate and respectful. Do not depict "
        "unverified people or claim a real identifiable person is shown. "
        f"News category: {category}. Headline: {title}. Context: {description}. "
        "Create an illustrative editorial scene that communicates the topic without "
        "inventing specific factual details."
    )
    request_body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseModalities": ["TEXT", "IMAGE"],
            "imageConfig": {"aspectRatio": "16:9"}
        }
    }
    request = urllib.request.Request(
        "https://generativelanguage.googleapis.com/v1beta/models/"
        "gemini-3.1-flash-lite-image:generateContent",
        data=json.dumps(request_body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
            "User-Agent": "NewsMorocco/1.0"
        },
        method="POST"
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            payload = json.loads(response.read().decode("utf-8"))
        candidates = payload.get("candidates") or []
        for candidate in candidates:
            parts = (candidate.get("content") or {}).get("parts") or []
            for part in parts:
                inline = part.get("inlineData") or part.get("inline_data") or {}
                encoded = inline.get("data")
                mime = (inline.get("mimeType") or inline.get("mime_type") or "").lower()
                if not encoded or not mime.startswith("image/"):
                    continue
                image_bytes = base64.b64decode(encoded, validate=True)
                if not image_bytes:
                    continue
                extension = "jpg" if mime in {"image/jpeg", "image/jpg"} else "png"
                digest = hashlib.sha1(
                    (article.get("url") or title).encode("utf-8")
                ).hexdigest()[:12]
                image_dir = Path("images")
                image_dir.mkdir(parents=True, exist_ok=True)
                image_path = image_dir / f"gemini-{digest}.{extension}"
                image_path.write_bytes(image_bytes)
                return f"{SITE_URL}/{image_path.as_posix()}"
        print("Gemini image generation returned no image for:", title[:100])
    except Exception as exc:
        # A 429 means the free quota is exhausted; stop further image calls this run.
        if getattr(exc, "code", None) == 429:
            GEMINI_QUOTA_EXHAUSTED = True
            print("Gemini image quota reached (HTTP 429); using the site fallback image for remaining articles.")
        else:
            print("Gemini image generation skipped:", type(exc).__name__, str(exc)[:240])
    return ""


def item_description(item, title, source):
    raw = clean_text(text_of(item, "description"))
    raw = raw.replace("Google News", "").strip(" -|–—")
    if not raw or raw.lower() == clean_text(source).lower():
        return f"آخر المستجدات حول: {title}."
    return raw[:360].rstrip() + ("…" if len(raw) > 360 else "")


def date_value(value):
    """Return a sortable UTC timestamp for ISO-8601 or RSS date strings."""
    if not value:
        return 0
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.timestamp()
    except (TypeError, ValueError):
        try:
            parsed = parsedate_to_datetime(str(value))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed.timestamp()
        except (TypeError, ValueError, OverflowError):
            return 0


def is_recent(pub_date):
    try:
        dt = parsedate_to_datetime(pub_date)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt >= datetime.now(timezone.utc) - timedelta(days=RECENT_DAYS)
    except Exception:
        return False


def article_score(article):
    title = article.get("title", "")
    source = article.get("domain", "")
    score = 0
    if source_is_trusted(source):
        score += 12
    else:
        score -= 6
    if URGENT_TERMS.search(title):
        score += 5
    if RUMOR_TERMS.search(title):
        score -= 30
    category = article.get("category")
    # Keep the site's main editorial priorities visible in the feed.
    score += {"policy": 10, "sports": 9, "technology": 8, "general": 7, "business": 5, "international": 5}.get(category, 0)
    return score


def local_article_name(title):
    digest = hashlib.sha1(title.encode("utf-8")).hexdigest()[:12]
    return f"article-{digest}.html"


def esc(value):
    return html.escape(str(value or ""), quote=True)


def write_article_page(article):
    path = Path(article["local_url"].lstrip("/"))
    title = clean_text(article.get("title", ""))
    description = clean_text(article.get("description") or "")
    source = clean_text(article.get("domain") or "المصدر الأصلي")
    source_link = article.get("url") or "#"
    image = article.get("image") or ""

    # Remove a duplicated headline from RSS snippets before evaluating article quality.
    if description.lower().startswith(title.lower()):
        description = description[len(title):].strip(" .:-–—|")
    if not description:
        description = f"لا تتوفر في المقتطفات الحالية تفاصيل كافية حول: {title}."

    raw_date = article.get("date", "")
    try:
        parsed = parsedate_to_datetime(raw_date)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        published = parsed.astimezone(timezone.utc).isoformat()
    except Exception:
        # Never invent a publication date when the source feed date is invalid.
        published = ""

    # Short RSS-only pages should remain discoverable through links, but not enter
    # Google's index until an editor adds meaningful original reporting.
    indexable = len(description) >= 180
    robots = "index, follow, max-image-preview:large" if indexable else "noindex, follow"
    modified = datetime.now(timezone.utc).isoformat()
    page_url = f"{SITE_URL}/{path.name}"
    schema = {
        "@context": "https://schema.org",
        "@type": "NewsArticle",
        "headline": title,
        "description": description[:300],
        **({"image": [image]} if image else {}),
        **({"datePublished": published} if published else {}),
        "dateModified": modified,
        "inLanguage": "ar",
        "articleSection": article.get("category", "أخبار"),
        "author": {"@type": "Organization", "name": "NewsMorocco", "url": SITE_URL},
        "publisher": {"@type": "Organization", "name": "NewsMorocco", "url": SITE_URL},
        "mainEntityOfPage": {"@type": "WebPage", "@id": page_url}
    }
    content = f'''<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{esc(title)} | NewsMorocco</title>
<meta name="description" content="{esc(description[:155] or title)}">
<meta name="robots" content="{robots}">
<meta name="author" content="NewsMorocco">
<link rel="canonical" href="{esc(page_url)}">
<meta property="og:type" content="article">
<meta property="og:site_name" content="NewsMorocco">
<meta property="og:url" content="{esc(page_url)}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description[:200] or title)}">
{f'<meta property="og:image" content="{esc(image)}">' if image else ''}
{f'<meta property="article:published_time" content="{esc(published)}">' if published else ''}
<meta property="article:modified_time" content="{esc(modified)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(description[:200] or title)}">
{f'<meta name="twitter:image" content="{esc(image)}">' if image else ''}
<script type="application/ld+json">{json.dumps(schema, ensure_ascii=False)}</script>
<style>
*{{box-sizing:border-box}}
body{{margin:0;background:#f5f7f9;color:#17212b;font-family:Arial,sans-serif;line-height:1.9}}
header{{background:#17212b;padding:16px;text-align:center}}
header a{{color:#fff;text-decoration:none;font-weight:700;font-size:22px}}
main{{max-width:820px;margin:25px auto;padding:0 16px}}
article{{background:#fff;border-radius:16px;padding:22px;box-shadow:0 3px 15px rgba(0,0,0,.07)}}
h1{{font-size:30px;line-height:1.5;margin-top:0}}
.meta{{color:#777;font-size:14px;margin-bottom:18px}}
.hero{{display:block;width:100%;height:auto;max-height:480px;min-height:180px;object-fit:cover;border-radius:12px;margin:0 0 22px;background:#eef1f4}}
.summary{{font-size:19px;margin:22px 0;white-space:pre-line}}
.source{{display:inline-block;background:#17212b;color:#fff;padding:10px 16px;border-radius:8px;text-decoration:none}}
.notice{{background:#f4f6f8;border-right:4px solid #087f5b;padding:12px 15px;border-radius:8px;color:#475467}}
.back{{display:inline-block;margin-top:18px;color:#1769aa;text-decoration:none}}
@media(max-width:600px){{h1{{font-size:23px}}.summary{{font-size:17px}}}}
</style>
</head>
<body>
<header><a href="/">NewsMorocco</a></header>
<main><article>
<h1>{esc(title)}</h1>
<div class="meta">{esc(source)}{(" • " + esc(raw_date)) if raw_date else ""}</div>
{f'<img class="hero" src="{esc(image)}" alt="{esc(title)}" loading="eager">' if image else ''}
<h2>ملخص الخبر</h2>
<p class="summary">{esc(description)}</p>
<p class="notice">للاطلاع على التفاصيل الكاملة والتصريحات الأصلية، يرجى الرجوع إلى المصدر المذكور أدناه. يعمل فريق NewsMorocco على إضافة التغطية والتحقق التحريري قبل اعتماد الأخبار الموسعة.</p>
<a class="source" href="{esc(source_link)}" target="_blank" rel="noopener noreferrer nofollow">قراءة المصدر الأصلي: {esc(source)}</a>
<br><a class="back" href="/">← العودة إلى آخر الأخبار</a>
</article></main>
</body>
</html>'''
    path.write_text(content, encoding="utf-8")

articles_by_category = {category: [] for category in FEEDS}
seen = set()

for category, queries in FEEDS.items():
    category_seen = set()
    for query in queries:
        try:
            root = ET.fromstring(fetch_feed(query))
            for item in root.findall("./channel/item"):
                raw_title = text_of(item, "title")
                url = text_of(item, "link")
                pub_date = text_of(item, "pubDate")
                source_node = item.find("source")
                source = (source_node.text or "").strip() if source_node is not None and source_node.text else ""
                source_url = source_node.attrib.get("url", "") if source_node is not None else ""
                title = clean_title(raw_title, source)
                if not title or not url or not pub_date or len(title.strip()) < 25 or title.strip() == clean_text(source).strip():
                    continue
                if RUMOR_TERMS.search(title):
                    continue
                if not is_recent(pub_date) or url in seen or url in category_seen:
                    continue
                # Permanently exclude sources explicitly blocked by editorial policy.
                if "broadwayworld" in source.lower() or "broadwayworld.com" in url.lower():
                    continue
                # Skip low-confidence sources for the automatic feed.
                if not source_is_trusted(source):
                    continue
                category_seen.add(url)
                seen.add(url)
                articles_by_category[category].append({
                    "category": category, "title": title,
                    "description": item_description(item, title, source),
                    "image": item_image(item), "url": url, "domain": source,
                    "source_url": source_url, "date": pub_date, "content_type": "aggregated"
                })
        except Exception as exc:
            print("Warning:", category, query, exc)

manual_articles = []
try:
    with open("manual-news.json", "r", encoding="utf-8") as f:
        loaded_manual = json.load(f)
        if isinstance(loaded_manual, list):
            manual_articles = [item for item in loaded_manual if isinstance(item, dict) and item.get("title") and item.get("url")]
except FileNotFoundError:
    pass

manual_urls = {item.get("url") for item in manual_articles}
# Build a concise current-news feed from manual and automatically fetched stories.
# Sort by publication time first so older manual stories cannot bury fresh news.
generated_articles = [
    item
    for category_items in articles_by_category.values()
    for item in category_items
    if item.get("url") not in manual_urls
]
candidates = manual_articles + generated_articles
deduplicated = []
seen_urls = set()
for item in candidates:
    url = item.get("url") or item.get("local_url") or item.get("title")
    if not url or url in seen_urls:
        continue
    seen_urls.add(url)
    deduplicated.append(item)
deduplicated.sort(
    key=lambda item: (date_value(item.get("date") or item.get("datePublished") or ""), article_score(item)),
    reverse=True
)
articles = deduplicated[:5]

if not articles:
    raise SystemExit("No trusted news was fetched; deployment stopped to avoid an empty feed.")

generated_image_count = 0
MAX_GENERATED_IMAGES_PER_RUN = 5

for article in articles:
    if article.get("url") not in manual_urls:
        article["local_url"] = "/" + local_article_name(article["title"])
        if not article.get("image"):
            digest = hashlib.sha1(
                (article.get("url") or article.get("title", "")).encode("utf-8")
            ).hexdigest()[:12]
            existing_images = [
                Path("images") / f"gemini-{digest}.png",
                Path("images") / f"gemini-{digest}.jpg"
            ]
            existing = next((path for path in existing_images if path.is_file()), None)
            if existing:
                article["image"] = f"{SITE_URL}/{existing.as_posix()}"
            elif generated_image_count < MAX_GENERATED_IMAGES_PER_RUN:
                generated = generate_news_image(article)
                if generated:
                    article["image"] = generated
                    generated_image_count += 1
            if not article.get("image"):
                article["image"] = f"{SITE_URL}{FALLBACK_IMAGE}"
        write_article_page(article)

print(f"Gemini generated {generated_image_count} new article images this run.")

feed_updated_at = datetime.now(timezone.utc).isoformat()
with open("news.json", "w", encoding="utf-8") as f:
    json.dump({"updated_at": feed_updated_at, "articles": articles}, f, ensure_ascii=False, indent=2)

# Keep the homepage priority panel synchronized with the newest published stories.
with open("priority-news.json", "w", encoding="utf-8") as f:
    json.dump({"updated_at": feed_updated_at, "articles": articles[:6]}, f, ensure_ascii=False, indent=2)


def build_sitemap():
    today = datetime.now(timezone.utc).date().isoformat()
    # Keep utility/legal pages out of the editorial sitemap.
    urls = [("/", today), ("/articles/", today), ("/business/", today), ("/technology/", today), ("/sports/", today), ("/politics/", today), ("/about.html", today), ("/contact.html", today), ("/editorial-policy.html", today)]
    for path in sorted(Path(".").glob("article-*.html")):
        page = path.read_text(encoding="utf-8", errors="ignore")
        if re.search(r"<meta\s+name=.robots.\s+content=.[^>]*noindex", page, re.IGNORECASE):
            continue
        urls.append((f"/{path.name}", today))
    rows = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for path, lastmod in urls:
        rows.append(f"  <url><loc>{SITE_URL}{path}</loc><lastmod>{lastmod}</lastmod></url>")
    rows.append("</urlset>")
    Path("sitemap.xml").write_text("\n".join(rows) + "\n", encoding="utf-8")

    # Google News sitemap: only recent, indexable first-party article pages.
    sitemap_ns = "http://www.sitemaps.org/schemas/sitemap/0.9"
    news_ns = "http://www.google.com/schemas/sitemap-news/0.9"
    ET.register_namespace("", sitemap_ns)
    ET.register_namespace("news", news_ns)
    root = ET.Element(f"{{{sitemap_ns}}}urlset")
    cutoff = datetime.now(timezone.utc) - timedelta(days=2)
    included = 0
    for article in articles:
        local_url = article.get("local_url") or article.get("url") or ""
        if not local_url.startswith("/") or local_url.startswith("//"):
            continue
        article_path = Path(local_url.lstrip("/"))
        if not article_path.is_file():
            continue
        page = article_path.read_text(encoding="utf-8", errors="ignore")
        if re.search(r'<meta\s+name=["\']robots["\']\s+content=["\'][^"\']*noindex', page, re.IGNORECASE):
            continue
        published_value = article.get("date", "")
        published_timestamp = date_value(published_value)
        if not published_timestamp:
            continue
        published = datetime.fromtimestamp(published_timestamp, timezone.utc)
        if published < cutoff or published > datetime.now(timezone.utc) + timedelta(minutes=5):
            continue
        title = clean_text(article.get("title", ""))
        if not title:
            continue
        url_node = ET.SubElement(root, f"{{{sitemap_ns}}}url")
        ET.SubElement(url_node, f"{{{sitemap_ns}}}loc").text = f"{SITE_URL}/{article_path.as_posix()}"
        news_node = ET.SubElement(url_node, f"{{{news_ns}}}news")
        publication = ET.SubElement(news_node, f"{{{news_ns}}}publication")
        ET.SubElement(publication, f"{{{news_ns}}}name").text = "NewsMorocco"
        ET.SubElement(publication, f"{{{news_ns}}}language").text = "ar"
        ET.SubElement(news_node, f"{{{news_ns}}}publication_date").text = published.isoformat().replace("+00:00", "Z")
        ET.SubElement(news_node, f"{{{news_ns}}}title").text = title
        included += 1
        if included >= 1000:
            break
    news_sitemap_path = Path("sitemap-news.xml")
    robots_path = Path("robots.txt")
    robots_text = robots_path.read_text(encoding="utf-8") if robots_path.exists() else ""

    if included:
        ET.ElementTree(root).write(news_sitemap_path, encoding="utf-8", xml_declaration=True)
        news_sitemap_line = f"Sitemap: {SITE_URL}/sitemap-news.xml"
        if news_sitemap_line not in robots_text:
            robots_text = robots_text.rstrip() + "\n" + news_sitemap_line + "\n"
    else:
        # An empty Google News sitemap is invalid in Search Console. Do not publish
        # one when there are no eligible articles from the last 48 hours.
        if news_sitemap_path.exists():
            news_sitemap_path.unlink()
        robots_text = "\n".join(
            line for line in robots_text.splitlines()
            if "/sitemap-news.xml" not in line.lower()
        ).rstrip() + "\n"

    robots_path.write_text(robots_text, encoding="utf-8")
    print(f"Google News sitemap refreshed: {included} recent indexable articles.")


build_sitemap()
print("Fetched", len(articles), "trusted articles and generated first-party pages.")
print("By category:", {k: len(v) for k, v in articles_by_category.items()})
print("Sitemap refreshed.")

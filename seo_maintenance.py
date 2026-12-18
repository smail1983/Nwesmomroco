import html, json, re, xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlparse

SITE_URL = "https://www.nwesmomroco.com"
MONTHS = {"يناير":1,"فبراير":2,"مارس":3,"أبريل":4,"ابريل":4,"مايو":5,"يونيو":6,"يوليو":7,
          "أغسطس":8,"اغسطس":8,"سبتمبر":9,"أكتوبر":10,"اكتوبر":10,"نونبر":11,"نوفمبر":11,"ديسمبر":12}
EN_MONTHS = {"january":1,"february":2,"march":3,"april":4,"may":5,"june":6,"july":7,
             "august":8,"september":9,"october":10,"november":11,"december":12}

def clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()

def parse_date(raw):
    if not raw:
        return None
    raw = html.unescape(str(raw)).strip()
    m = re.search(r"\d{4}-\d{2}-\d{2}(?:[T ][0-9:.+\-Z]+)?", raw)
    if m:
        try:
            d = datetime.fromisoformat(m.group().replace("Z", "+00:00"))
            return d.replace(tzinfo=d.tzinfo or timezone.utc).astimezone(timezone.utc)
        except ValueError:
            pass
    try:
        d = parsedate_to_datetime(raw)
        return d.replace(tzinfo=d.tzinfo or timezone.utc).astimezone(timezone.utc)
    except (TypeError, ValueError, OverflowError):
        pass
    m = re.search(r"(\d{1,2})\s+([ء-ي]+)\s+(\d{4})", raw)
    if m and m.group(2) in MONTHS:
        try:
            return datetime(int(m.group(3)), MONTHS[m.group(2)], int(m.group(1)), tzinfo=timezone.utc)
        except ValueError:
            pass
    m = re.search(r"-(january|february|march|april|may|june|july|august|september|october|november|december)-(\d{1,2})-(\d{4})\.html$", raw, re.I)
    if m:
        try:
            return datetime(int(m.group(3)), EN_MONTHS[m.group(1).lower()], int(m.group(2)), tzinfo=timezone.utc)
        except ValueError:
            pass
    return None

def meta(raw, attr, key):
    m = re.search(r'<meta\b(?=[^>]*\b' + attr + r'=["\']' + re.escape(key) +
                  r'["\'])(?=[^>]*\bcontent=["\']([^"\']*)["\'])[^>]*>', raw, re.I | re.S)
    return html.unescape(m.group(1)) if m else ""

def insert_if_missing(raw, pattern, tag):
    if re.search(pattern, raw, re.I):
        return raw
    return re.sub(r"</head\s*>", tag + "\n</head>", raw, count=1, flags=re.I)

def article_image(raw):
    """Return the page's own hero image, resolved to an absolute URL."""
    match = re.search(r'<img\\b[^>]*class=["\\'][^"\\']*hero[^"\\']*["\\'][^>]*src=["\\']([^"\\']+)', raw, re.I | re.S)
    if not match:
        match = re.search(r'<img\\b[^>]*src=["\\']([^"\\']+)["\\']', raw, re.I | re.S)
    if not match:
        return ""
    value = html.unescape(match.group(1)).strip()
    if value.startswith("//"):
        return "https:" + value
    if value.startswith("/"):
        return SITE_URL + value
    if value.startswith(("https://", "http://")):
        return value
    return SITE_URL + "/" + value.lstrip("./")

def main():
    stats = {"canonical_added":0, "schema_added":0, "og_url_aligned":0,
             "twitter_tags_added":0, "sitemap_urls":0, "noindex_excluded":0}
    rows = ['<?xml version="1.0" encoding="UTF-8"?>',
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for url, filename in [("/", "index.html"), ("/articles/", "articles/index.html"),
                          ("/about.html", "about.html"), ("/contact.html", "contact.html"),
                          ("/editorial-policy.html", "editorial-policy.html")]:
        if Path(filename).exists():
            rows.append(f"  <url><loc>{SITE_URL}{url}</loc></url>")
    seen = set()
    for p in sorted(Path(".").glob("article-*.html")):
        raw = p.read_text(encoding="utf-8", errors="ignore")
        file_url = f"{SITE_URL}/{p.name}"
        canonical_match = re.search(r'<link\b(?=[^>]*\brel=["\']canonical["\'])(?=[^>]*\bhref=["\']([^"\']+)["\'])[^>]*>', raw, re.I | re.S)
        canonical = html.unescape(canonical_match.group(1)) if canonical_match else file_url
        # A sitemap must not advertise off-site canonical destinations or malformed URLs.
        parsed_canonical = urlparse(canonical)
        if parsed_canonical.scheme != "https" or parsed_canonical.netloc.lower() not in {"www.nwesmomroco.com", "nwesmomroco.com"}:
            canonical = file_url
        elif parsed_canonical.netloc.lower() == "nwesmomroco.com":
            canonical = "https://www.nwesmomroco.com" + (parsed_canonical.path or "/")
            if parsed_canonical.query or parsed_canonical.fragment:
                canonical = file_url
        if not canonical_match:
            raw = insert_if_missing(raw, r'<link\b(?=[^>]*\brel=["\']canonical["\'])',
                                     f'<link rel="canonical" href="{file_url}">')
            stats["canonical_added"] += 1
        # Keep Open Graph URL consistent with the canonical destination.
        og_pattern = r'<meta\b(?=[^>]*\bproperty=["\']og:url["\'])[^>]*>'
        if re.search(og_pattern, raw, re.I):
            updated = re.sub(r'(<meta\b(?=[^>]*\bproperty=["\']og:url["\'])[^>]*\bcontent=["\'])[^"\']*(["\'][^>]*>)',
                             lambda m: m.group(1) + html.escape(canonical, quote=True) + m.group(2),
                             raw, count=1, flags=re.I | re.S)
            if updated != raw:
                stats["og_url_aligned"] += 1
                raw = updated
        else:
            raw = insert_if_missing(raw, og_pattern, f'<meta property="og:url" content="{canonical}">')
            stats["og_url_aligned"] += 1
        title_match = re.search(r"<h1\b[^>]*>(.*?)</h1>", raw, re.I | re.S) or re.search(r"<title\b[^>]*>(.*?)</title>", raw, re.I | re.S)
        title = clean(title_match.group(1)) if title_match else p.stem
        description = meta(raw, "name", "description") or meta(raw, "property", "og:description") or title
        image = meta(raw, "property", "og:image")
        hero_image = article_image(raw)
        if hero_image and (not image or image.endswith("og-default.jpg")):
            image = hero_image
            raw = re.sub(r'(<meta\\b(?=[^>]*\\bproperty=["\\']og:image["\\'])[^>]*\\bcontent=["\\'])[^"\\']*(["\\'][^>]*>)',
                         lambda m: m.group(1) + html.escape(image, quote=True) + m.group(2),
                         raw, count=1, flags=re.I | re.S)
        for key, value in [("twitter:card","summary_large_image"), ("twitter:title",meta(raw,"property","og:title") or title),
                           ("twitter:description",meta(raw,"property","og:description") or description),
                           ("twitter:image",image)]:
            if value and not meta(raw, "name", key):
                raw = insert_if_missing(raw, r'<meta\b(?=[^>]*\bname=["\']' + re.escape(key) + r'["\'])',
                                        f'<meta name="{key}" content="{html.escape(value, quote=True)}">')
                stats["twitter_tags_added"] += 1
        noindex = bool(re.search(r'<meta\s+name=["\']robots["\']\s+content=["\'][^"\']*noindex', raw, re.I))
        if noindex:
            stats["noindex_excluded"] += 1
        if not noindex:
            blocks = re.findall(r'<script\s+type=["\']application/ld\+json["\']\s*>(.*?)</script>', raw, re.I | re.S)
            has_news_schema = False
            for block in blocks:
                try:
                    data = json.loads(block)
                    if isinstance(data, dict) and data.get("@type") == "NewsArticle":
                        has_news_schema = True
                        main = data.get("mainEntityOfPage")
                        if isinstance(main, dict):
                            main["@id"] = canonical
                        schema_images = data.get("image")
                        generic_image = (isinstance(schema_images, str) and schema_images.endswith("og-default.jpg")) or (isinstance(schema_images, list) and any(str(v).endswith("og-default.jpg") for v in schema_images))
                        if hero_image and (not schema_images or generic_image):
                            data["image"] = [hero_image]
                except (ValueError, TypeError):
                    continue
            if not has_news_schema:
                published = parse_date(meta(raw, "property", "article:published_time")) or parse_date(p.name)
                if published and image and title:
                    schema = {"@context":"https://schema.org","@type":"NewsArticle","headline":title,
                              "description":description[:300],"image":[image],
                              "datePublished":published.date().isoformat(),
                              "dateModified":published.date().isoformat(),"inLanguage":"ar",
                              "author":{"@type":"Organization","name":"NewsMorocco"},
                              "publisher":{"@type":"Organization","name":"NewsMorocco","url":SITE_URL},
                              "mainEntityOfPage":{"@type":"WebPage","@id":canonical}}
                    raw = re.sub(r"</head\s*>", '<script type="application/ld+json">' +
                                 json.dumps(schema, ensure_ascii=False) + '</script>\n</head>',
                                 raw, count=1, flags=re.I)
                    stats["schema_added"] += 1
        # Persist any corrected NewsArticle JSON-LD blocks (not just the canonical URL).
        if not noindex:
            def update_schema(match):
                try:
                    data = json.loads(match.group(1))
                except (ValueError, TypeError):
                    return match.group(0)
                if isinstance(data, dict) and data.get("@type") == "NewsArticle":
                    main = data.get("mainEntityOfPage")
                    if isinstance(main, dict):
                        main["@id"] = canonical
                    schema_images = data.get("image")
                    generic_image = (isinstance(schema_images, str) and schema_images.endswith("og-default.jpg")) or (isinstance(schema_images, list) and any(str(v).endswith("og-default.jpg") for v in schema_images))
                    if hero_image and (not schema_images or generic_image):
                        data["image"] = [hero_image]
                    return '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False) + '</script>'
                return match.group(0)
            raw = re.sub(r'<script\\s+type=["\\']application/ld\\+json["\\']\\s*>(.*?)</script>', update_schema, raw, flags=re.I | re.S)
        p.write_text(raw, encoding="utf-8")
        if noindex:
            continue
        lastmod = ""
        for block in re.findall(r'<script\s+type=["\']application/ld\+json["\']\s*>(.*?)</script>', raw, re.I | re.S):
            try:
                data = json.loads(block)
                if isinstance(data, dict) and data.get("@type") == "NewsArticle":
                    d = parse_date(data.get("dateModified") or data.get("datePublished"))
                    if d:
                        lastmod = f"<lastmod>{d.date().isoformat()}</lastmod>"
                    break
            except (ValueError, TypeError):
                continue
        if canonical not in seen:
            rows.append(f"  <url><loc>{html.escape(canonical)}</loc>{lastmod}</url>")
            seen.add(canonical)
            stats["sitemap_urls"] += 1
    rows.append("</urlset>")
    Path("sitemap.xml").write_text("\n".join(rows) + "\n", encoding="utf-8")
    ET.parse("sitemap.xml")
    print("SEO maintenance:", json.dumps(stats, ensure_ascii=False))

if __name__ == "__main__":
    main()

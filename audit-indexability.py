#!/usr/bin/env python3
"""Audit article indexability, canonical/schema health, and sitemap consistency."""
import html
import json
import re
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

SITE = "https://www.nwesmomroco.com"
ARTICLE_GLOB = "article-*.html"


def clean(value):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", value or ""))).strip()


def meta(raw, key, attr="name"):
    pattern = (
        r"<meta\b(?=[^>]*\b" + re.escape(attr) + r"=[\"']" + re.escape(key)
        + r"[\"'])(?=[^>]*\bcontent=[\"']([^\"']*)[\"'])[^>]*>"
    )
    match = re.search(pattern, raw, re.I | re.S)
    return html.unescape(match.group(1)) if match else ""


def article_schema(raw):
    for match in re.finditer(
        r'<script\b[^>]*type=[\"\']application/ld\+json[\"\'][^>]*>(.*?)</script>',
        raw, re.I | re.S
    ):
        try:
            data = json.loads(match.group(1))
        except (ValueError, TypeError):
            continue
        candidates = data if isinstance(data, list) else [data]
        for item in candidates:
            if isinstance(item, dict) and item.get("@type") == "NewsArticle":
                return item
            if isinstance(item, dict) and isinstance(item.get("@graph"), list):
                for node in item["@graph"]:
                    if isinstance(node, dict) and node.get("@type") == "NewsArticle":
                        return node
    return {}


def main():
    pages = sorted(Path(".").glob(ARTICLE_GLOB))
    sitemap_urls = set()
    problems = []
    sitemap_path = Path("sitemap.xml")
    if sitemap_path.exists():
        root = ET.parse(sitemap_path).getroot()
        sitemap_entries = [
            (node.text or "").strip()
            for node in root.iter()
            if node.tag.endswith("loc")
        ]
        sitemap_urls = set(sitemap_entries)
        if len(sitemap_entries) != len(sitemap_urls):
            problems.append("sitemap.xml: duplicate URL entries")
        for sitemap_url in sitemap_entries:
            if not sitemap_url.startswith(SITE + "/") and sitemap_url != SITE + "/":
                problems.append(f"sitemap.xml: non-canonical host or URL: {sitemap_url}")
            else:
                path_part = sitemap_url[len(SITE):].split("?", 1)[0].split("#", 1)[0].lstrip("/")
                target = Path(path_part) if path_part else Path("index.html")
                if target.is_dir():
                    target = target / "index.html"
                if target.exists() and target.suffix.lower() in (".html", ""):
                    target_html = target.read_text(encoding="utf-8", errors="ignore")
                    target_robots = meta(target_html, "robots").lower()
                    if "noindex" in target_robots:
                        problems.append(f"sitemap.xml: noindex page listed: {sitemap_url}")

    stats = Counter()
    duplicate_titles = Counter()
    for path in pages:
        raw = path.read_text(encoding="utf-8", errors="ignore")
        title_match = re.search(r"<h1\b[^>]*>(.*?)</h1>", raw, re.I | re.S)
        title = clean(title_match.group(1)) if title_match else path.stem
        duplicate_titles[re.sub(r"[^\w\u0600-\u06ff]+", " ", title.casefold()).strip()] += 1

        robots = meta(raw, "robots").lower()
        noindex = "noindex" in robots
        description = meta(raw, "description")
        canonical_match = re.search(
            r'<link\b(?=[^>]*rel=[\"\']canonical[\"\'])(?=[^>]*href=[\"\']([^\"\']+)[\"\'])[^>]*>',
            raw, re.I | re.S
        )
        canonical = html.unescape(canonical_match.group(1)) if canonical_match else ""
        schema = article_schema(raw)
        summary_match = re.search(r'<p\b[^>]*class=[\"\'][^\"\']*summary[^\"\']*[\"\'][^>]*>(.*?)</p>', raw, re.I | re.S)
        summary = clean(summary_match.group(1)) if summary_match else ""
        content_type = str(schema.get("contentType", "")).lower()
        is_original = content_type == "original" or "newsmorocco" in clean(
            re.search(r'<div\b[^>]*class=[\"\'][^\"\']*meta[^\"\']*[\"\'][^>]*>(.*?)</div>', raw, re.I | re.S).group(1)
            if re.search(r'<div\b[^>]*class=[\"\'][^\"\']*meta[^\"\']*[\"\'][^>]*>(.*?)</div>', raw, re.I | re.S)
            else ""
        ).lower()
        in_sitemap = bool(canonical and canonical in sitemap_urls) or (SITE + "/" + path.name) in sitemap_urls

        stats["articles_total"] += 1
        stats["noindex" if noindex else "indexable"] += 1
        stats["original" if is_original else "aggregated_or_unclassified"] += 1
        stats["in_sitemap"] += int(in_sitemap)
        stats["missing_description"] += int(not description.strip())
        stats["short_description_under_120"] += int(bool(description.strip()) and len(description.strip()) < 120)
        stats["short_summary_under_180"] += int(bool(summary) and len(summary) < 180)
        stats["missing_canonical"] += int(not canonical)
        stats["missing_newsarticle_schema"] += int(not schema)

        if noindex and in_sitemap:
            problems.append(f"{path}: noindex page is listed in sitemap")
        if is_original and noindex:
            problems.append(f"{path}: original page is noindex")
        if is_original and not in_sitemap:
            problems.append(f"{path}: original page is missing from sitemap")
        if not noindex and not is_original and content_type:
            problems.append(f"{path}: aggregated page is indexable")

    duplicates = sum(1 for key, count in duplicate_titles.items() if key and count > 1)
    stats["duplicate_title_groups"] = duplicates

    print("NEWSMOROCCO INDEXABILITY AUDIT")
    for key in (
        "articles_total", "indexable", "noindex", "original",
        "aggregated_or_unclassified", "in_sitemap", "missing_description",
        "short_description_under_120", "short_summary_under_180",
        "missing_canonical", "missing_newsarticle_schema", "duplicate_title_groups"
    ):
        print(f"{key}: {stats[key]}")
    print(f"consistency_errors: {len(problems)}")
    for problem in problems[:50]:
        print("ERROR:", problem)
    if len(problems) > 50:
        print(f"... and {len(problems) - 50} more errors")
    if problems:
        raise SystemExit("Indexability audit found sitemap or robots consistency errors.")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Editorial quality pass: classify, filter, paginate and build an original-only sitemap.
Never deletes article files or rewrites article body copy.
"""
import html, json, re, xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlparse

SITE="https://www.nwesmomroco.com"
PAGE_SIZE=24
LABELS={"business":"اقتصاد المغرب","technology":"تكنولوجيا","sports":"رياضة","politics":"سياسة"}
MONTHS=["يناير","فبراير","مارس","أبريل","ماي","يونيو","يوليوز","غشت","شتنبر","أكتوبر","نونبر","دجنبر"]

def clean(s):
    return re.sub(r"\s+"," ",html.unescape(re.sub(r"<[^>]+>"," ",str(s or "")))).strip()

def clean_title(s):
    s=clean(s)
    s=re.sub(r"\s*(?:\|\s*Page\s*\d+|\|\s*Page\s*\d+\s*\|\s*MAP)\s*$","",s,flags=re.I)
    s=re.sub(r"\s*[|–—-]\s*(?:Page\s*\d+|MAP)\s*$","",s,flags=re.I)
    return s.strip(" |–—-")

AR_MONTH_MAP={m:i+1 for i,m in enumerate(MONTHS)}
AR_MONTH_MAP.update({"مايو":5,"يوليو":7,"أغسطس":8,"سبتمبر":9,"نوفمبر":11,"ديسمبر":12})

def date_iso(v):
    if not v:return ""
    v=str(v).strip().split("·")[0].strip()
    try:
        d=datetime.fromisoformat(v.replace("Z","+00:00"))
        if d.tzinfo is None:d=d.replace(tzinfo=timezone.utc)
        return d.astimezone(timezone.utc).isoformat(timespec="seconds")
    except Exception:pass
    try:
        d=parsedate_to_datetime(v)
        if d.tzinfo is None:d=d.replace(tzinfo=timezone.utc)
        return d.astimezone(timezone.utc).isoformat(timespec="seconds")
    except Exception:pass
    m=re.search(r"(\d{1,2})\s+([\u0600-\u06ff]+)\s+(\d{4})",v)
    if m and m.group(2) in AR_MONTH_MAP:
        try:
            d=datetime(int(m.group(3)),AR_MONTH_MAP[m.group(2)],int(m.group(1)),tzinfo=timezone.utc)
            return d.isoformat(timespec="seconds")
        except Exception:pass
    return ""

def date_ar(v):
    iso=date_iso(v)
    if not iso:return clean(v)
    d=datetime.fromisoformat(iso)
    return f"{d.day} {MONTHS[d.month-1]} {d.year}"

def schema_for(raw):
    for m in re.finditer(r'<script\b[^>]*type=["]application/ld\+json["][^>]*>(.*?)</script>',raw,re.I|re.S):
        try:
            obj=json.loads(m.group(1))
            if isinstance(obj,dict) and obj.get("@type")=="NewsArticle":return obj
            if isinstance(obj,dict) and isinstance(obj.get("@graph"),list):
                found=next((x for x in obj["@graph"] if x.get("@type")=="NewsArticle"),None)
                if found:return found
        except Exception:pass
    return {}

def meta_value(raw,key):
    m=re.search(r'<meta\b(?=[^>]*\bname=["]'+re.escape(key)+r'["])(?=[^>]*\bcontent=["]([^"]*)["])[^>]*>',raw,re.I|re.S)
    return html.unescape(m.group(1)) if m else ""

def set_meta(raw,key,value):
    tag='<meta name="'+key+'" content="'+html.escape(str(value),quote=True)+'">'
    pat=re.compile(r'<meta\b(?=[^>]*\bname=["]'+re.escape(key)+r'["])[^>]*>',re.I)
    return pat.sub(tag,raw,count=1) if pat.search(raw) else re.sub(r'</head\s*>',tag+'\n</head>',raw,count=1,flags=re.I)

def upsert_schema(raw,obj):
    block='<script type="application/ld+json">'+json.dumps(obj,ensure_ascii=False,separators=(",",":"))+'</script>'
    pat=re.compile(r'<script\b(?=[^>]*type=["]application/ld\+json["])[^>]*>.*?</script>',re.I|re.S)
    if pat.search(raw):return pat.sub(block,raw,count=1)
    return re.sub(r'</head\s*>',block+'\n</head>',raw,count=1,flags=re.I)

def source_from(raw,obj):
    m=re.search(r'<div\b[^>]*class=["][^"]*meta[^"]*["][^>]*>(.*?)</div>',raw,re.I|re.S)
    visible=clean(m.group(1)) if m else ""
    return visible.split("•")[0].strip() or str(obj.get("sourceOrganization","") or "")

def classify(source):
    # Manual/editorial pages explicitly identify NewsMorocco in their source line.
    return "original" if "newsmorocco" in source.lower() else "aggregated"

def _match_category(text):
    t=text.lower()
    if re.search(r"تكنولوجيا|ذكاء اصطناعي|رقمي|معلوميات|هاتف|برمج|سيبراني|مسيّر|مسيرة|درون|technology|artificial intelligence|cyber|drone",t):return "technology"
    if re.search(r"رياضة|كرة|المنتخب|الوداد|الرجاء|كأس|مباراة|لاعب|فيفا|كاف|فوتسال|الطاس|football|sport|pfl",t):return "sports"
    if re.search(r"اقتصاد|اقتصادي|بنك|استثمار|أسعار|الأسواق|الدرهم|مالية|ميزانية|توظيف|مناصب|تشغيل|أسمدة|فوسفاط|business|market|econom",t):return "business"
    if re.search(r"سياسة|سياسي|حكومة|وزير|برلمان|انتخابات|حزب|الصحراء|الأمم المتحدة|الملك|دبلوماس|المينورسو|politic|government",t):return "politics"
    return ""

def category_of(obj,title,description,raw):
    existing=str(obj.get("articleSection","")).lower()
    if existing in ("policy","politics"):return "politics"
    if existing in LABELS:return existing
    # Match title + description first so unrelated body mentions do not misclassify.
    found=_match_category(title+" "+description)
    if found:return found
    return _match_category(clean(raw[:3000])) or "general"

def allowed(slug,source,title,description,config):
    low=source.lower()
    if any(x.lower() in low for x in config.get("blocked_sources",[])):return False
    allow=config.get("sections",{}).get(slug,[])
    if allow and not any(x.lower() in low for x in allow):return False
    if slug=="business":
        t=(title+" "+description).lower()
        if not any(x.lower() in t for x in config.get("business_morocco_terms",[])):return False
        if re.search(r"broadway|theatre|theater|stage|musical|wall street|nasdaq|dow jones|s&p 500|hollywood|artificial intelligence",t,re.I) and not re.search(r"المغرب|morocco|moroccan|الدرهم",t,re.I):return False
    return True

def canonical(raw,slug,page):
    m=re.search(r'<link\b(?=[^>]*rel=["]canonical["])(?=[^>]*href=["]([^"]+)["])[^>]*>',raw,re.I)
    url=SITE+"/"+slug+"/" if page==1 else SITE+"/"+slug+"/page/"+str(page)+"/"
    tag='<link rel="canonical" href="'+url+'">'
    return re.sub(r'<link\b(?=[^>]*rel=["]canonical["])[^>]*>',tag,raw,count=1,flags=re.I) if m else re.sub(r'</head\s*>',tag+'\n</head>',raw,count=1,flags=re.I)

def card(item):
    title=html.escape(item["title"])
    desc=html.escape(item.get("description","")[:190])
    url=html.escape(item["url"],quote=True)
    image=html.escape(item.get("image") or "/og-default.jpg",quote=True)
    date=html.escape(date_ar(item.get("date","")))
    badge='<span class="original-badge">أصلي</span>' if item["content_type"]=="original" else ""
    return f'<article class="news-card"><a href="{url}"><img src="{image}" alt="{title}" width="640" height="360" loading="lazy"><div class="news-body">{badge}<h2>{title}</h2><p>{desc}</p><time class="news-meta" dir="rtl" style="unicode-bidi:isolate">{date}</time></div></a></article>'

def build_category(slug,items,page,total_pages):
    label=LABELS[slug]
    start=(page-1)*PAGE_SIZE
    subset=items[start:start+PAGE_SIZE]
    cards="\n".join(card(x) for x in subset) or '<p class="empty">لا توجد مقالات منشورة في هذا التصنيف حالياً.</p>'
    base="/"+slug+"/"
    nav='<nav class="pagination" aria-label="التنقل بين الصفحات">'
    if page>1:nav+=f'<a rel="prev" href="{base if page==2 else base+"page/"+str(page-1)+"/"}">السابق</a>'
    nav+=f'<span>صفحة {page} من {total_pages}</span>'
    if page<total_pages:nav+=f'<a rel="next" href="{base}page/{page+1}/">التالي</a>'
    nav+='</nav>'
    canonical=SITE+base if page==1 else SITE+base+"page/"+str(page)+"/"
    page_title=f'{label}{" | الصفحة "+str(page) if page>1 else ""} | NewsMorocco'
    page_desc=f'آخر أخبار {label} في المغرب. صفحة {page} من {total_pages}.'
    return f'''<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#17212b">
<title>{page_title}</title><meta name="description" content="{page_desc}">
<link rel="canonical" href="{canonical}"><link rel="icon" type="image/svg+xml" href="/favicon.svg"><link rel="icon" href="/favicon.ico" sizes="any"><link rel="stylesheet" href="/style-mobile-fixed.css"><meta name="robots" content="index,follow,max-image-preview:large"><meta property="og:type" content="website"><meta property="og:site_name" content="NewsMorocco"><meta property="og:url" content="{canonical}"><meta property="og:title" content="{page_title}"><meta property="og:description" content="{page_desc}"><meta property="og:image" content="{SITE}/og-default.jpg"><meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{page_title}"><meta name="twitter:description" content="{page_desc}"><meta name="twitter:image" content="{SITE}/og-default.jpg"><script async src="https://www.googletagmanager.com/gtag/js?id=G-K99FV068T3"></script><script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments)}}gtag('js',new Date());gtag('config','G-K99FV068T3');</script><script>(function(s){{s.dataset.zone='12159034',s.src='https://nap5k.com/tag.min.js'}})([document.documentElement, document.body].filter(Boolean).pop().appendChild(document.createElement('script')))</script>
<style>*{{box-sizing:border-box}}body{{margin:0;background:#f4f6f8;color:#17212b;font:17px/1.8 Arial,sans-serif}}main{{max-width:1180px;margin:auto;padding:28px 16px 55px}}h1{{font-size:32px;margin:0 0 8px}}.intro{{color:#667085;margin:0 0 22px}}.grid{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:18px}}.news-body{{padding:15px}}.news-body h2{{font-size:19px;line-height:1.55;margin:0 0 8px}}.news-body p{{color:#667085;margin:0 0 10px}}.news-meta{{font-size:12px;color:#87919b}}.original-badge{{display:inline-block;background:#e6f4ee;color:#087f5b;padding:2px 8px;border-radius:6px;font-size:12px;font-weight:bold;margin-bottom:8px}}.pagination{{display:flex;justify-content:center;align-items:center;gap:20px;margin:28px 0}}.pagination a{{color:#087f5b;font-weight:bold}}@media(max-width:800px){{.grid{{grid-template-columns:repeat(2,minmax(0,1fr))}}}}@media(max-width:560px){{.grid{{grid-template-columns:1fr}}h1{{font-size:25px}}}}</style></head>
<body><header class="header"><div class="header-inner"><a class="logo" href="/">News<span>Morocco</span></a><nav aria-label="الأقسام"><a href="/">الرئيسية</a><a href="/politics/"{" class=\"active\"" if slug=="politics" else ""}>سياسة</a><a href="/business/"{" class=\"active\"" if slug=="business" else ""}>اقتصاد</a><a href="/technology/"{" class=\"active\"" if slug=="technology" else ""}>تكنولوجيا</a><a href="/sports/"{" class=\"active\"" if slug=="sports" else ""}>رياضة</a><a href="/articles/">المقالات</a></nav></div></header>
<main><h1>{label}</h1><p class="intro">أخبار القسم — {len(items)} مقالاً</p><section class="grid">{cards}</section>{nav}</main>
<footer class="site-footer"><strong>NewsMorocco</strong><div class="footer-links"><a href="/about.html">من نحن</a><a href="/articles/">المقالات</a><a href="/editorial-policy.html">السياسة التحريرية</a><a href="/contact.html">اتصل بنا</a><a href="/privacy.html">الخصوصية</a><a href="/disclaimer.html">إخلاء المسؤولية</a></div><div class="footer-social"><a href="https://www.facebook.com/share/14tYa4WRCSc/" target="_blank" rel="noopener noreferrer">Facebook</a><a href="https://www.tiktok.com/@akhbaralmaghribe" target="_blank" rel="noopener noreferrer">TikTok</a></div><small>© 2027 NewsMorocco</small></footer></body></html>'''

def main():
    config=json.loads(Path("sources-config.json").read_text(encoding="utf-8"))
    before_urls=[]
    sitemap=Path("sitemap.xml")
    if sitemap.exists():
        try:before_urls=[x.text for x in ET.parse(sitemap).getroot().iter() if x.tag.endswith("loc")]
        except Exception:pass
    pages=[]
    titles={}
    for path in sorted(Path(".").glob("article-*.html")):
        raw=path.read_text(encoding="utf-8",errors="ignore")
        obj=schema_for(raw)
        hm=re.search(r"<h1\b[^>]*>(.*?)</h1>",raw,re.I|re.S)
        tm=re.search(r"<title\b[^>]*>(.*?)</title>",raw,re.I|re.S)
        title=clean_title(hm.group(1) if hm else (tm.group(1) if tm else path.stem))
        title=re.sub(r"\s*\|\s*NewsMorocco\s*$","",title,flags=re.I)
        desc=meta_value(raw,"description") or str(obj.get("description",""))
        if clean(title).casefold()==clean(desc).casefold():desc=""
        source=source_from(raw,obj)
        ctype=classify(source)
        slug=category_of(obj,title,desc,raw)
        pub=date_iso(obj.get("datePublished") or meta_value(raw,"published_time"))
        if pub:obj["datePublished"]=pub
        obj["headline"]=title
        if desc:obj["description"]=desc
        else:
            obj.pop("description",None)
            raw=set_meta(raw,"description","")
            raw=set_meta(raw,"twitter:description","")
        obj["articleSection"]=slug
        obj["contentType"]=ctype
        if isinstance(obj.get("publisher"),dict) and "logo" not in obj["publisher"]:
            obj["publisher"]["logo"]={"@type":"ImageObject","url":SITE+"/og-default.jpg"}
        if ctype=="aggregated":raw=set_meta(raw,"robots","noindex, follow")
        else:
            robots=meta_value(raw,"robots")
            if "noindex" in robots.lower():raw=set_meta(raw,"robots","index, follow, max-image-preview:large")
        # Display title cleanup; body paragraphs remain untouched.
        raw=re.sub(r"(<h1\b[^>]*>).*?(</h1>)",lambda m:m.group(1)+html.escape(title)+m.group(2),raw,count=1,flags=re.I|re.S)
        raw=re.sub(r"(<title\b[^>]*>).*?(</title>)",lambda m:m.group(1)+html.escape(title+" | NewsMorocco")+m.group(2),raw,count=1,flags=re.I|re.S)
        if pub:
            visible=date_ar(pub)
            meta_inner='<span dir="auto" style="unicode-bidi:isolate">'+html.escape(source)+'</span>'+(' • <span dir="rtl" style="unicode-bidi:isolate">'+html.escape(visible)+'</span>' if visible else "")
            raw=re.sub(r'(<div\b[^>]*class=["][^"]*meta[^"]*["][^>]*>).*?(</div>)',lambda m:m.group(1)+meta_inner+m.group(2),raw,count=1,flags=re.I|re.S)
        # Ensure favicon and GA4 are present on every article page.
        if 'rel="icon"' not in raw and "rel='icon'" not in raw:
            raw=re.sub(r'</head\s*>','<link rel="icon" type="image/svg+xml" href="/favicon.svg">\n<link rel="icon" href="/favicon.ico" sizes="any">\n</head>',raw,count=1,flags=re.I)
        if 'G-K99FV068T3' not in raw:
            ga='<script async src="https://www.googletagmanager.com/gtag/js?id=G-K99FV068T3"></script>\n<script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments)}gtag(\'js\',new Date());gtag(\'config\',\'G-K99FV068T3\');</script>'
            raw=re.sub(r'</head\s*>',ga+'\n</head>',raw,count=1,flags=re.I)
        raw=upsert_schema(raw,obj)
        path.write_text(raw,encoding="utf-8")
        # de-duplicate by normalized cleaned headline, preserving first/latest article.
        key=re.sub(r"[^\w\u0600-\u06ff]+"," ",title.casefold()).strip()
        if key in titles:continue
        titles[key]=path.name
        image=""
        im=re.search(r'<img\b[^>]*src=["]([^"]+)["]',raw,re.I)
        if im:image=html.unescape(im.group(1))
        if image and image.startswith("/"):image=SITE+image
        item={"title":title,"description":desc,"url":"/"+path.name,"image":image,"date":pub,"source":source,"content_type":ctype,"category":slug}
        pages.append(item)
    # Filter each section against explicit source policy and topic relevance.
    section_items={}
    for slug in LABELS:
        section_items[slug]=[x for x in pages if x["category"]==slug and allowed(slug,x["source"],x["title"],x["description"],config)]
        section_items[slug].sort(key=lambda x:x.get("date",""),reverse=True)
        total=max(1,(len(section_items[slug])+PAGE_SIZE-1)//PAGE_SIZE)
        for page in range(1,total+1):
            folder=Path(slug) if page==1 else Path(slug)/"page"/str(page)
            folder.mkdir(parents=True,exist_ok=True)
            (folder/"index.html").write_text(build_category(slug,section_items[slug],page,total),encoding="utf-8")
    # Sitemap counts before/after; original article URLs + root category/trust pages only (no /page/N/ bloat).
    today=datetime.now(timezone.utc).date().isoformat()
    urls={"/":today,"/articles/":today}
    for slug in section_items:
        urls["/"+slug+"/"]=today
    for x in pages:
        if x["content_type"]=="original":
            urls[x["url"]]=(x.get("date") or "")[:10] or today
    for name in ("about.html","contact.html","editorial-policy.html","privacy.html","disclaimer.html","terms.html"):
        if Path(name).exists():urls["/"+name]=today
    root=ET.Element("urlset",xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    for path,last in sorted(urls.items()):
        u=ET.SubElement(root,"url");ET.SubElement(u,"loc").text=SITE+path;ET.SubElement(u,"lastmod").text=last
    ET.ElementTree(root).write(sitemap,encoding="utf-8",xml_declaration=True)
    # Reclassify feed entries and normalize dates so JS sorting never yields NaN.
    feed=Path("news.json")
    if feed.exists():
        data=json.loads(feed.read_text(encoding="utf-8"))
        for a in data.get("articles",[]):
            src=str(a.get("domain",""))
            a["content_type"]="original" if "newsmorocco" in src.lower() else "aggregated"
            a["title"]=clean_title(a.get("title",""))
            if clean(a.get("title","")).casefold()==clean(a.get("description","")).casefold():a["description"]=""
            iso=date_iso(a.get("date",""))
            if iso:a["date"]=iso
        data["articles"].sort(key=lambda a:(a.get("content_type")=="original",date_iso(a.get("date",""))),reverse=True)
        feed.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
    # Keep priority-feed entries classified and dates normalized too.
    priority=Path("priority-news.json")
    if priority.exists():
        pdata=json.loads(priority.read_text(encoding="utf-8"))
        for a in pdata.get("articles",[]):
            a["content_type"]="original" if "newsmorocco" in str(a.get("domain","")).lower() else "aggregated"
            a["title"]=clean_title(a.get("title",""))
            if clean(a.get("title","")).casefold()==clean(a.get("description","")).casefold():a["description"]=""
            iso=date_iso(a.get("date",""))
            if iso:a["date"]=iso
        pdata["articles"].sort(key=lambda a:(a.get("content_type")=="original",date_iso(a.get("date",""))),reverse=True)
        priority.write_text(json.dumps(pdata,ensure_ascii=False,indent=2),encoding="utf-8")
    # Summary and assertions: all originals indexed; no aggregate indexed.
    original=[x for x in pages if x["content_type"]=="original"]
    aggregated=[x for x in pages if x["content_type"]=="aggregated"]
    sitemap_text=sitemap.read_text(encoding="utf-8")
    missing=[x["url"] for x in original if SITE+x["url"] not in sitemap_text]
    bad=[]
    for x in pages:
        raw=Path(x["url"].lstrip("/")).read_text(encoding="utf-8",errors="ignore")
        has_noindex=bool(re.search(r'<meta\b(?=[^>]*name=["]robots["])(?=[^>]*content=["][^"]*noindex)',raw,re.I))
        if x["content_type"]=="original" and has_noindex:bad.append(x["url"]+": original noindex")
        if x["content_type"]=="aggregated" and not has_noindex:bad.append(x["url"]+": aggregate indexable")
    # Local links in article pages must resolve to an existing file or directory index.
    broken=[]
    for p in Path(".").glob("article-*.html"):
        raw=p.read_text(encoding="utf-8",errors="ignore")
        for href in re.findall(r"""\bhref=["']([^"']+)["']""",raw,re.I):
            if not href or href.startswith(("#","http://","https://","mailto:","tel:","javascript:","data:")):continue
            target=href.split("#",1)[0].split("?",1)[0].lstrip("/")
            if not target:continue
            q=Path(target)
            if q.is_dir():q=q/"index.html"
            if not q.exists():broken.append(f"{p.name} -> {href}")
    # JSON-LD parse validation for all article pages.
    schema_errors=0
    for p in Path(".").glob("article-*.html"):
        raw=p.read_text(encoding="utf-8",errors="ignore")
        for m in re.finditer(r'<script\b[^>]*type=["]application/ld\+json["][^>]*>(.*?)</script>',raw,re.I|re.S):
            try:json.loads(m.group(1))
            except Exception:schema_errors+=1
    print("CONTENT QUALITY REPORT")
    print(f"Articles: original={len(original)} aggregated={len(aggregated)}")
    print(f"Sitemap URLs: before={len(before_urls)} after={len(urls)}")
    print(f"Original missing from sitemap={len(missing)}; robots classification errors={len(bad)}; broken local links={len(broken)}; JSON-LD errors={schema_errors}")
    print("Stopped sources:",", ".join(config.get("blocked_sources",[])))
    if missing or bad or broken or schema_errors:raise SystemExit("Content quality validation failed")

if __name__=="__main__":main()

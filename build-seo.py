#!/usr/bin/env python3
"""Build NewsMorocco SEO metadata and static category pages without changing story copy."""
import html,json,re
from datetime import datetime,timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urljoin

SITE="https://www.nwesmomroco.com"
DEFAULT_IMAGE=SITE+"/og-default.jpg"
CATEGORIES={
 "business":("اقتصاد المغرب","آخر أخبار الاقتصاد المغربي والأسواق والاستثمار والتشغيل."),
 "technology":("تكنولوجيا","آخر أخبار التكنولوجيا والذكاء الاصطناعي والتحول الرقمي في المغرب والعالم."),
 "sports":("رياضة","آخر أخبار الرياضة المغربية والمنتخبات والأندية والبطولات."),
 "politics":("سياسة","آخر أخبار السياسة المغربية والعلاقات الدولية والقرارات الحكومية.")
}
MONTHS={"يناير":1,"فبراير":2,"مارس":3,"أبريل":4,"ابريل":4,"ماي":5,"يونيو":6,"يوليوز":7,"يوليو":7,"غشت":8,"أغسطس":8,"شتنبر":9,"سبتمبر":9,"أكتوبر":10,"اكتوبر":10,"نونبر":11,"نوفمبر":11,"دجنبر":12,"ديسمبر":12}

def clean(s):
 return html.unescape(re.sub(r"<[^>]+>"," ",str(s or ""))).strip()

def meta(raw,key,attr="name"):
 for pat in (r"<meta\b(?=[^>]*\b"+re.escape(attr)+r"\s*=\s*['\"]"+re.escape(key)+r"['\"])(?=[^>]*\bcontent\s*=\s*['\"]([^'\"]*)['\"])[^>]*>",r"<meta\b(?=[^>]*\bcontent\s*=\s*['\"]([^'\"]*)['\"])(?=[^>]*\b"+re.escape(attr)+r"\s*=\s*['\"]"+re.escape(key)+r"['\"])[^>]*>"):
  m=re.search(pat,raw,re.I|re.S)
  if m:return html.unescape(m.group(1))
 return ""

def upsert(raw,key,value,attr="name"):
 tag='<meta '+attr+'="'+key+'" content="'+html.escape(str(value),quote=True)+'">'
 pat=re.compile(r"<meta\b(?=[^>]*\b"+re.escape(attr)+r"\s*=\s*['\"]"+re.escape(key)+r"['\"])[^>]*>",re.I)
 return pat.sub(tag,raw,count=1) if pat.search(raw) else re.sub(r"</head\s*>",tag+"\n</head>",raw,count=1,flags=re.I)

def date_iso(value):
 if not value:return ""
 value=str(value).strip()
 try:
  d=datetime.fromisoformat(value.replace("Z","+00:00"))
  if d.tzinfo is None:d=d.replace(tzinfo=timezone.utc)
  return d.astimezone(timezone.utc).isoformat(timespec="seconds")
 except Exception:pass
 m=re.search(r"(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun),?\s+\d{1,2}\s+\w+\s+\d{4}\s+\d{2}:\d{2}:\d{2}\s+GMT",value,re.I)
 if m:
  try:
   d=parsedate_to_datetime(m.group(0))
   if d.tzinfo is None:d=d.replace(tzinfo=timezone.utc)
   return d.astimezone(timezone.utc).isoformat(timespec="seconds")
  except Exception:pass
 try:
  d=parsedate_to_datetime(value)
  if d.tzinfo is None:d=d.replace(tzinfo=timezone.utc)
  return d.astimezone(timezone.utc).isoformat(timespec="seconds")
 except Exception:pass
 m=re.search(r"(\d{1,2})\s+(يناير|فبراير|مارس|أبريل|ابريل|ماي|يونيو|يوليوز|يوليو|غشت|أغسطس|شتنبر|سبتمبر|أكتوبر|اكتوبر|نونبر|نوفمبر|دجنبر|ديسمبر)\s+(\d{4})",value)
 if m:
  try:return datetime(int(m.group(3)),MONTHS[m.group(2)],int(m.group(1)),tzinfo=timezone.utc).isoformat(timespec="seconds")
  except ValueError:pass
 m=re.search(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})",value)
 if m:
  try:return datetime(int(m.group(1)),int(m.group(2)),int(m.group(3)),tzinfo=timezone.utc).isoformat(timespec="seconds")
  except ValueError:pass
 return ""

def category(raw,title="",desc="",existing=""):
 c=str(existing or "").lower()
 if c in ("policy","politics"):return "politics"
 if c in CATEGORIES:return c
 t=(title+" "+desc+" "+clean(raw[:6000])).lower()
 if re.search(r"رياضة|كرة|المنتخب|الوداد|الرجاء|كأس|مباراة|لاعب|فيفا|كاف|futsal|football|sport",t):return "sports"
 if re.search(r"اقتصاد|اقتصادي|بنك|استثمار|أسعار|الأسواق|الدرهم|مالية|ميزانية|توظيف|مناصب|تشغيل|business|market|econom",t):return "business"
 if re.search(r"تكنولوجيا|تقنية|ذكاء اصطناعي|رقمي|معلوميات|هاتف|برمج|technology|artificial intelligence|cyber",t):return "technology"
 if re.search(r"سياسة|سياسي|حكومة|وزير|برلمان|انتخابات|حزب|الصحراء|الأمم المتحدة|الملك|دبلوماس|علاقات دولية|politic|government",t):return "politics"
 return "general"

def get_schema(raw):
 for m in re.finditer(r'<script\b[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',raw,re.I|re.S):
  try:
   x=json.loads(m.group(1).strip())
   if isinstance(x,list):x=next((v for v in x if isinstance(v,dict)),{})
   if isinstance(x,dict) and x.get("@type")=="NewsArticle": return x,m
  except (ValueError,TypeError):
   continue
 return {},None

def process(path):
 raw=path.read_text(encoding="utf-8",errors="ignore")
 schema,match=get_schema(raw)
 m=re.search(r"<h1\b[^>]*>(.*?)</h1>",raw,re.I|re.S) or re.search(r"<title\b[^>]*>(.*?)</title>",raw,re.I|re.S)
 title=clean(m.group(1)) if m else path.stem
 desc=meta(raw,"description") or schema.get("description","")
 cm=re.search(r'<link\b(?=[^>]*\brel=["\']canonical["\'])(?=[^>]*\bhref=["\']([^"\']+)["\'])[^>]*>',raw,re.I|re.S)
 canonical=html.unescape(cm.group(1)) if cm else SITE+"/"+path.name
 if not canonical.startswith("http"):canonical=urljoin(SITE+"/",canonical)
 pub=date_iso(schema.get("datePublished") or meta(raw,"published_time","property"))
 if not pub:
  dm=re.search(r'<(?:div|p)[^>]*class=["\'][^"\']*meta[^"\']*["\'][^>]*>(.*?)</(?:div|p)>',raw,re.I|re.S)
  pub=date_iso(clean(dm.group(1))) if dm else ""
 mod=date_iso(schema.get("dateModified") or meta(raw,"modified_time","property")) or pub
 image=schema.get("image","")
 if isinstance(image,list):image=image[0] if image else ""
 if not image or image==DEFAULT_IMAGE:
  im=re.search(r'<img\b[^>]*\bsrc=["\']([^"\']+)["\']',raw,re.I)
  candidate=html.unescape(im.group(1)) if im else ""
  if candidate and "photo-1504711434969-e33886168f5c" not in candidate:image=candidate
 if not image or "photo-1504711434969-e33886168f5c" in image:image=DEFAULT_IMAGE
 else:image=urljoin(SITE+"/",image)
 social_image=DEFAULT_IMAGE if image.lower().split("?")[0].endswith(".svg") else image
 cat=category(raw,title,desc,schema.get("articleSection",""))
 schema.update({"@context":"https://schema.org","@type":"NewsArticle","headline":title,"image":[social_image],"dateModified":mod,"author":{"@type":"Organization","name":"NewsMorocco","url":SITE},"publisher":{"@type":"Organization","name":"NewsMorocco","url":SITE},"mainEntityOfPage":{"@type":"WebPage","@id":canonical},"inLanguage":"ar","articleSection":cat})
 if desc:schema["description"]=desc[:500]
 if pub:schema["datePublished"]=pub
 else:schema.pop("datePublished",None)
 if mod:schema["dateModified"]=mod
 else:schema.pop("dateModified",None)
 raw=upsert(raw,"og:image",social_image,"property")
 raw=upsert(raw,"og:url",canonical,"property")
 raw=upsert(raw,"twitter:card","summary_large_image")
 raw=upsert(raw,"twitter:image",social_image)
 raw=upsert(raw,"twitter:title",title)
 if desc:raw=upsert(raw,"twitter:description",desc[:200])
 block='<script type="application/ld+json">'+json.dumps(schema,ensure_ascii=False,separators=(",",":"))+'</script>'
 raw=re.sub(r'<script\b(?=[^>]*type=["\']application/ld\+json["\'])[^>]*>.*?</script>',"",raw,flags=re.I|re.S)
 raw=re.sub(r"</head\s*>",block+"\n</head>",raw,count=1,flags=re.I)
 path.write_text(raw,encoding="utf-8")
 return {"title":title,"description":desc,"image":image,"social_image":social_image,"url":"/"+path.name,"category":cat,"date":pub or mod,"lastmod":mod}

def date_key(item):
 return date_iso(item.get("date") or item.get("lastmod")) or ""

def card(a):
 title=html.escape(str(a.get("title","")))
 desc=html.escape(str(a.get("description",""))[:220])
 url=html.escape(str(a.get("url") or "#"),quote=True)
 image=html.escape(str(a.get("image") or DEFAULT_IMAGE),quote=True)
 date=html.escape(str(a.get("date") or ""))
 return '<article class="news-card"><a href="'+url+'"><img src="'+image+'" alt="'+title+'" loading="lazy"><div class="news-body"><h2>'+title+'</h2><p>'+desc+'</p><time class="news-meta">'+date+'</time></div></a></article>'

def category_html(slug,items):
 label,desc=CATEGORIES[slug]
 cards="\n".join(card(a) for a in items) or '<p class="empty">لا توجد مقالات منشورة في هذا التصنيف حالياً.</p>'
 return '''<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>'''+html.escape(label+" | NewsMorocco")+'''</title><meta name="description" content="'''+html.escape(desc,quote=True)+'''">
<link rel="canonical" href="'''+SITE+"/"+slug+'''/"><meta name="robots" content="index,follow,max-image-preview:large">
<meta property="og:type" content="website"><meta property="og:site_name" content="NewsMorocco"><meta property="og:title" content="'''+html.escape(label,quote=True)+'''"><meta property="og:description" content="'''+html.escape(desc,quote=True)+'''"><meta property="og:image" content="'''+DEFAULT_IMAGE+'''">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:image" content="'''+DEFAULT_IMAGE+'''">
<style>*{box-sizing:border-box}body{margin:0;background:#f4f6f8;color:#17212b;font:17px/1.8 Arial,sans-serif}header{background:#17212b;color:white;padding:16px}header .wrap,main{max-width:1180px;margin:auto}header a{color:white;text-decoration:none;font-weight:800;font-size:24px}nav{display:flex;gap:18px;flex-wrap:wrap;margin-top:10px}nav a{color:#fff;text-decoration:none}main{padding:28px 16px 55px}h1{font-size:32px;margin:0 0 8px}.intro{color:#667085;margin:0 0 22px}.grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:18px}.news-card{background:#fff;border-radius:14px;overflow:hidden;box-shadow:0 3px 14px #0000000d}.news-card a{color:inherit;text-decoration:none}.news-card img{width:100%;height:190px;object-fit:cover;display:block}.news-body{padding:15px}.news-body h2{font-size:19px;line-height:1.55;margin:0 0 8px}.news-body p{color:#667085;margin:0 0 10px}.news-meta{font-size:12px;color:#87919b}.empty{background:white;padding:25px;border-radius:10px}@media(max-width:800px){.grid{grid-template-columns:repeat(2,minmax(0,1fr))}}@media(max-width:560px){.grid{grid-template-columns:1fr}h1{font-size:25px}}</style></head>
<body><header><div class="wrap"><a href="/">NewsMorocco 🇲🇦</a><nav><a href="/">الرئيسية</a><a href="/politics/">سياسة</a><a href="/business/">اقتصاد</a><a href="/technology/">تكنولوجيا</a><a href="/sports/">رياضة</a><a href="/articles/">المقالات</a></nav></div></header>
<main><h1>'''+html.escape(label)+'''</h1><p class="intro">'''+html.escape(desc)+''' — '''+str(len(items))+''' مقالاً</p><section class="grid">'''+cards+'''</section></main></body></html>'''

def main():
 articles=[process(p) for p in sorted(Path(".").glob("article-*.html"))]
 by_url={a["url"]:a for a in articles}
 ip=Path("articles-index.json")
 archive=json.loads(ip.read_text(encoding="utf-8")) if ip.exists() else []
 for item in archive:
  found=by_url.get(item.get("url",""))
  if found:
   item["category"]=found["category"];item["image"]=found["image"]
   item["date"]=item.get("date") or found["date"]
  else:item["category"]=category("",item.get("title",""),item.get("description",""),item.get("category",""))
 known={x.get("url") for x in archive}
 for a in articles:
  if a["url"] not in known:archive.append({k:a.get(k,"") for k in ("category","title","description","image","url","date")})
 archive.sort(key=date_key,reverse=True)
 ip.write_text(json.dumps(archive,ensure_ascii=False,indent=2),encoding="utf-8")
 for slug in CATEGORIES:
  items=sorted([x for x in archive if x.get("category")==slug],key=date_key,reverse=True)
  out=Path(slug)/"index.html";out.parent.mkdir(parents=True,exist_ok=True)
  out.write_text(category_html(slug,items),encoding="utf-8")
 # Normalize social preview images across non-article HTML pages.
 for page in Path(".").rglob("*.html"):
  if page.name.startswith("article-"): continue
  page_raw=page.read_text(encoding="utf-8",errors="ignore")
  current=meta(page_raw,"og:image","property")
  if not current or current.lower().split("?")[0].endswith(".svg"):
   page_raw=upsert(page_raw,"og:image",DEFAULT_IMAGE,"property")
  tw=meta(page_raw,"twitter:image")
  if not tw or tw.lower().split("?")[0].endswith(".svg"):
   page_raw=upsert(page_raw,"twitter:image",DEFAULT_IMAGE)
  if not meta(page_raw,"twitter:card"):
   page_raw=upsert(page_raw,"twitter:card","summary_large_image")
  page.write_text(page_raw,encoding="utf-8")
 index=Path("index.html");raw=index.read_text(encoding="utf-8")
 raw=raw.replace('href="/?category=business"','href="/business/"').replace('href="/?category=technology"','href="/technology/"').replace('href="/?category=sports"','href="/sports/"')
 if 'href="/politics/"' not in raw:raw=raw.replace('<a href="/business/" data-category="business">اقتصاد</a>','<a href="/politics/" data-category="politics">سياسة</a><a href="/business/" data-category="business">اقتصاد</a>')
 raw=upsert(raw,"og:image",DEFAULT_IMAGE,"property");raw=upsert(raw,"twitter:card","summary_large_image");raw=upsert(raw,"twitter:image",DEFAULT_IMAGE)
 graph={"@context":"https://schema.org","@graph":[{"@type":"Organization","@id":SITE+"/#organization","name":"NewsMorocco","url":SITE+"/","logo":{"@type":"ImageObject","url":DEFAULT_IMAGE}},{"@type":"WebSite","@id":SITE+"/#website","url":SITE+"/","name":"NewsMorocco","inLanguage":"ar","publisher":{"@id":SITE+"/#organization"}}]}
 block='<script type="application/ld+json">'+json.dumps(graph,ensure_ascii=False,separators=(",",":"))+'</script>'
 if re.search(r'<script\b[^>]*type=["\']application/ld\+json["\']',raw,re.I):raw=re.sub(r'<script\b[^>]*type=["\']application/ld\+json["\'][^>]*>.*?</script>',block,raw,count=1,flags=re.I|re.S)
 else:raw=re.sub(r"</head\s*>",block+"\n</head>",raw,count=1,flags=re.I)
 sections='''<section class="home-section"><h2>⭐ أبرز الأخبار</h2><div id="mostReadGrid" class="home-mini-grid"></div></section>
<section class="home-section"><h2>🇲🇦 أحدث أخبار السياسة</h2><div id="politicsGrid" class="home-mini-grid"></div><a href="/politics/">كل أخبار السياسة ←</a></section>
<section class="home-section"><h2>💰 أخبار الاقتصاد</h2><div id="businessGrid" class="home-mini-grid"></div><a href="/business/">كل أخبار الاقتصاد ←</a></section>
<section class="home-section"><h2>🤖 أخبار التكنولوجيا</h2><div id="technologyGrid" class="home-mini-grid"></div><a href="/technology/">كل أخبار التكنولوجيا ←</a></section>
<section class="home-section"><h2>⚽ أخبار الرياضة</h2><div id="sportsGrid" class="home-mini-grid"></div><a href="/sports/">كل أخبار الرياضة ←</a></section>'''
 if 'id="mostReadGrid"' not in raw:raw=raw.replace('<div class="trust-box">',sections+'\n<div class="trust-box">')
 raw=raw.replace('.news-meta{margin-top:9px;color:#888;font-size:12px}', '.news-meta{margin-top:9px;color:#888;font-size:12px}.home-section{margin:28px 0;background:#fff;border-radius:14px;padding:18px}.home-section h2{margin:0 0 14px;font-size:22px}.home-mini-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}.home-mini-grid .news-card img{height:125px}.home-section>a{display:inline-block;margin-top:12px;color:#087f5b;font-weight:700}@media(max-width:650px){.home-mini-grid{grid-template-columns:1fr}}')
 js=r'''<script>
const DEFAULT_IMG="/og-default.jpg";
function categoryOf(a){let c=a.category||"general";if(c==="policy")return "politics";if(["politics","business","technology","sports"].includes(c))return c;const t=(a.title||"")+" "+(a.description||"");if(/رياض|كرة|المنتخب|الوداد|الرجاء|كأس|مباراة|لاعب|فيفا|كاف|futsal|football/i.test(t))return "sports";if(/اقتصاد|بنك|استثمار|أسعار|الأسواق|الدرهم|مالية|ميزانية|توظيف|مناصب|business/i.test(t))return "business";if(/تكنولوجيا|تقنية|ذكاء اصطناعي|رقمي|معلوميات|هاتف|technology|AI/i.test(t))return "technology";if(/سياسة|حكومة|وزير|برلمان|انتخابات|حزب|الصحراء|الأمم المتحدة|الملك|دبلوماس|politic/i.test(t))return "politics";return "general";}
function esc(s){return String(s||"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));}
function dateText(s){if(!s)return "التاريخ غير متوفر";const d=new Date(s);return Number.isNaN(d.getTime())?esc(s):new Intl.DateTimeFormat("ar-MA",{year:"numeric",month:"long",day:"numeric"}).format(d);}
function makeCard(a){const u=a.local_url||a.url||"#",ext=/^https?:\/\//i.test(u),img=a.image||DEFAULT_IMG;return '<article class="news-card"><a href="'+esc(u)+'"'+(ext?' target="_blank" rel="noopener noreferrer"':'')+'><img src="'+esc(img)+'" alt="'+esc(a.title)+'" loading="lazy"><div class="news-body"><div class="news-category">'+esc(categoryOf(a))+'</div><h2>'+esc(a.title)+'</h2><p>'+esc(a.description||"")+'</p><div class="news-meta"><time>'+dateText(a.date||a.datePublished)+'</time> · '+esc(a.domain||"NewsMorocco")+'</div></div></a></article>';}
function renderCards(id,items,n){const el=document.getElementById(id);if(el)el.innerHTML=items.slice(0,n).map(makeCard).join("")||'<p class="empty">لا توجد أخبار حالياً.</p>';}
async function loadHome(){try{const rs=await Promise.all([fetch("/news.json?ts="+Date.now(),{cache:"no-store"}),fetch("/priority-news.json?ts="+Date.now(),{cache:"no-store"})]);const n=rs[0].ok?await rs[0].json():{articles:[]},p=rs[1].ok?await rs[1].json():{articles:[]};const all=[...(p.articles||[]),...(n.articles||[])],seen=new Set();const unique=all.filter(a=>{const u=a.local_url||a.url||a.title;if(!a.title||seen.has(u))return false;seen.add(u);return true;}).map(a=>({...a,category:categoryOf(a)})).sort((a,b)=>new Date(b.date||0)-new Date(a.date||0));renderCards("newsGrid",unique,12);renderCards("mostReadGrid",p.articles||[],6);["politics","business","technology","sports"].forEach(c=>renderCards(c+"Grid",unique.filter(a=>categoryOf(a)===c),3));}catch(e){console.error("NewsMorocco home load",e);}}
const oldCat=new URLSearchParams(location.search).get("category");if(oldCat){const c=oldCat==="policy"?"politics":oldCat;location.replace(["politics","business","technology","sports"].includes(c)?"/"+c+"/":"/");}
loadHome();
</script>'''
 raw=re.sub(r'<script>\s*const FALLBACK_IMAGE=.*?</script>\s*</body>',js+'\n</body>',raw,count=1,flags=re.I|re.S)
 index.write_text(raw,encoding="utf-8")
 ap=Path("articles/index.html")
 if ap.exists():
  a=ap.read_text(encoding="utf-8").replace('data-cat="policy"','data-cat="politics"').replace("policy:'سياسة'","politics:'سياسة'")
  ap.write_text(a,encoding="utf-8")
 today=datetime.now(timezone.utc).date().isoformat()
 urls={"/":today,"/articles/":today}
 for slug in CATEGORIES:urls["/"+slug+"/"]=today
 for a in articles:urls[a["url"]]=(a.get("lastmod") or a.get("date") or "")[:10]
 for name in ("about.html","contact.html","editorial-policy.html"):
  if Path(name).exists():urls["/"+name]=today
 rows=['<?xml version="1.0" encoding="UTF-8"?>','<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
 for path,last in sorted(urls.items()):rows.append("  <url><loc>"+SITE+path+"</loc>"+("<lastmod>"+last+"</lastmod>" if last else "")+"</url>")
 rows.append("</urlset>");Path("sitemap.xml").write_text("\n".join(rows)+"\n",encoding="utf-8")
 robots=Path("robots.txt");r=robots.read_text(encoding="utf-8") if robots.exists() else "User-agent: *\nAllow: /\n"
 if "Sitemap: "+SITE+"/sitemap.xml" not in r:r+="\nSitemap: "+SITE+"/sitemap.xml\n"
 robots.write_text(r.rstrip()+"\n",encoding="utf-8")
 print("SEO build complete:",len(articles),"articles;",{c:sum(1 for x in archive if x.get("category")==c) for c in CATEGORIES})

if __name__=="__main__":main()

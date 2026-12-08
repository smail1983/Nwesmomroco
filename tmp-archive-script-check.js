(function(s){s.dataset.zone='12159034',s.src='https://nap5k.com/tag.min.js'})([document.documentElement, document.body].filter(Boolean).pop().appendChild(document.createElement('script')))</script>
<meta property="og:image" content="https://www.nwesmomroco.com/og-default.jpg">
<meta name="twitter:image" content="https://www.nwesmomroco.com/og-default.jpg">
<meta name="twitter:card" content="summary_large_image">
</head>
<body>
<header><div class="wrap"><a class="logo" href="/">News<span>Morocco</span></a><a class="home" href="/">الرئيسية</a></div></header>
<main class="wrap main">
<h1>أرشيف جميع المقالات</h1>
<p class="intro">الأخبار الجديدة تظهر في الرئيسية، أما المقالات المنشورة فتبقى محفوظة هنا ليسهل الوصول إليها والاطلاع عليها.</p>
<div class="search-box"><input id="articleSearch" type="search" placeholder="ابحث عن عنوان الخبر أو كلمة منه..." aria-label="ابحث في المقالات"></div>
<div class="filters"><button class="active" data-cat="all">الكل</button><button data-cat="politics">السياسة</button><button data-cat="business">الاقتصاد</button><button data-cat="technology">التكنولوجيا</button><button data-cat="sports">الرياضة</button></div>
<section id="articles" class="grid"><div class="status">جاري تحميل أحدث المقالات...</div></section>
</main>
<script>
const labels={politics:'سياسة',policy:'سياسة',business:'اقتصاد',technology:'تكنولوجيا',sports:'رياضة',general:'أخبار المغرب'};
const box=document.getElementById('articles');
const searchInput=document.getElementById('articleSearch');
let all=[],activeCategory='all',searchTerm='';
function esc(s){return String(s||'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
function dateValue(v){if(!v)return 0;const t=Date.parse(v);return Number.isFinite(t)?t:0;}
function articleLink(a){const v=a.local_url||a.url||'';if(!v)return '#';if(/^https?:\/\//i.test(v))return v;return v.startsWith('/')?v:'/'+v;}
function articleKey(a){return articleLink(a).replace(/^https?:\/\/[^/]+/i,'').replace(/\/$/,'');}
function normalize(a){return {...a,category:a.category==='policy'?'politics':(a.category||'general')};}
function render(){
 const q=searchTerm.toLocaleLowerCase();
 const items=all.filter(a=>(activeCategory==='all'||a.category===activeCategory)&&(!q||((a.title||'')+' '+(a.description||'')).toLocaleLowerCase().includes(q)));
 if(!items.length){box.innerHTML='<div class="status">لا توجد مقالات مطابقة لبحثك.</div>';return;}
 box.innerHTML=items.map(a=>`<article class="card">${a.image?'<img src="'+esc(a.image)+'" alt="'+esc(a.title)+'" loading="lazy" onerror="this.style.display=\'none\'">':''}<div class="card-body"><span class="tag">${esc(labels[a.category]||'أخبار المغرب')}</span><h2>${esc(a.title)}</h2><p>${esc(a.description||'')}</p><div class="date">${esc(a.date||'')}</div><a class="read" href="${esc(articleLink(a))}">اقرأ المقال</a></div></article>`).join('');
}
async function getJson(path){const r=await fetch(path+'?v='+Date.now(),{cache:'no-store'});if(!r.ok)throw new Error(path+' '+r.status);return r.json();}
async function load(){
 try{
  const results=await Promise.allSettled([getJson('/articles-index.json'),getJson('/news.json'),getJson('/manual-news.json'),getJson('/priority-news.json')]);
  const archive=results[0].status==='fulfilled'&&Array.isArray(results[0].value)?results[0].value:[];
  const feed=results[1].status==='fulfilled'?(Array.isArray(results[1].value.articles)?results[1].value.articles:[]):[];
  const manual=results[2].status==='fulfilled'?(Array.isArray(results[2].value)?results[2].value:(results[2].value.articles||[])):[];
  const priority=results[3].status==='fulfilled'?(Array.isArray(results[3].value.articles)?results[3].value.articles:[]):[];
  const merged=new Map();
  [...archive,...priority,...feed,...manual].forEach(raw=>{
   if(!raw||!raw.title||!articleLink(raw)||articleLink(raw)==='#')return;
   const a=normalize(raw),key=articleKey(a);
   const prev=merged.get(key);
   if(!prev||dateValue(a.date)>dateValue(prev.date))merged.set(key,{...prev,...a});
   else merged.set(key,{...a,...prev});
  });
  all=[...merged.values()].sort((a,b)=>dateValue(b.date)-dateValue(a.date));
  render();
 }catch(e){console.error('Articles archive loading error',e);box.innerHTML='<div class="status">تعذر تحميل المقالات حالياً. حاول تحديث الصفحة.</div>';}
}
document.querySelectorAll('.filters button').forEach(b=>b.addEventListener('click',()=>{document.querySelectorAll('.filters button').forEach(x=>x.classList.remove('active'));b.classList.add('active');activeCategory=b.dataset.cat;render();}));
searchInput.addEventListener('input',()=>{searchTerm=searchInput.value.trim();render();});
load();

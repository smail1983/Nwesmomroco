const newsContainer = document.getElementById("newsContainer");
const searchInput = document.getElementById("searchInput");
const searchButton = document.getElementById("searchButton");
const sectionTitle = document.getElementById("sectionTitle");

let allNews = [];
let currentCategory = "general";

const categoryLabels = {
  general: "أحدث الأخبار المغربية",
  policy: "أخبار السياسة المغربية",
  business: "أخبار الاقتصاد المغربي",
  technology: "أخبار التكنولوجيا في المغرب",
  sports: "أبرز أخبار الرياضة المغربية"
};

const featuredNews = {
  category: "sports",
  title: "زياش يصنع الحدث في البرازيل.. أكثر من 262 ألف متابع من المغرب لبوتافوغو",
  description: "أكثر من 300 ألف متابع جديد لبوتافوغو خلال الفترة من 7 إلى 30 شتنبر، بينهم أكثر من 262 ألفاً من المغرب، وفق ge.globo.",
  image: "https://s02.video.glbimg.com/x240/14956797.jpg",
  url: "article-ziyech-botafogo-morocco-october-6-2026.html",
  domain: "ge.globo / NewsMorocco",
  date: "Tue, 06 Oct 2026 15:30:00 GMT"
};

function sortByDate(articles) {
  return [...articles].sort((a, b) => new Date(b.date || 0) - new Date(a.date || 0));
}

function normalizeCategory(article) {
  if (!article) return "general";
  if (["sports", "business", "technology", "policy"].includes(article.category)) return article.category;
  const text = `${article.title || ""} ${article.description || ""}`.toLowerCase();
  if (/رياض|كرة|الوداد|الرجاء|المنتخب|كأس|مباراة|لاعب|فيفا|كاف|botafogo|futsal/.test(text)) return "sports";
  if (/اقتصاد|اقتصادي|بنك|استثمار|أسعار|الأسواق|النمو|الدرهم|مالية|ميزانية/.test(text)) return "business";
  if (/تكنولوجيا|تقنية|ذكاء اصطناعي|رقمي|معلوميات|هاتف|برمج|tech|ai /.test(text)) return "technology";
  if (/ملك|الملك|الحكومة|حكومة|وزير|برلمان|انتخابات|حزب|سياسة|سياسي|العثماني|بنكيران|الصحراء|الأمم المتحدة|إسبانيا|مشاورات|الدورة التشريعية/.test(text)) return "policy";
  return "general";
}

function prepareArticles(articles) {
  return articles.map(article => ({ ...article, category: normalizeCategory(article) }));
}

function getNewsImage(article) {
  const image = article.image || "";
  return image.includes("photo-1504711434969-e33886168f5c") ? "" : image;
}

function showLoading(message) {
  if (newsContainer) newsContainer.innerHTML = `<div class="loading">${message}</div>`;
}

function displayNews(articles) {
  if (!newsContainer) return;
  newsContainer.innerHTML = "";
  const valid = articles.filter(a => a && a.title && a.url);
  if (!valid.length) {
    newsContainer.innerHTML = '<div class="empty">لا توجد أخبار متاحة حاليًا في هذا القسم.</div>';
    return;
  }
  valid.forEach((article, index) => {
    const card = document.createElement("article");
    card.className = "news-card";
    const imageUrl = getNewsImage(article);
    if (imageUrl) {
      const img = document.createElement("img");
      img.src = imageUrl;
      img.alt = article.title;
      img.loading = "lazy";
      img.onerror = () => img.remove();
      card.appendChild(img);
    }
    const content = document.createElement("div");
    content.className = "news-content";
    const badge = document.createElement("div");
    badge.className = "news-category";
    badge.textContent = categoryLabels[normalizeCategory(article)] || "أخبار المغرب";
    const h3 = document.createElement("h3");
    h3.textContent = article.title;
    const p = document.createElement("p");
    p.textContent = article.description || ("المصدر: " + (article.domain || ""));
    const a = document.createElement("a");
    a.href = article.url;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    a.textContent = "اقرأ الخبر كاملًا ←";
    content.append(badge, h3, p, a);
    card.append(img, content);
    newsContainer.appendChild(card);
  });
}

async function fetchJsonWithTimeout(url, timeoutMs = 8000) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetch(url + (url.includes("?") ? "&" : "?") + "v=" + Date.now(), {
      cache: "no-store",
      signal: controller.signal
    });
    if (!response.ok) throw new Error("HTTP " + response.status);
    return await response.json();
  } finally {
    clearTimeout(timer);
  }
}

function moveLatestNewsToTop() {
  if (!newsContainer) return;
  const main = document.querySelector("main");
  const title = main?.querySelector(".section-title");
  if (title && title.nextElementSibling !== newsContainer) {
    title.insertAdjacentElement("afterend", newsContainer);
  }
}

function toggleFeaturedSections(category) {
  document.querySelectorAll("main > section:not(#newsContainer)").forEach(section => {
    section.style.display = category === "general" ? "" : "none";
  });
}

function renderCategory(category) {
  currentCategory = category;
  sectionTitle.textContent = categoryLabels[category] || categoryLabels.general;
  toggleFeaturedSections(category);
  const filtered = category === "general"
    ? sortByDate(allNews)
    : sortByDate(allNews.filter(article => normalizeCategory(article) === category));
  displayNews(filtered);
  window.scrollTo({ top: document.querySelector("main")?.offsetTop || 0, behavior: "smooth" });
}

function addPolicyNav() {
  const nav = document.querySelector("nav");
  if (!nav || nav.querySelector('[data-category="policy"]')) return;
  const link = document.createElement("a");
  link.href = "#";
  link.dataset.category = "policy";
  link.textContent = "سياسة";
  nav.insertBefore(link, nav.querySelector('[data-category="business"]') || null);
}

async function loadNews() {
  showLoading("جاري تحميل آخر الأخبار...");
  try {
    let data;
    try {
      data = await fetchJsonWithTimeout("news.json");
    } catch (primaryError) {
      console.warn("news.json failed", primaryError);
      data = { articles: [] };
    }

    const articles = Array.isArray(data.articles) ? data.articles : [];
    let manualArticles = [];
    try {
      const manualData = await fetchJsonWithTimeout("manual-news.json");
      manualArticles = Array.isArray(manualData) ? manualData : (Array.isArray(manualData.articles) ? manualData.articles : []);
    } catch (manualError) {
      console.warn("manual-news.json unavailable", manualError);
    }

    const combined = [...manualArticles, ...articles];
    allNews = prepareArticles([featuredNews, ...combined.filter(a => a && a.url !== featuredNews.url)]);
    renderCategory("general");
  } catch (error) {
    console.error("News loading error:", error);
    allNews = [featuredNews];
    renderCategory("general");
  }
}

function searchNews() {
  if (!searchInput) return;
  const query = searchInput.value.trim().toLowerCase();
  if (!query) {
    renderCategory(currentCategory);
    return;
  }
  sectionTitle.textContent = "نتائج البحث عن: " + searchInput.value.trim();
  toggleFeaturedSections("search");
  const results = allNews.filter(a => {
    const text = `${a.title || ""} ${a.description || ""}`.toLowerCase();
    return text.includes(query) && (currentCategory === "general" || normalizeCategory(a) === currentCategory);
  });
  displayNews(sortByDate(results));
}

function initNewsApp() {
  if (!newsContainer || !sectionTitle) {
    console.error("NewsMorocco: required HTML elements are missing.");
    return;
  }

  addPolicyNav();
  moveLatestNewsToTop();

  document.querySelectorAll("nav a").forEach(link => {
    link.addEventListener("click", e => {
      if (link.dataset.category) {
        e.preventDefault();
        renderCategory(link.dataset.category);
      }
    });
  });

  if (searchButton) searchButton.addEventListener("click", searchNews);
  if (searchInput) searchInput.addEventListener("keydown", e => { if (e.key === "Enter") searchNews(); });

  loadNews();
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", initNewsApp, { once: true });
} else {
  initNewsApp();
}

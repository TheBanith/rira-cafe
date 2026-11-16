/* ==========================================================================
   Rira Café — menu behaviour
   Data-driven rendering, compact editorial list / gallery views, sticky
   navigation with scroll-spy, category index, search, sorting and an item
   modal with in-place browsing.
   ========================================================================== */
(function () {
  "use strict";

  /* ---------------------------------------------------------------- helpers */
  function faNum(n) {
    return Number(n).toLocaleString("fa-IR");
  }

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  /* Persian search normalisation: unify ی/ک, drop diacritics and ZWNJ. */
  function normalize(s) {
    return String(s == null ? "" : s)
      .replace(/[\u064A\u0649]/g, "\u06CC")
      .replace(/\u0643/g, "\u06A9")
      .replace(/[\u200C\u200D\u200E\u200F]/g, "")
      .replace(/[\u064B-\u0652\u0670\u0640]/g, "")
      .replace(/[\u0623\u0625\u0622]/g, "\u0627")
      .replace(/\u0629/g, "\u0647")
      .trim()
      .toLowerCase();
  }

  function debounce(fn, wait) {
    let t;
    return function () {
      const args = arguments;
      clearTimeout(t);
      t = setTimeout(() => fn.apply(null, args), wait);
    };
  }

  /* ------------------------------------------------------------- data index */
  const SECTIONS = MENU_DATA.sections;
  const ITEMS = [];
  const byId = new Map();

  SECTIONS.forEach((sec, si) => {
    sec.categories.forEach((cat, ci) => {
      cat.items.forEach((item, ii) => {
        const entry = Object.assign({}, item, {
          id: si + "-" + ci + "-" + ii,
          si: si,
          ci: ci,
          section: sec,
          category: cat,
          hay: normalize(
            [item.n, item.en, item.d, cat.name, sec.title].join(" ")
          )
        });
        ITEMS.push(entry);
        byId.set(entry.id, entry);
      });
    });
  });

  const TOTAL_ITEMS = ITEMS.length;
  const CATEGORIES = [];
  SECTIONS.forEach((sec, si) => {
    sec.categories.forEach((cat, ci) => {
      CATEGORIES.push({
        id: "cat-" + si + "-" + ci,
        secId: "sec-" + sec.id,
        si: si,
        ci: ci,
        name: cat.name,
        section: sec,
        total: cat.items.filter((it) => it.img).length
      });
    });
  });

  const SECTION_TOTALS = SECTIONS.map((sec) =>
    sec.categories.reduce((sum, cat) => sum + cat.items.length, 0)
  );

  /* ------------------------------------------------------------------ state */
  const VIEW_KEY = "rira.menu.view";
  const VIEW_KEY_LEGACY = "rira.view";

  let query = "";
  let sortMode = "default";
  let featuredOnly = false;
  let view = "list";
  let activeSecId = "";
  let activeCatId = "";
  let viewOrder = [];

  try {
    const saved = localStorage.getItem(VIEW_KEY) || localStorage.getItem(VIEW_KEY_LEGACY);
    if (saved === "grid" || saved === "list") view = saved;
  } catch (e) {}

  /* ------------------------------------------------------------ DOM handles */
  const menuEl = document.getElementById("menu");
  const tabsEl = document.getElementById("tabs");
  const catRow = document.getElementById("catRow");
  const navbar = document.getElementById("navbar");
  const searchInput = document.getElementById("searchInput");
  const searchClear = document.getElementById("searchClear");
  const sortSelect = document.getElementById("sortSelect");
  const viewToggle = document.getElementById("viewToggle");
  const resultLine = document.getElementById("resultLine");
  const indexBtn = document.getElementById("indexBtn");
  const indexPanel = document.getElementById("indexPanel");
  const modal = document.getElementById("modal");
  const modalBody = document.getElementById("modalBody");
  const modalPos = document.getElementById("modalPos");
  const modalPrev = document.getElementById("modalPrev");
  const modalNext = document.getElementById("modalNext");
  const toastEl = document.getElementById("toast");
  const toTop = document.getElementById("toTop");

  /* --------------------------------------------------------------- matching */
  function matches(item) {
    if (featuredOnly && item.s !== 1) return false;
    const q = normalize(query);
    if (!q) return true;
    const terms = q.split(/\s+/).filter(Boolean);
    for (let i = 0; i < terms.length; i++) {
      if (item.hay.indexOf(terms[i]) === -1) return false;
    }
    return true;
  }

  function filterActive() {
    return !!(query.trim() || featuredOnly);
  }

  function sortItems(list) {
    if (sortMode === "asc") {
      return list.slice().sort((a, b) => (a.p || Infinity) - (b.p || Infinity));
    }
    if (sortMode === "desc") {
      return list.slice().sort((a, b) => (b.p || -1) - (a.p || -1));
    }
    return list;
  }

  function itemsFor(si, ci) {
    return sortItems(ITEMS.filter((it) => it.si === si && it.ci === ci && matches(it)));
  }

  /* ------------------------------------------------------------ price/media */
  function priceHTML(p, base) {
    const cls = base || "price";
    if (!p || p <= 0) return '<span class="' + cls + ' is-na">—</span>';
    return '<span class="' + cls + '">' + faNum(p) + "<small>تومان</small></span>";
  }

  function monogramHTML(name) {
    const ch = String(name || "").trim().charAt(0);
    return '<div class="monogram" aria-hidden="true">' + esc(ch) + "</div>";
  }

  function mediaHTML(item, fade) {
    if (item.img) {
      return (
        '<img src="' + esc(item.img) + '" alt="" loading="lazy" decoding="async"' +
        (fade ? ' class="fade-img"' : "") +
        " data-fallback=\"" + esc(String(item.n).charAt(0)) + '">'
      );
    }
    return monogramHTML(item.n);
  }

  /* ------------------------------------------------------------- menu markup */
  function rowHTML(item) {
    const thumb = item.img
      ? '<div class="row-thumb is-photo"><img src="' + esc(item.img) +
        '" alt="" loading="lazy" decoding="async" width="62" height="62" data-fallback="' +
        esc(String(item.n).charAt(0)) + '"></div>'
      : '<div class="row-thumb"><span class="ph" aria-hidden="true">' +
        esc(String(item.n).trim().charAt(0)) + "</span></div>";

    return (
      '<div class="row" data-id="' + item.id + '" role="button" tabindex="0" aria-label="' +
      esc(item.n) + '">' +
      thumb +
      '<div class="row-main">' +
      '<div class="row-top">' +
      '<span class="row-name">' + esc(item.n) + "</span>" +
      (item.s === 1 ? '<span class="row-flag">منتخب</span>' : "") +
      '<span class="row-lead" aria-hidden="true"></span>' +
      priceHTML(item.p, "row-price") +
      "</div>" +
      (item.en ? '<p class="row-en">' + esc(item.en) + "</p>" : "") +
      (item.d ? '<p class="row-desc">' + esc(item.d) + "</p>" : "") +
      "</div></div>"
    );
  }

  function cardHTML(item) {
    return (
      '<article class="card" data-id="' + item.id + '" role="button" tabindex="0" aria-label="' +
      esc(item.n) + '">' +
      '<div class="card-media">' + mediaHTML(item, true) +
      (item.s === 1 ? '<span class="card-badge">منتخب</span>' : "") +
      "</div>" +
      '<div class="card-body">' +
      "<h3>" + esc(item.n) + "</h3>" +
      (item.en ? '<p class="card-en">' + esc(item.en) + "</p>" : "") +
      (item.d ? '<p class="card-desc">' + esc(item.d) + "</p>" : "") +
      '<div class="card-foot">' + priceHTML(item.p, "price") + "</div>" +
      "</div></article>"
    );
  }

  function itemHTML(item) {
    return view === "grid" ? cardHTML(item) : rowHTML(item);
  }

  function itemsHTML(list) {
    if (view === "grid") return '<div class="cards">' + list.map(cardHTML).join("") + "</div>";
    return '<div class="rows">' + list.map(rowHTML).join("") + "</div>";
  }

  /* -------------------------------------------------------- recommendations */
  function findByName(name) {
    const target = normalize(name);
    for (let i = 0; i < ITEMS.length; i++) {
      if (normalize(ITEMS[i].n) === target) return ITEMS[i];
    }
    return null;
  }

  /* -------------------------------------------------------- featured reels */
  const REEL_MS = 5000;
  const REEL_NAMES = ["شیک لوتوس", "منگو شیک", "کیک شکلاتی خیس", "ماشروم برگر", "چیکن استیک", "افوگاتو"];
  const BARISTA_PICKS = ["شیک لوتوس", "دالگونا", "هات لوتوس", "کاپوچینو", "افوگاتو", "چای ماسالا", "هات چاکلت"];
  const CHEF_PICKS = ["چیکن استیک", "ماشروم برگر", "سزار سوخاری", "بیف استراگانف", "فتوچینی بیف آلفردو", "چیکن پستو", "پلد بیف"];
  const PLAY_SVG = '<svg viewBox="0 0 24 24" width="20" height="20" fill="currentColor"><path d="M8 5v14l11-7z"/></svg>';
  const reels = REEL_NAMES.map(findByName).filter(Boolean);

  function reelsHTML() {
    if (!reels.length) return "";
    return (
      '<section class="reels"><div class="reels-head"><h2>پیشنهادهای ویژه</h2>' +
      '<button class="chip" type="button" data-reel="0">پخش</button></div>' +
      '<div class="reel-strip">' +
      reels
        .map(function (it, i) {
          return (
            '<article class="reel-card" data-reel="' + i + '" role="button" tabindex="0">' +
            '<div class="reel-media">' + mediaHTML(it, true) + "</div>" +
            '<div class="reel-shade"></div><span class="reel-play">' + PLAY_SVG + "</span>" +
            '<div class="reel-cap"><h4>' + esc(it.n) + "</h4>" + priceHTML(it.p, "price") + "</div></article>"
          );
        })
        .join("") +
      "</div></section>"
    );
  }

  function promoCardHTML(names, label, extraClass) {
    /* ponytail: a renamed/removed dish silently dropped the whole card once — fall back to any available pick */
    const pick = findByName(names[(new Date().getDay() + 1) % 7]) || names.map(findByName).find(Boolean);
    if (!pick) return "";
    return (
      '<article class="pick-card ' + extraClass + '">' +
      '<div class="pick-photo">' + mediaHTML(pick, true) + "</div>" +
      '<div class="pick-body"><span class="pick-tag">' + label + "</span>" +
      "<h3>" + esc(pick.n) + "</h3>" +
      (pick.en ? '<p class="card-en">' + esc(pick.en) + "</p>" : "") +
      '<div class="card-foot">' + priceHTML(pick.p, "price") +
      '<button class="chip" type="button" data-id="' + esc(pick.id) + '">مشاهده</button></div></div></article>'
    );
  }

  function promosHTML() {
    const html =
      promoCardHTML(BARISTA_PICKS, "پیشنهاد باریستا", "barista") +
      promoCardHTML(CHEF_PICKS, "پیشنهاد سرآشپز", "chef");
    return html ? '<section class="promos">' + html + "</section>" : "";
  }

  /* reel viewer */
  const reelView = document.getElementById("reelView");
  const reelStage = document.getElementById("reelStage");
  const reelProgress = document.getElementById("reelProgress");
  const reelSlide = document.getElementById("reelSlide");
  const reelCap = document.getElementById("reelCap");
  let reelIdx = 0;
  let reelOpen = false;
  let reelRunning = false;
  let reelElapsedBase = 0;
  let reelStartTs = 0;
  let reelRaf = 0;

  function openReel(i) {
    if (!reels.length || !reelView) return;
    reelIdx = ((i % reels.length) + reels.length) % reels.length;
    reelOpen = true;
    reelView.classList.add("open");
    reelView.setAttribute("aria-hidden", "false");
    document.body.style.overflow = "hidden";
    reelProgress.innerHTML = reels
      .map(function () {
        return '<span class="seg"><i></i></span>';
      })
      .join("");
    showReelSlide();
    reelElapsedBase = 0;
    reelStartTs = Date.now();
    reelRunning = true;
    cancelAnimationFrame(reelRaf);
    reelRaf = requestAnimationFrame(reelTick);
  }

  function showReelSlide() {
    const it = reels[reelIdx];
    reelSlide.innerHTML = mediaHTML(it, true);
    reelCap.innerHTML =
      "<h3>" + esc(it.n) + "</h3>" +
      (it.en ? '<p class="reel-en">' + esc(it.en) + "</p>" : "") +
      (it.d ? '<p class="reel-desc">' + esc(it.d) + "</p>" : "") +
      '<div class="reel-buy">' + priceHTML(it.p, "price") +
      '<button class="reel-cta" type="button" data-id="' + esc(it.id) + '">مشاهده در منو</button></div>';
    const segs = reelProgress.children;
    for (let k = 0; k < segs.length; k++) segs[k].firstChild.style.width = k < reelIdx ? "100%" : "0%";
  }

  function reelTick() {
    if (!reelOpen) return;
    const elapsed = reelElapsedBase + (reelRunning ? Date.now() - reelStartTs : 0);
    const p = Math.min(elapsed / REEL_MS, 1);
    const bar = reelProgress.children[reelIdx];
    if (bar) bar.firstChild.style.width = p * 100 + "%";
    if (p >= 1) {
      stepReel(1);
      return;
    }
    reelRaf = requestAnimationFrame(reelTick);
  }

  function stepReel(d) {
    cancelAnimationFrame(reelRaf);
    reelIdx = ((reelIdx + d) % reels.length + reels.length) % reels.length;
    reelElapsedBase = 0;
    reelStartTs = Date.now();
    reelRunning = true;
    showReelSlide();
    reelRaf = requestAnimationFrame(reelTick);
  }

  function pauseReel() {
    if (!reelOpen || !reelRunning) return;
    reelElapsedBase += Date.now() - reelStartTs;
    reelRunning = false;
  }

  function resumeReel() {
    if (!reelOpen || reelRunning) return;
    reelStartTs = Date.now();
    reelRunning = true;
    cancelAnimationFrame(reelRaf);
    reelRaf = requestAnimationFrame(reelTick);
  }

  function closeReel() {
    if (!reelOpen) return;
    reelOpen = false;
    cancelAnimationFrame(reelRaf);
    reelView.classList.remove("open");
    reelView.setAttribute("aria-hidden", "true");
    document.body.style.overflow = "";
  }

  if (reelView) {
    document.addEventListener("click", function (e) {
      const opener = e.target.closest("[data-reel]");
      if (opener) {
        openReel(parseInt(opener.dataset.reel, 10) || 0);
        return;
      }
      const nav = e.target.closest("[data-nav]");
      if (nav && reelOpen) {
        stepReel(parseInt(nav.dataset.nav, 10));
        return;
      }
      if (reelOpen && e.target.closest("#reelView [data-id]")) closeReel();
    });
    document.getElementById("reelClose").addEventListener("click", closeReel);
    reelView.addEventListener("click", function (e) {
      if (e.target === reelView) closeReel();
    });
    reelStage.addEventListener("pointerdown", pauseReel);
    window.addEventListener("pointerup", resumeReel);
    window.addEventListener("pointercancel", resumeReel);
    document.addEventListener("keydown", function (e) {
      if (!reelOpen) return;
      if (e.key === "Escape") closeReel();
      else if (e.key === "ArrowLeft") stepReel(1);
      else if (e.key === "ArrowRight") stepReel(-1);
    });
  }

  function suggestJump(secId, catName) {
    const si = SECTIONS.findIndex(function (s) { return s.id === secId; });
    if (si < 0) return "";
    if (catName) {
      const ci = SECTIONS[si].categories.findIndex(function (c) {
        return c.name.indexOf(catName) !== -1;
      });
      if (ci >= 0)
        return '<button class="chip" type="button" data-jump="cat-' + si + "-" + ci + '">مشاهده</button>';
    }
    return '<button class="chip" type="button" data-jump="sec-' + secId + '" data-si="' + si + '">مشاهده</button>';
  }

  function suggestHTML() {
    const w = window._weatherData;
    if (!w) {
      const h = new Date().getHours();
      let text, target;
      if (h >= 5 && h < 11) {
        text = "صبح بخیر! قهوه صبحگاهی چطوره؟";
        target = "cafe";
      } else if (h >= 11 && h < 17) {
        text = "وقت ناهاره! پیشنهاد ما: رستوران";
        target = "restaurant";
      } else if (h >= 17 && h < 24) {
        text = "عصر بخیر! یه نوشیدنی گرم چطوره؟";
        target = "cafe";
      } else {
        text = "نیمه‌شبه! منوی کافه رو ببین";
        target = "cafe";
      }
      return '<div class="suggest"><span>' + text + "</span>" + suggestJump(target, "") + "</div>";
    }
    let text, icon, linkName, linkSec;
    if (w.code >= 61 && w.code <= 67) {
      icon = "\u{1F327}"; text = "بارونیه! یه چای گرم یا سوپ داغ سفارش بده";
      linkName = "نوشیدنی گرم"; linkSec = "cafe";
    } else if (w.temp >= 35) {
      icon = "\u{1F525}"; text = "خیلی گرمه! شیک یا موهیتو تازه بزن";
      linkName = "نوشیدنی سرد"; linkSec = "cafe";
    } else if (w.temp >= 30) {
      icon = "\u2600\uFE0F"; text = "هوا گرمه! یه نوشیدنی سرد سفارش بده";
      linkName = "نوشیدنی سرد"; linkSec = "cafe";
    } else if (w.temp >= 15) {
      icon = "\u{1F324}"; text = "هوا عالیه! یه وعده کامل تو ری‌را";
      linkName = ""; linkSec = "restaurant";
    } else if (w.temp >= 5) {
      icon = "\u{1F342}"; text = "خنکه! هات چاکلت یا لاته گرم چطوره؟";
      linkName = "نوشیدنی گرم"; linkSec = "cafe";
    } else {
      icon = "\u2744\uFE0F"; text = "خیلی سرده! قهوه داغ یا چای ماسالا";
      linkName = "نوشیدنی گرم"; linkSec = "cafe";
    }
    return (
      '<div class="suggest weather"><span class="weather-icon">' + icon + "</span><span>" + text + "</span>" +
      suggestJump(linkSec, linkName) + "</div>"
    );
  }

  fetch("https://api.open-meteo.com/v1/forecast?latitude=36.64&longitude=52.91&current=temperature_2m,weather_code&timezone=Asia/Tehran")
    .then(function (r) { return r.json(); })
    .then(function (d) {
      if (d.current) {
        window._weatherData = { temp: d.current.temperature_2m, code: d.current.weather_code };
        render();
      }
    })
    .catch(function () {});

  /* --------------------------------------------------------------- rendering */
  function sectionHTML(sec, si, count, catsHTML) {
    return (
      '<section class="sec" id="sec-' + esc(sec.id) + '" data-si="' + si + '">' +
      '<div class="sec-head">' +
      '<span class="sec-idx">' + faNum(si + 1) + "</span>" +
      '<h2 class="sec-title">' + esc(sec.title) + "</h2>" +
      '<span class="sec-count">' + faNum(count) + " آیتم</span>" +
      "</div>" +
      catsHTML.join("") +
      "</section>"
    );
  }

  function categoryHTML(cat, si, ci, list) {
    return (
      '<div class="cat" id="cat-' + si + "-" + ci + '" data-si="' + si + '">' +
      '<div class="cat-head"><h3 class="cat-title">' + esc(cat.name) + "</h3>" +
      '<span class="cat-count">' + faNum(list.length) + "</span></div>" +
      itemsHTML(list) +
      "</div>"
    );
  }

  function renderChips(options) {
    const filtering = filterActive();
    const pool = filtering
      ? CATEGORIES.filter((c) => itemsFor(c.si, c.ci).length > 0)
      : CATEGORIES.filter((c) => c.si === options.si);

    let html =
      '<button class="chip is-gold' + (featuredOnly ? " is-active" : "") +
      '" type="button" data-featured="1" aria-pressed="' + (featuredOnly ? "true" : "false") +
      '">منتخب</button>';

    html += pool
      .map((c) => {
        const active = !filtering && c.id === activeCatId;
        return (
          '<button class="chip' + (active ? " is-active" : "") +
          '" type="button" data-jump="' + c.id + '" data-si="' + c.si + '">' +
          esc(c.name) + "</button>"
        );
      })
      .join("");

    catRow.innerHTML = html;
  }

  function renderTabs() {
    tabsEl.innerHTML = SECTIONS.map(
      (sec, si) =>
        '<button class="tab" type="button" data-jump="sec-' + esc(sec.id) + '" data-si="' + si + '">' +
        esc(sec.title) +
        '<span class="count">' + faNum(SECTION_TOTALS[si]) + "</span></button>"
    ).join("");
  }

  function setActiveTab(secId) {
    const tabs = tabsEl.querySelectorAll(".tab");
    for (let i = 0; i < tabs.length; i++) {
      const on = tabs[i].dataset.jump === secId;
      tabs[i].classList.toggle("is-active", on);
      if (on) tabs[i].setAttribute("aria-current", "true");
      else tabs[i].removeAttribute("aria-current");
    }
  }

  function setActiveChip(catId) {
    const chips = catRow.querySelectorAll(".chip[data-jump]");
    for (let i = 0; i < chips.length; i++) {
      chips[i].classList.toggle("is-active", chips[i].dataset.jump === catId);
    }
  }

  function render() {
    const filtering = filterActive();
    let html = "";
    let total = 0;
    let firstSi = -1;

    SECTIONS.forEach((sec, si) => {
      const cats = [];
      let secCount = 0;

      sec.categories.forEach((cat, ci) => {
        const list = itemsFor(si, ci);
        if (!list.length) return;
        secCount += list.length;
        cats.push(categoryHTML(cat, si, ci, list));
      });

      if (!secCount) return;
      if (firstSi < 0) firstSi = si;
      total += secCount;
      html += sectionHTML(sec, si, secCount, cats);
    });

    if (!total) {
      html =
        '<div class="empty"><strong>چیزی پیدا نشد</strong>' +
        "<p>برای «" + esc(query.trim()) + "» نتیجه‌ای نداریم. املا را بررسی کنید یا جست‌وجو را پاک کنید.</p>" +
        '<button class="chip" type="button" data-reset="1">نمایش کل منو</button></div>';
      menuEl.innerHTML = html;
      catRow.innerHTML = "";
      resultLine.textContent = "";
      viewOrder = [];
      return;
    }

    menuEl.innerHTML = (filtering ? "" : reelsHTML() + promosHTML() + suggestHTML()) + html;

    /* browsing order for the modal stepper — menu items only */
    viewOrder = Array.prototype.map.call(
      menuEl.querySelectorAll(".row[data-id], .card[data-id]"),
      (el) => el.dataset.id
    );

    renderChips({ si: firstSi });

    if (filtering) {
      const label = query.trim()
        ? "«" + query.trim() + "»"
        : "آیتم‌های منتخب";
      resultLine.innerHTML =
        "<b>" + faNum(total) + "</b> آیتم برای " + esc(label) + " پیدا شد";
    } else {
      resultLine.textContent = "";
    }

    observeReveals();
    spy();
    document.documentElement.style.setProperty("--nav-h", navbar.offsetHeight + "px");
  }

  /* ------------------------------------------------------------------- chips */
  function updateChipsForSection(si) {
    if (filterActive()) return;
    renderChips({ si: si });
    setActiveChip(activeCatId);
  }

  /* -------------------------------------------------------------- scroll-spy */
  let secObs = null;
  let catObs = null;

  function spy() {
    if (secObs) secObs.disconnect();
    if (catObs) catObs.disconnect();

    secObs = new IntersectionObserver(
      (entries) => {
        entries.forEach((en) => {
          if (!en.isIntersecting) return;
          const id = en.target.id;
          if (id === activeSecId) return;
          activeSecId = id;
          setActiveTab(id);
          updateChipsForSection(Number(en.target.dataset.si));
        });
      },
      { rootMargin: "-42% 0px -52% 0px", threshold: 0 }
    );
    menuEl.querySelectorAll(".sec").forEach((s) => secObs.observe(s));

    catObs = new IntersectionObserver(
      (entries) => {
        entries.forEach((en) => {
          if (!en.isIntersecting) return;
          activeCatId = en.target.id;
          setActiveChip(activeCatId);
        });
      },
      { rootMargin: "-42% 0px -52% 0px", threshold: 0 }
    );
    menuEl.querySelectorAll(".cat").forEach((c) => catObs.observe(c));
  }

  /* ----------------------------------------------------------- reveal on view */
  const revealObs = new IntersectionObserver(
    (entries) => {
      entries.forEach((en) => {
        if (en.isIntersecting) {
          en.target.classList.add("in");
          revealObs.unobserve(en.target);
        }
      });
    },
    { threshold: 0.05 }
  );

  function observeReveals() {
    menuEl
      .querySelectorAll(".sec:not(.in), .cat:not(.in), .picks:not(.in)")
      .forEach((el) => revealObs.observe(el));
  }

  /* ------------------------------------------------------------------ routing */
  function scrollToId(id, smooth) {
    const el = document.getElementById(id);
    if (!el) return;
    const offset = navbar.offsetHeight + 16;
    const top = el.getBoundingClientRect().top + window.pageYOffset - offset;
    window.scrollTo({ top: top < 0 ? 0 : top, behavior: smooth === false ? "auto" : "smooth" });
  }

  /* ------------------------------------------------------------------ modal */
  let lastFocus = null;
  let modalId = "";

  function modalIndex(id) {
    const i = viewOrder.indexOf(id);
    return i;
  }

  function renderModal(id) {
    const item = byId.get(id);
    if (!item) return;
    modalId = id;

    const idx = modalIndex(id);
    const total = viewOrder.length;

    if (total > 1 && idx > -1) {
      modalPos.textContent = faNum(idx + 1) + " از " + faNum(total);
      modalPrev.disabled = false;
      modalNext.disabled = false;
    } else {
      modalPos.textContent = "";
      modalPrev.disabled = true;
      modalNext.disabled = true;
    }

    const sameCat = ITEMS.filter((it) => it.ci === item.ci && it.si === item.si && it.id !== item.id);
    const pairs = sameCat
      .slice()
      .sort((a, b) => (a.p || Infinity) - (b.p || Infinity))
      .slice(0, 2);

    const pairBlock = pairs.length
      ? '<div class="pair-block"><h4>پیشنهاد همراه</h4>' +
        pairs
          .map(
            (p) =>
              '<button class="pair-row" type="button" data-open="' + p.id + '"><span>' +
              esc(p.n) + "</span>" + priceHTML(p.p, "price") + "</button>"
          )
          .join("") +
        "</div>"
      : "";

    modalBody.innerHTML =
      '<div class="modal-media">' + mediaHTML(item, true) + "</div>" +
      '<div class="modal-body">' +
      "<h3>" + esc(item.n) + "</h3>" +
      (item.en ? '<p class="modal-en">' + esc(item.en) + "</p>" : "") +
      (item.d ? '<p class="modal-desc">' + esc(item.d) + "</p>" : "") +
      pairBlock +
      '<div class="modal-foot">' + priceHTML(item.p, "price") +
      '<button class="modal-share" type="button" data-share="' + item.id + '">' +
      '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/><path d="M8.6 13.5l6.8 4M15.4 6.5l-6.8 4"/></svg>' +
      "اشتراک</button></div></div>";

    const scroll = modalBody;
    scroll.scrollTop = 0;
  }

  function openModal(id) {
    const item = byId.get(id);
    if (!item) return;

    if (!modal.classList.contains("is-open")) {
      lastFocus = document.activeElement;
    }
    renderModal(id);
    modal.classList.add("is-open");
    modal.setAttribute("aria-hidden", "false");
    document.body.classList.add("is-locked");

    const closeBtn = document.getElementById("modalClose");
    if (closeBtn) {
      setTimeout(() => {
        try {
          closeBtn.focus({ preventScroll: true });
        } catch (e) {
          closeBtn.focus();
        }
      }, 30);
    }

    if (history.replaceState) {
      history.replaceState(null, "", location.pathname + location.search + "#i=" + id);
    }
  }

  function closeModal() {
    if (!modal.classList.contains("is-open")) return;
    modal.classList.remove("is-open");
    modal.setAttribute("aria-hidden", "true");
    document.body.classList.remove("is-locked");
    modalId = "";
    if (history.replaceState) {
      history.replaceState(null, "", location.pathname + location.search);
    }
    if (lastFocus && lastFocus.focus) {
      try {
        lastFocus.focus({ preventScroll: true });
      } catch (e) {
        lastFocus.focus();
      }
    }
    lastFocus = null;
  }

  function stepModal(delta) {
    const idx = modalIndex(modalId);
    if (idx < 0 || viewOrder.length < 2) return;
    const next = (idx + delta + viewOrder.length) % viewOrder.length;
    openModal(viewOrder[next]);
  }

  /* --------------------------------------------------------------- toast */
  let toastTimer;
  function showToast(msg) {
    toastEl.textContent = msg;
    toastEl.classList.add("is-show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toastEl.classList.remove("is-show"), 2200);
  }

  /* --------------------------------------------------------------- sharing */
  function fallbackCopy(text, done) {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.top = "-1000px";
    document.body.appendChild(ta);
    ta.select();
    try {
      document.execCommand("copy");
    } catch (e) {}
    document.body.removeChild(ta);
    done();
  }

  function shareItem(id) {
    const item = byId.get(id);
    if (!item) return;
    const url = location.href.split("#")[0] + "#i=" + id;
    const title = "کافه ری‌را";
    if (navigator.share) {
      navigator.share({ title: title, text: item.n, url: url }).catch(function () {});
      return;
    }
    const done = () => showToast("پیوند آیتم کپی شد");
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(url).then(done, () => fallbackCopy(url, done));
    } else {
      fallbackCopy(url, done);
    }
  }

  /* ------------------------------------------------------- index panel (TOC) */
  function buildIndex() {
    indexPanel.innerHTML = SECTIONS.map((sec, si) => {
      const cats = CATEGORIES.filter((c) => c.si === si)
        .map(
          (c) =>
            '<button class="chip" type="button" data-jump="' + c.id + '" data-si="' + c.si + '">' +
            esc(c.name) + "</button>"
        )
        .join("");
      return (
        '<div class="index-sec"><h3>' + esc(sec.title) +
        "<span>" + faNum(SECTION_TOTALS[si]) + " آیتم</span></h3>" +
        '<div class="index-cats">' + cats + "</div></div>"
      );
    }).join("");
  }

  function toggleIndex(open) {
    const next = typeof open === "boolean" ? open : indexPanel.hidden;
    indexPanel.hidden = !next;
    indexBtn.setAttribute("aria-expanded", next ? "true" : "false");
  }

  /* -------------------------------------------------------------- image hooks */
  document.addEventListener(
    "load",
    (e) => {
      const el = e.target;
      if (el && el.tagName === "IMG" && el.classList.contains("fade-img")) {
        el.classList.add("is-loaded");
      }
    },
    true
  );

  document.addEventListener(
    "error",
    (e) => {
      const el = e.target;
      if (!el || el.tagName !== "IMG") return;
      const ch = el.dataset.fallback || "";
      const wrap = el.parentNode;
      if (!wrap) return;
      if (wrap.classList.contains("row-thumb")) {
        wrap.innerHTML = '<span class="ph" aria-hidden="true">' + esc(ch) + "</span>";
      } else if (
        wrap.classList.contains("card-media") ||
        wrap.classList.contains("pick-media") ||
        wrap.classList.contains("pick-hero-media")
      ) {
        wrap.innerHTML = monogramHTML(ch);
      } else {
        el.remove();
      }
    },
    true
  );

  /* ------------------------------------------------------------------ events */
  document.addEventListener("click", (e) => {
    const target = e.target;

    /* in-page anchors scroll with the sticky bar offset */
    const anchor = target.closest('a[href^="#"]');
    if (anchor) {
      const id = anchor.getAttribute("href").slice(1);
      if (id) {
        e.preventDefault();
        scrollToId(id);
        return;
      }
    }

    const reset = target.closest("[data-reset]");
    if (reset) {
      searchInput.value = "";
      query = "";
      featuredOnly = false;
      syncSearchClear();
      render();
      return;
    }

    const featured = target.closest("[data-featured]");
    if (featured) {
      featuredOnly = !featuredOnly;
      render();
      return;
    }

    const jump = target.closest("[data-jump]");
    if (jump) {
      const id = jump.dataset.jump;
      if (id.indexOf("cat-") === 0) activeCatId = id;
      else if (id.indexOf("sec-") === 0) {
        activeCatId = "";
        setActiveTab(id);
        updateChipsForSection(Number(jump.dataset.si));
      }
      scrollToId(id);
      toggleIndex(false);
      return;
    }

    const open = target.closest("[data-open]");
    if (open) {
      openModal(open.dataset.open);
      return;
    }

    const share = target.closest("[data-share]");
    if (share) {
      shareItem(share.dataset.share);
      return;
    }

    const card = target.closest("[data-id]");
    if (card && !target.closest("[data-share]")) {
      openModal(card.dataset.id);
      return;
    }

    if (!target.closest(".index-panel") && !target.closest("#indexBtn")) {
      toggleIndex(false);
    }
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if (modal.classList.contains("is-open")) {
        closeModal();
        return;
      }
      if (!indexPanel.hidden) {
        toggleIndex(false);
        try {
          indexBtn.focus({ preventScroll: true });
        } catch (e) {
          indexBtn.focus();
        }
      }
      return;
    }

    if ((e.key === "Enter" || e.key === " ") && e.target.closest) {
      const card = e.target.closest(".row[data-id], .card[data-id], .pick[data-id], .pick-hero[data-id]");
      if (card) {
        e.preventDefault();
        openModal(card.dataset.id);
        return;
      }
    }

    if (modal.classList.contains("is-open")) {
      if (e.key === "ArrowLeft") {
        stepModal(1);
        return;
      }
      if (e.key === "ArrowRight") {
        stepModal(-1);
        return;
      }
      if (e.key === "Tab") {
        const focusables = modal.querySelectorAll("button, [href], input, select, [tabindex]:not([tabindex='-1'])");
        if (!focusables.length) return;
        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
      return;
    }

    const tag = (document.activeElement && document.activeElement.tagName) || "";
    if ((e.key === "/" || (e.key === "k" && (e.ctrlKey || e.metaKey))) &&
        !/^(INPUT|SELECT|TEXTAREA)$/.test(tag)) {
      e.preventDefault();
      searchInput.focus();
    }
  });

  function syncSearchClear() {
    searchClear.hidden = !searchInput.value;
  }

  searchInput.addEventListener(
    "input",
    debounce(function () {
      query = searchInput.value;
      syncSearchClear();
      render();
    }, 130)
  );

  searchInput.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      searchInput.value = "";
      query = "";
      syncSearchClear();
      render();
    }
  });

  searchClear.addEventListener("click", () => {
    searchInput.value = "";
    query = "";
    syncSearchClear();
    searchInput.focus();
    render();
  });

  sortSelect.addEventListener("change", () => {
    sortMode = sortSelect.value;
    render();
  });

  viewToggle.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-view]");
    if (!btn) return;
    const next = btn.dataset.view;
    if (next === view) return;
    view = next;
    Array.prototype.forEach.call(viewToggle.querySelectorAll("[data-view]"), (b) => {
      const on = b.dataset.view === view;
      b.classList.toggle("is-active", on);
      b.setAttribute("aria-pressed", on ? "true" : "false");
    });
    try {
      localStorage.setItem(VIEW_KEY, view);
    } catch (err) {}
    render();
  });

  indexBtn.addEventListener("click", () => toggleIndex());

  document.getElementById("modalClose").addEventListener("click", closeModal);
  document.getElementById("modalBackdrop").addEventListener("click", closeModal);
  modalPrev.addEventListener("click", () => stepModal(-1));
  modalNext.addEventListener("click", () => stepModal(1));

  const navTop = document.getElementById("navTop");

  window.addEventListener(
    "scroll",
    () => {
      const y = window.pageYOffset;
      toTop.classList.toggle("is-show", y > 700);
      navTop.classList.toggle("is-on", y > 500);
      navbar.classList.toggle("is-stuck", y > 12);
    },
    { passive: true }
  );

  function backToTop() {
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  toTop.addEventListener("click", backToTop);
  navTop.addEventListener("click", backToTop);

  let resizeTimer;
  window.addEventListener("resize", () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => {
      document.documentElement.style.setProperty("--nav-h", navbar.offsetHeight + "px");
    }, 120);
  });

  /* ------------------------------------------------------------------- start */
  Array.prototype.forEach.call(viewToggle.querySelectorAll("[data-view]"), (b) => {
    const on = b.dataset.view === view;
    b.classList.toggle("is-active", on);
    b.setAttribute("aria-pressed", on ? "true" : "false");
  });

  renderTabs();
  buildIndex();
  render();
  syncSearchClear();

  (function deepLink() {
    const m = location.hash.match(/^#i=([\d-]+)$/);
    if (m && byId.has(m[1])) openModal(m[1]);
  })();

  /* veil ------------------------------------------------------------------- */
  const veil = document.getElementById("veil");
  let veilGone = false;
  function hideVeil() {
    if (veilGone || !veil) return;
    veilGone = true;
    veil.classList.add("done");
    setTimeout(() => veil.remove(), 700);
  }
  window.addEventListener("load", () => setTimeout(hideVeil, 700));
  setTimeout(hideVeil, 2400);
  if (veil) veil.addEventListener("click", hideVeil);
})();

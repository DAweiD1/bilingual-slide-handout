/* ==========================================================================
   bilingual-slide-handout · 交互版 HTML 讲义 前端行为
   目录联动 / 全文搜索 / 三种阅读模式 / 术语抽屉 / 原文灯箱 / 阅读进度
   无框架、无外部请求；所有状态存 localStorage，出错自动降级。
   ========================================================================== */
(function () {
  "use strict";

  var D = window.__DOC__ || { pages: [], glossary: [] };
  var PAGE_N = D.pages.length;
  var root = document.documentElement;
  var docId = D.docId || "doc";
  var K = "bsh:" + docId + ":";

  function $(s, r) { return (r || document).querySelector(s); }
  function $$(s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); }
  function el(tag, cls, txt) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (txt != null) n.textContent = txt;
    return n;
  }
  var store = {
    get: function (k, dflt) {
      try { var v = localStorage.getItem(K + k); return v == null ? dflt : JSON.parse(v); }
      catch (e) { return dflt; }
    },
    set: function (k, v) {
      try { localStorage.setItem(K + k, JSON.stringify(v)); } catch (e) {}
    },
  };

  /* ------------------------------------------------------------------ 状态 */
  var state = {
    mode: root.getAttribute("data-mode") || "compare",
    fs: parseInt(getComputedStyle(root).getPropertyValue("--fs"), 10) || 17,
    current: 1,
    visited: {},
  };
  var FS_MIN = 15, FS_MAX = 21;

  (function initVisited() {
    var list = store.get("visited", []);
    (Array.isArray(list) ? list : []).forEach(function (n) { state.visited[n] = 1; });
  })();

  function saveVisited() {
    store.set("visited", Object.keys(state.visited).map(Number).sort(function (a, b) { return a - b; }));
  }

  /* ------------------------------------------------------------- 主题 / 字号 */
  var themeBtn = $("#btn-theme");
  function resolvedTheme() {
    var t = root.getAttribute("data-theme");
    return t === "dark" ? "dark" : "light";
  }
  function setTheme(t) {
    root.setAttribute("data-theme", t);
    if (themeBtn) themeBtn.setAttribute("aria-label", t === "dark" ? "切换为浅色" : "切换为深色");
    saveUi();
  }
  function saveUi() {
    store.set("ui", {
      theme: root.getAttribute("data-theme"),
      mode: state.mode,
      fs: state.fs,
    });
  }
  if (!root.getAttribute("data-theme") || root.getAttribute("data-theme") === "auto") {
    setTheme(window.matchMedia && matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
  } else {
    setTheme(root.getAttribute("data-theme"));
  }
  if (themeBtn) themeBtn.addEventListener("click", function () {
    setTheme(resolvedTheme() === "dark" ? "light" : "dark");
  });

  function applyFs(n) {
    state.fs = Math.min(FS_MAX, Math.max(FS_MIN, n));
    root.style.setProperty("--fs", state.fs + "px");
    if (window.markScrollableTables) window.markScrollableTables();
    var lo = $("#fs-minus"), hi = $("#fs-plus");
    if (lo) lo.disabled = state.fs <= FS_MIN;
    if (hi) hi.disabled = state.fs >= FS_MAX;
    saveUi();
  }
  var fsMinus = $("#fs-minus"), fsPlus = $("#fs-plus");
  if (fsMinus) fsMinus.addEventListener("click", function () { applyFs(state.fs - 1); });
  if (fsPlus) fsPlus.addEventListener("click", function () { applyFs(state.fs + 1); });
  applyFs(state.fs);

  /* --------------------------------------------------------------- 阅读模式 */
  function applyMode(m) {
    state.mode = m;
    root.setAttribute("data-mode", m);
    $$(".seg button").forEach(function (b) {
      var on = b.getAttribute("data-mode") === m;
      b.classList.toggle("on", on);
      b.setAttribute("aria-pressed", on ? "true" : "false");
    });
    saveUi();
  }
  $$(".seg button").forEach(function (b) {
    b.addEventListener("click", function () { applyMode(b.getAttribute("data-mode")); });
  });
  applyMode(state.mode || "compare");

  /* --------------------------------------------------------------- 自测展开 */
  $$(".reveal").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var ex = btn.closest(".ex");
      if (!ex) return;
      var open = ex.classList.toggle("open");
      btn.textContent = open ? "收起讲解" : "显示讲解";
      btn.setAttribute("aria-expanded", open ? "true" : "false");
    });
  });

  /* ----------------------------------------------------------- 目录 / 翻页 */
  var tocLinks = {};
  $$(".toc a").forEach(function (a) {
    var m = /^#p(\d+)$/.exec(a.getAttribute("href") || "");
    if (m) tocLinks[m[1]] = a;
    a.addEventListener("click", function () {
      if (window.innerWidth <= 960) closeSidebar();
    });
  });

  function pageEl(n) { return document.getElementById("p" + n); }

  function goToPage(n, opts) {
    opts = opts || {};
    n = Math.min(PAGE_N, Math.max(1, n));
    var target = pageEl(n);
    if (!target) return;
    // 远跳、显式指定时直接落位：CSS 的 scroll-behavior:smooth 会让 scrollIntoView
    // 在长距离上动画很久，跨章跳转因此改为瞬时。
    var instant = opts.instant || opts.smooth === false || Math.abs(n - state.current) > 2;
    if (instant) {
      var htmlEl = document.documentElement;
      var prev = htmlEl.style.scrollBehavior;
      htmlEl.style.scrollBehavior = "auto";
      var y = target.getBoundingClientRect().top + window.pageYOffset - topbarOffset();
      window.scrollTo(0, Math.max(0, y));
      htmlEl.style.scrollBehavior = prev;
      setCurrent(n);
      updateScrollUi();
    } else {
      target.scrollIntoView({ behavior: "smooth", block: opts.center ? "center" : "start" });
    }
    if (location.hash !== "#p" + n) {
      if (history.pushState) history.pushState(null, "", "#p" + n);
      else location.hash = "p" + n;
    }
  }

  function topbarOffset() {
    var tb = $(".topbar");
    return tb ? tb.getBoundingClientRect().height + 8 : 64;
  }

  function setCurrent(n) {
    if (state.current === n) return;
    state.current = n;
    var pager = $("#pager-pos");
    if (pager) pager.textContent = n + " / " + PAGE_N;
    var prev = $("#prev-page"), next = $("#next-page");
    if (prev) prev.disabled = n <= 1;
    if (next) next.disabled = n >= PAGE_N;
    Object.keys(tocLinks).forEach(function (k) {
      tocLinks[k].classList.toggle("active", Number(k) === n);
    });
    markVisited(n);
    keepActiveTocVisible(n);
  }

  function keepActiveTocVisible(n) {
    var a = tocLinks[n], sb = $(".sidebar");
    if (!a || !sb || window.innerWidth <= 960) return;
    var ar = a.getBoundingClientRect(), sr = sb.getBoundingClientRect();
    if (ar.top < sr.top + 12 || ar.bottom > sr.bottom - 12) {
      sb.scrollTop += (ar.top - sr.top) - sb.clientHeight / 2 + ar.height / 2;
    }
  }

  function markVisited(n) {
    if (state.visited[n]) return;
    state.visited[n] = 1;
    saveVisited();
    var a = tocLinks[n];
    if (a) a.classList.add("read");
    renderReadProgress();
  }

  function renderReadProgress() {
    var count = Object.keys(state.visited).length;
    var cnt = $("#read-count");
    if (cnt) cnt.textContent = "已读 " + count;
    var bar = $("#read-bar");
    if (bar) bar.style.width = (PAGE_N ? (count / PAGE_N) * 100 : 0) + "%";
  }

  function updateScrollUi() {
    var doc = document.documentElement;
    var max = doc.scrollHeight - window.innerHeight;
    var pct = max > 0 ? Math.min(1, window.pageYOffset / max) : 0;
    var fill = $("#readbar-fill");
    if (fill) fill.style.width = (pct * 100).toFixed(2) + "%";

    var line = topbarOffset() + 24;
    var cur = 1;
    for (var i = 0; i < PAGE_N; i++) {
      var elp = pageEl(i + 1);
      if (!elp) continue;
      if (elp.getBoundingClientRect().top <= line) cur = i + 1;
      else break;
    }
    setCurrent(cur);
  }

  var ticking = false;
  window.addEventListener("scroll", function () {
    if (ticking) return;
    ticking = true;
    window.requestAnimationFrame(function () { ticking = false; updateScrollUi(); });
  }, { passive: true });
  window.addEventListener("resize", function () { updateScrollUi(); });

  var prevBtn = $("#prev-page"), nextBtn = $("#next-page");
  if (prevBtn) prevBtn.addEventListener("click", function () { goToPage(state.current - 1); });
  if (nextBtn) nextBtn.addEventListener("click", function () { goToPage(state.current + 1); });
  var brand = $(".brand");
  if (brand) brand.addEventListener("click", function (e) {
    e.preventDefault();
    window.scrollTo({ top: 0, behavior: "smooth" });
  });
  var reset = $("#btn-reset");
  if (reset) reset.addEventListener("click", function () {
    state.visited = {};
    saveVisited();
    Object.keys(tocLinks).forEach(function (k) { tocLinks[k].classList.remove("read"); });
    Object.keys(tocLinks).forEach(function (k) { tocLinks[k].blur(); });
    renderReadProgress();
  });
  renderReadProgress();
  // 恢复已读标记
  Object.keys(state.visited).forEach(function (n) {
    if (tocLinks[n]) tocLinks[n].classList.add("read");
  });

  /* ------------------------------------------------------------------ 搜索 */
  var input = $("#q"), pop = $("#search-pop"), wrap = $("#search-wrap");
  var searchItems = null, searchActive = -1;

  function norm(s) { return (s || "").toLowerCase(); }

  function buildIndex() {
    return D.pages.map(function (p) {
      return { n: p.n, title: p.title, text: p.text || "", lower: norm(p.text || "") };
    });
  }

  function snippet(text, q) {
    var i = norm(text).indexOf(norm(q));
    if (i < 0) return text.slice(0, 64);
    var start = Math.max(0, i - 26), end = Math.min(text.length, i + q.length + 46);
    var s = (start > 0 ? "…" : "") + text.slice(start, end) + (end < text.length ? "…" : "");
    return s;
  }

  function renderSearch(q) {
    if (!searchItems) searchItems = buildIndex();
    pop.innerHTML = "";
    if (!q) { pop.hidden = true; return; }
    var ql = norm(q);
    var hits = searchItems
      .map(function (it) {
        var idx = it.lower.indexOf(ql);
        if (idx < 0) return null;
        var count = it.lower.split(ql).length - 1;
        return { n: it.n, title: it.title, text: it.text, idx: idx, count: count };
      })
      .filter(Boolean)
      .sort(function (a, b) { return b.count - a.count || a.n - b.n; })
      .slice(0, 8);

    if (!hits.length) {
      var empty = el("div", "search-empty");
      empty.innerHTML = "没有找到 <mark>" + escapeHtml(q) + "</mark>，试试「无套利」「回购」「互换」等关键词。";
      pop.appendChild(empty);
      pop.hidden = false;
      searchActive = -1;
      return;
    }
    hits.forEach(function (h, i) {
      var b = el("button", "sr");
      b.type = "button";
      b.setAttribute("data-n", h.n);
      b.setAttribute("role", "option");
      if (i === 0) { b.classList.add("on"); searchActive = 0; }
      var n = el("span", "sr-n", "P" + h.n);
      var t = el("span", "sr-t", h.title);
      var c = el("span", "sr-c", h.count + " 处");
      var s = el("span", "sr-s");
      s.innerHTML = highlightHtml(snippet(h.text, q), q);
      b.appendChild(n); b.appendChild(t); b.appendChild(c); b.appendChild(s);
      b.addEventListener("click", function () { choose(h.n, q); });
      pop.appendChild(b);
    });
    pop.hidden = false;
  }

  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function highlightHtml(text, q) {
    var safe = escapeHtml(text), sq = escapeHtml(q);
    var re = new RegExp(sq.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "ig");
    return safe.replace(re, function (m) { return "<mark>" + m + "</mark>"; });
  }

  function choose(n, q) {
    pop.hidden = true;
    input.blur();
    if (state.mode === "self") {
      var pg = pageEl(n);
      if (pg) $$(".ex", pg).forEach(function (ex) {
        ex.classList.add("open");
        var rv = $(".reveal", ex);
        if (rv) { rv.textContent = "收起讲解"; rv.setAttribute("aria-expanded", "true"); }
      });
    }
    goToPage(n, { smooth: true });
    if (q) markHits(n, q);
  }

  function markHits(n, q) {
    clearHits();
    var page = pageEl(n);
    if (!page) return;
    var rootEl = $(".reading", page) || page;
    var walker = document.createTreeWalker(rootEl, NodeFilter.SHOW_TEXT, {
      acceptNode: function (node) {
        if (!node.nodeValue || !node.nodeValue.trim()) return NodeFilter.FILTER_REJECT;
        var p = node.parentElement;
        if (!p || p.closest("script,style")) return NodeFilter.FILTER_REJECT;
        return norm(node.nodeValue).indexOf(norm(q)) >= 0 ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT;
      },
    });
    var nodes = [], node, cap = 120;
    while ((node = walker.nextNode()) && nodes.length < cap) nodes.push(node);
    nodes.forEach(function (tn) { markNode(tn, q); });
    var first = $("mark.hit", rootEl);
    if (first) {
      setTimeout(function () {
        first.scrollIntoView({ behavior: "smooth", block: "center" });
      }, 260);
    }
  }

  function markNode(node, q) {
    var text = node.nodeValue, low = norm(text), ql = norm(q);
    var i = 0, last = 0, frag = document.createDocumentFragment(), hit = false;
    while ((i = low.indexOf(ql, i)) >= 0) {
      hit = true;
      if (i > last) frag.appendChild(document.createTextNode(text.slice(last, i)));
      var m = document.createElement("mark");
      m.className = "hit";
      m.textContent = text.slice(i, i + ql.length);
      frag.appendChild(m);
      i += ql.length; last = i;
    }
    if (!hit) return;
    if (last < text.length) frag.appendChild(document.createTextNode(text.slice(last)));
    node.parentNode.replaceChild(frag, node);
  }

  function clearHits() {
    $$("mark.hit").forEach(function (m) {
      var t = document.createTextNode(m.textContent);
      if (m.parentNode) m.parentNode.replaceChild(t, m);
    });
  }

  if (input && pop) {
    var timer = null;
    input.addEventListener("input", function () {
      clearTimeout(timer);
      timer = setTimeout(function () { renderSearch(input.value.trim()); }, 90);
    });
    input.addEventListener("focus", function () {
      if (input.value.trim()) renderSearch(input.value.trim());
    });
    input.addEventListener("keydown", function (e) {
      var items = $$(".sr", pop);
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        if (!items.length) return;
        e.preventDefault();
        searchActive = e.key === "ArrowDown"
          ? Math.min(items.length - 1, searchActive + 1)
          : Math.max(0, searchActive - 1);
        items.forEach(function (b, i) { b.classList.toggle("on", i === searchActive); });
        items[searchActive].scrollIntoView({ block: "nearest" });
      } else if (e.key === "Enter") {
        if (!items.length) return;
        e.preventDefault();
        var pick = items[Math.max(0, searchActive)] || items[0];
        choose(Number(pick.getAttribute("data-n")), input.value.trim());
      } else if (e.key === "Escape") {
        pop.hidden = true;
        input.blur();
      }
    });
    document.addEventListener("click", function (e) {
      if (!wrap.contains(e.target)) pop.hidden = true;
    });
  }

  /* ------------------------------------------------------------- 进度条联动 */
  window.addEventListener("popstate", function () {
    var m = /^#p(\d+)$/.exec(location.hash || "");
    if (m) goToPage(Math.min(PAGE_N, Math.max(1, Number(m[1]))), { instant: true });
  });

  // 页面加载时定位 hash
  (function initHash() {
    var m = /^#p(\d+)$/.exec(location.hash || "");
    if (m) {
      var n = Math.min(PAGE_N, Math.max(1, Number(m[1])));
      setTimeout(function () {
        goToPage(n, { instant: true, smooth: false });
        updateScrollUi();
      }, 60);
    }
  })();

  /* ------------------------------------------------------------- 术语抽屉 */
  var drawer = $("#drawer"), scrim = $("#scrim"), keysModal = $("#keys");
  var lastFocus = null;

  function lockScroll(lock) {
    document.documentElement.style.overflow = lock ? "hidden" : "";
  }

  function overlayOpen(node, onScrim) {
    lastFocus = document.activeElement;
    node.hidden = false;
    scrim.hidden = false;
    scrim._close = onScrim;
    lockScroll(true);
    var btn = $("[data-close], .ibtn", node);
    if (btn) btn.focus({ preventScroll: true });
  }
  function overlayClose(node) {
    if (!node || node.hidden) return;
    node.hidden = true;
    scrim.hidden = true;
    scrim._close = null;
    lockScroll(false);
    if (lastFocus && lastFocus.focus) lastFocus.focus({ preventScroll: true });
    lastFocus = null;
  }
  if (scrim) scrim.addEventListener("click", function () {
    var f = scrim._close;
    if (f) f();
    else {
      scrim.hidden = true;
      lockScroll(false);
    }
  });
  $$("[data-close]").forEach(function (b) {
    b.addEventListener("click", function () {
      var host = b.closest(".drawer, .modal");
      if (host === keysModal) closeKeys(); else overlayClose(host);
    });
  });

  function openGlossary(id) {
    if (!drawer) return;
    overlayOpen(drawer, closeGlossary);
    if (id) {
      var item = document.getElementById("g-" + id);
      var body = $(".drawer-body", drawer);
      if (item && body) {
        setTimeout(function () {
          var top = item.getBoundingClientRect().top - body.getBoundingClientRect().top
                    + body.scrollTop - 18;
          body.scrollTo({ top: Math.max(0, top), behavior: "smooth" });
          item.classList.add("flash");
          setTimeout(function () { item.classList.remove("flash"); }, 2300);
        }, 70);
      }
    }
  }
  function closeGlossary() { overlayClose(drawer); }

  var gBtn = $("#btn-glossary");
  if (gBtn) gBtn.addEventListener("click", function () { openGlossary(null); });
  $$(".term").forEach(function (b) {
    b.addEventListener("click", function (e) {
      e.preventDefault();
      openGlossary(b.getAttribute("data-g"));
    });
  });

  /* ------------------------------------------------------------ 快捷键弹层 */
  function openKeys() { if (keysModal) overlayOpen(keysModal, closeKeys); }
  function closeKeys() { overlayClose(keysModal); }
  var kBtn = $("#btn-keys");
  if (kBtn) kBtn.addEventListener("click", openKeys);

  /* ---------------------------------------------------------- 移动端目录 */
  var tocBtn = $("#btn-toc");
  function openSidebar() {
    root.classList.add("sidebar-open");
    if (tocBtn) tocBtn.setAttribute("aria-expanded", "true");
    if (scrim) { scrim.hidden = false; scrim._close = closeSidebar; }
    lockScroll(true);
  }
  function closeSidebar() {
    root.classList.remove("sidebar-open");
    if (tocBtn) tocBtn.setAttribute("aria-expanded", "false");
    if (scrim && scrim._close === closeSidebar) { scrim.hidden = true; scrim._close = null; }
    lockScroll(false);
  }
  if (tocBtn) tocBtn.addEventListener("click", function () {
    if (root.classList.contains("sidebar-open")) closeSidebar(); else openSidebar();
  });

  /* ---------------------------------------------------------------- 灯箱 */
  var lb = $("#lightbox"), lbImg = $("#lb-img"), lbCap = $("#lb-cap"), lbStage = $("#lb-stage");
  var plates = $$(".plate-img");
  var lbIndex = 0, lbZoom = 1;

  function lbShow(i) {
    if (!plates.length) return;
    lbIndex = (i + plates.length) % plates.length;
    var img = plates[lbIndex];
    var n = img.getAttribute("data-n") || "";
    var t = img.getAttribute("data-title") || "";
    lbImg.src = img.src;
    lbImg.alt = img.alt || "";
    lbCap.textContent = "P" + n + (t ? " · " + t : "");
    lbZoom = 1;
    applyZoom();
    $(".lb-stage").scrollTop = 0;
  }
  function applyZoom() {
    if (!lbImg) return;
    if (lbZoom <= 1) {
      lbImg.style.width = "";
      lbImg.style.maxWidth = "100%";
      lbImg.style.maxHeight = "calc(100dvh - 4.4rem)";
    } else {
      lbImg.style.width = Math.round(lbZoom * 100) + "%";
      lbImg.style.maxWidth = "none";
      lbImg.style.maxHeight = "none";
    }
  }
  function openLightbox(i) {
    if (!lb) return;
    lastFocus = document.activeElement;
    lb.hidden = false;
    lbShow(i);
    lockScroll(true);
    var c = $("#lb-close");
    if (c) c.focus({ preventScroll: true });
  }
  function closeLightbox() {
    if (!lb || lb.hidden) return;
    lb.hidden = true;
    lbImg.src = "";
    lockScroll(false);
    if (lastFocus && lastFocus.focus) lastFocus.focus({ preventScroll: true });
  }
  plates.forEach(function (img, i) {
    img.addEventListener("click", function () { openLightbox(i); });
    var fig = img.closest(".plate");
    var zbtn = fig ? $(".plate-zoom", fig) : null;
    if (zbtn) zbtn.addEventListener("click", function (e) { e.stopPropagation(); openLightbox(i); });
  });
  if (lb) {
    $("#lb-close").addEventListener("click", closeLightbox);
    $("#lb-prev").addEventListener("click", function () { lbShow(lbIndex - 1); });
    $("#lb-next").addEventListener("click", function () { lbShow(lbIndex + 1); });
    $("#lb-zoom-in").addEventListener("click", function () { lbZoom = Math.min(4, lbZoom * 1.5); applyZoom(); });
    $("#lb-zoom-out").addEventListener("click", function () { lbZoom = Math.max(1, lbZoom / 1.5); applyZoom(); });
    $("#lb-zoom-fit").addEventListener("click", function () { lbZoom = 1; applyZoom(); });
    $("#lb-download").addEventListener("click", function () {
      var a = document.createElement("a");
      a.href = lbImg.src;
      a.download = "FINA5XXX_P" + (plates[lbIndex].getAttribute("data-n") || "") + ".webp";
      document.body.appendChild(a); a.click(); a.remove();
    });
    lb.addEventListener("click", function (e) {
      if (e.target === lb || e.target === lbStage) closeLightbox();
    });
    // 放大后拖动平移
    var drag = null;
    lbImg.addEventListener("mousedown", function (e) {
      if (lbZoom <= 1) return;
      e.preventDefault();
      drag = { x: e.clientX, y: e.clientY, l: lbStage.scrollLeft, t: lbStage.scrollTop };
      lbImg.style.cursor = "grabbing";
    });
    window.addEventListener("mousemove", function (e) {
      if (!drag) return;
      lbStage.scrollLeft = drag.l - (e.clientX - drag.x);
      lbStage.scrollTop = drag.t - (e.clientY - drag.y);
    });
    window.addEventListener("mouseup", function () {
      if (drag) { drag = null; lbImg.style.cursor = "grab"; }
    });
  }

  /* --------------------------------------------------------------- 快捷键 */
  document.addEventListener("keydown", function (e) {
    var t = e.target;
    var typing = t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.isContentEditable);
    if (e.key === "Escape") {
      if (lb && !lb.hidden) { closeLightbox(); return; }
      if (keysModal && !keysModal.hidden) { closeKeys(); return; }
      if (drawer && !drawer.hidden) { closeGlossary(); return; }
      if (root.classList.contains("sidebar-open")) closeSidebar();
      if (pop) pop.hidden = true;
      if (typing && input) input.blur();
      return;
    }
    if (typing) return;
    if (e.metaKey || e.ctrlKey || e.altKey) return;

    if (e.key === "/") {
      e.preventDefault();
      if (input) input.focus();
      return;
    }
    if (lb && !lb.hidden) {
      if (e.key === "ArrowLeft") { e.preventDefault(); lbShow(lbIndex - 1); }
      if (e.key === "ArrowRight") { e.preventDefault(); lbShow(lbIndex + 1); }
      return;
    }
    if (e.key === "ArrowLeft") { e.preventDefault(); goToPage(state.current - 1); }
    else if (e.key === "ArrowRight") { e.preventDefault(); goToPage(state.current + 1); }
    else if (e.key === "m" || e.key === "M") {
      var order = ["compare", "read", "self"];
      applyMode(order[(order.indexOf(state.mode) + 1) % order.length]);
    } else if (e.key === "d" || e.key === "D") {
      setTheme(resolvedTheme() === "dark" ? "light" : "dark");
    } else if (e.key === "g" || e.key === "G") {
      if (drawer && drawer.hidden) openGlossary(null); else closeGlossary();
    } else if (e.key === "?") {
      e.preventDefault();
      if (keysModal && keysModal.hidden) openKeys(); else closeKeys();
    }
  });

  function markScrollableTables() {
    $$(".tbl-box").forEach(function (box) {
      var w = box.querySelector(".tbl-wrap");
      if (w) box.classList.toggle("scrollable", w.scrollWidth - w.clientWidth > 6);
    });
  }
  markScrollableTables();
  window.addEventListener("resize", markScrollableTables);

  var printBtn = $("#btn-print");
  if (printBtn) printBtn.addEventListener("click", function () { window.print(); });

  /* ---------------------------------------------------------------- 收尾 */
  function syncTopbar() {
    var tb = $(".topbar");
    if (tb) root.style.setProperty("--topbar", tb.getBoundingClientRect().height + "px");
  }
  syncTopbar();
  window.addEventListener("resize", syncTopbar);
  window.addEventListener("load", syncTopbar);
  updateScrollUi();
  // 供自动化测试 / 调试
  window.markScrollableTables = markScrollableTables;
  window.__BSH__ = {
    goToPage: goToPage,
    openGlossary: openGlossary,
    openLightbox: openLightbox,
    state: state,
    version: "1.0",
  };
})();
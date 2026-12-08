/* NIGHTGLASS - dark-web & threat-actor index
   Vanilla JS, no dependencies. */
(() => {
  "use strict";

  const PAGE_SIZE = 48;
  const THEME_KEY = "nightglass-theme";

  const $ = (sel, root = document) => root.querySelector(sel);
  const els = {
    q: $("#q"),
    status: $("#status"),
    sort: $("#sort"),
    categories: $("#categories"),
    grid: $("#grid"),
    skeleton: $("#skeleton"),
    empty: $("#empty"),
    loadMore: $("#load-more"),
    sentinel: $("#sentinel"),
    resultTitle: $("#result-title"),
    resultCount: $("#result-count"),
    updated: $("#updated"),
    statTotal: $("#stat-total"),
    statCats: $("#stat-cats"),
    statOnline: $("#stat-online"),
    statChecked: $("#stat-checked"),
    theme: $("#theme-toggle"),
    clear: $("#clear-filters"),
    toast: $("#toast"),
  };

  const state = {
    links: [],
    categories: [],
    catMap: new Map(),
    filtered: [],
    shown: 0,
    q: "",
    category: "all",
    status: "all",
    sort: "default",
    ready: false,
  };

  const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));

  const hostOf = (url) => {
    try { return new URL(url).hostname.replace(/^www\./, ""); }
    catch { return url; }
  };

  const shortDate = (iso) => {
    if (!iso) return "-";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return "-";
    return d.toLocaleDateString(undefined, { month: "short", day: "numeric" });
  };

  /* ----------------------------------------------------------------- theme */
  function setTheme(theme) {
    document.documentElement.dataset.theme = theme;
    try { localStorage.setItem(THEME_KEY, theme); } catch { /* ignore */ }
  }

  function initTheme() {
    let saved = null;
    try { saved = localStorage.getItem(THEME_KEY); } catch { /* ignore */ }
    const prefersDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
    setTheme(saved || (prefersDark ? "dark" : "light"));
  }

  /* ----------------------------------------------------------------- toast */
  let toastTimer = null;
  function toast(message) {
    els.toast.textContent = message;
    els.toast.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => els.toast.classList.remove("show"), 1900);
  }

  /* ----------------------------------------------------------------- stats */
  function countUp(el, target) {
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduce || target === 0) { el.textContent = target; return; }
    const started = performance.now();
    const duration = 700;
    const step = (now) => {
      const t = Math.min(1, (now - started) / duration);
      const eased = 1 - Math.pow(1 - t, 3);
      el.textContent = Math.round(target * eased).toLocaleString();
      if (t < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  function renderStats() {
    const online = state.links.filter((l) => l.status === "online").length;
    const checked = state.links
      .map((l) => l.checked_at)
      .filter(Boolean)
      .sort()
      .pop();
    countUp(els.statTotal, state.links.length);
    countUp(els.statCats, state.categories.length);
    countUp(els.statOnline, online);
    els.statChecked.textContent = shortDate(checked || state.generatedAt);
    els.updated.textContent = shortDate(state.generatedAt);
  }

  /* ----------------------------------------------------------------- chips */
  function renderChips() {
    const all = `<button type="button" class="chip" data-cat="all" aria-pressed="${state.category === "all"}"
      style="--accent: var(--brass)">All sources <span class="n">${state.links.length}</span></button>`;
    const rest = state.categories.map((cat) => `
      <button type="button" class="chip" data-cat="${esc(cat.id)}" aria-pressed="${state.category === cat.id}"
        style="--accent: ${esc(cat.color)}">${esc(cat.name)} <span class="n">${cat.count}</span></button>`).join("");
    els.categories.innerHTML = all + rest;
  }

  /* ----------------------------------------------------------------- cards */
  function card(link, index) {
    const cat = state.catMap.get(link.category) || { name: link.category, color: "#a8781f" };
    const host = hostOf(link.url);
    const article = document.createElement("article");
    article.className = "card";
    article.style.setProperty("--accent", cat.color);
    article.style.setProperty("--i", Math.min(index, 11));
    const network = link.network && link.network !== "clearnet"
      ? `<span class="net-tag">${esc(link.network)}</span>` : "";
    const desc = link.description
      ? `<p class="card-desc">${esc(link.description)}</p>` : "";
    article.innerHTML = `
      <div class="card-top">
        <span class="cat-tag">${esc(cat.name)}</span>
        <span class="status status-${esc(link.status)}">${esc(link.status)}</span>
      </div>
      <h3 class="card-title">${esc(link.name || host)}</h3>
      ${desc}
      <p class="card-host" title="${esc(link.url)}">${esc(host)}</p>
      <div class="card-actions">
        <a class="open" href="${esc(link.url)}" target="_blank" rel="noopener nofollow">open →</a>
        ${network}
        <button type="button" class="copy" data-url="${esc(link.url)}">copy</button>
      </div>`;
    return article;
  }

  function renderNext() {
    if (!state.ready) return;
    const end = Math.min(state.filtered.length, state.shown + PAGE_SIZE);
    if (state.shown >= end) {
      els.empty.hidden = state.filtered.length !== 0;
      els.loadMore.hidden = true;
      return;
    }
    const fragment = document.createDocumentFragment();
    for (let i = state.shown; i < end; i += 1) {
      fragment.appendChild(card(state.filtered[i], i - state.shown));
    }
    els.grid.appendChild(fragment);
    state.shown = end;
    els.loadMore.hidden = state.shown >= state.filtered.length;
    els.empty.hidden = state.filtered.length !== 0;
  }

  /* --------------------------------------------------------------- filters */
  function apply(reset = true) {
    if (!state.ready) return;
    const query = state.q.trim().toLowerCase();
    let rows = state.links;

    if (state.category !== "all") rows = rows.filter((l) => l.category === state.category);
    if (state.status !== "all") rows = rows.filter((l) => l.status === state.status);
    if (query) {
      rows = rows.filter((l) =>
        `${l.name} ${l.description} ${l.url}`.toLowerCase().includes(query));
    }

    if (state.sort === "name") rows = [...rows].sort((a, b) => a.name.localeCompare(b.name));
    else if (state.sort === "status") {
      const order = { online: 0, unknown: 1, expired: 2, offline: 3 };
      rows = [...rows].sort((a, b) => (order[a.status] ?? 9) - (order[b.status] ?? 9));
    } else if (state.sort === "checked") {
      rows = [...rows].sort((a, b) => (b.checked_at || "").localeCompare(a.checked_at || ""));
    }

    state.filtered = rows;
    if (reset) {
      state.shown = 0;
      els.grid.textContent = "";
    }
    updateHead();
    renderNext();
    writeHash();
  }

  function updateHead() {
    const cat = state.catMap.get(state.category);
    els.resultTitle.textContent = cat ? cat.name : "All sources";
    const shown = Math.min(state.shown, state.filtered.length);
    els.resultCount.textContent = `${shown.toLocaleString()} of ${state.filtered.length.toLocaleString()} entries`;
  }

  /* -------------------------------------------------------------- hash state */
  function readHash() {
    const params = new URLSearchParams(location.hash.replace(/^#/, ""));
    state.q = params.get("q") || "";
    state.category = params.get("cat") || "all";
    state.status = params.get("status") || "all";
    state.sort = params.get("sort") || "default";
    els.q.value = state.q;
    els.status.value = state.status;
    els.sort.value = state.sort;
  }

  function writeHash() {
    const params = new URLSearchParams();
    if (state.q) params.set("q", state.q);
    if (state.category !== "all") params.set("cat", state.category);
    if (state.status !== "all") params.set("status", state.status);
    if (state.sort !== "default") params.set("sort", state.sort);
    const hash = params.toString();
    history.replaceState(null, "", hash ? `#${hash}` : location.pathname + location.search);
  }

  /* ---------------------------------------------------------------- events */
  let debounce = null;
  function bind() {
    els.theme.addEventListener("click", () => {
      const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      setTheme(next);
    });

    els.q.addEventListener("input", () => {
      clearTimeout(debounce);
      debounce = setTimeout(() => { state.q = els.q.value; apply(); }, 160);
    });

    els.status.addEventListener("change", () => { state.status = els.status.value; apply(); });
    els.sort.addEventListener("change", () => { state.sort = els.sort.value; apply(); });

    els.categories.addEventListener("click", (event) => {
      const chip = event.target.closest(".chip");
      if (!chip) return;
      state.category = chip.dataset.cat;
      els.categories.querySelectorAll(".chip").forEach((c) =>
        c.setAttribute("aria-pressed", String(c === chip)));
      apply();
    });

    els.grid.addEventListener("click", async (event) => {
      const button = event.target.closest("button.copy");
      if (!button) return;
      const url = button.dataset.url;
      try {
        await navigator.clipboard.writeText(url);
        toast("Link copied");
      } catch {
        const area = document.createElement("textarea");
        area.value = url;
        area.style.position = "fixed";
        area.style.opacity = "0";
        document.body.appendChild(area);
        area.select();
        try { document.execCommand("copy"); toast("Link copied"); }
        catch { toast("Could not copy"); }
        area.remove();
      }
    });

    els.loadMore.addEventListener("click", () => { renderNext(); updateHead(); });

    els.clear.addEventListener("click", () => {
      state.q = "";
      state.category = "all";
      state.status = "all";
      state.sort = "default";
      els.q.value = "";
      els.status.value = "all";
      els.sort.value = "default";
      els.categories.querySelectorAll(".chip").forEach((c) =>
        c.setAttribute("aria-pressed", String(c.dataset.cat === "all")));
      apply();
    });

    document.addEventListener("keydown", (event) => {
      const tag = document.activeElement ? document.activeElement.tagName : "";
      if (event.key === "/" && !/INPUT|TEXTAREA|SELECT/.test(tag)) {
        event.preventDefault();
        els.q.focus();
      } else if (event.key === "Escape" && document.activeElement === els.q) {
        els.q.value = "";
        state.q = "";
        els.q.blur();
        apply();
      }
    });

    if ("IntersectionObserver" in window) {
      new IntersectionObserver((entries) => {
        if (entries.some((e) => e.isIntersecting) && state.ready) {
          renderNext();
          updateHead();
        }
      }, { rootMargin: "600px 0px" }).observe(els.sentinel);
    }
  }

  /* ------------------------------------------------------------------- boot */
  async function boot() {
    initTheme();
    bind();
    try {
      const res = await fetch("data/links.json", { cache: "no-store" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      state.links = data.links || [];
      state.categories = data.categories || [];
      state.generatedAt = data.generated_at || "";
      state.categories.forEach((cat) => state.catMap.set(cat.id, cat));
      state.ready = true;
      els.skeleton.hidden = true;
      renderStats();
      readHash();
      renderChips();
      apply();
    } catch (error) {
      els.skeleton.hidden = true;
      els.empty.hidden = false;
      els.empty.querySelector(".empty-title").textContent = "Could not load the index.";
      els.empty.querySelector("p:not(.empty-title)").textContent =
        `${error.message} - run scripts/build_data.py and try again.`;
      els.resultCount.textContent = "error";
    }
  }

  boot();
})();

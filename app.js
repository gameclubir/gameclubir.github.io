function initGameSearch() {
  const form = document.querySelector(".game-search");
  if (!form) return;
  const input = form.querySelector('input[name="q"]');
  const clear = form.querySelector(".search-clear");
  const list = form.querySelector(".game-search-suggestions");
  let games = [];
  let active = -1;
  const iconButton = form.querySelector('button[type="submit"]');
  const expand = () => {
    form.classList.remove("is-collapsed");
    form.classList.add("is-expanded");
    iconButton.setAttribute("aria-label", "جستجو");
    iconButton.setAttribute("aria-expanded", "true");
    input.focus();
  };
  const collapse = () => {
    if (input.value.trim()) return;
    form.classList.remove("is-expanded");
    form.classList.add("is-collapsed");
    iconButton.setAttribute("aria-label", "باز کردن جستجو");
    iconButton.setAttribute("aria-expanded", "false");
  };
  form.addEventListener("submit", (e) => {
    if (form.classList.contains("is-collapsed")) { e.preventDefault(); expand(); }
  });
  const close = () => { list.hidden = true; input.setAttribute("aria-expanded","false"); active = -1; };
  const render = (items) => {
    if (!input.value.trim() || !items.length) { close(); return; }
    list.innerHTML = items.slice(0,6).map((g,i) =>
      `<a class="game-search-option" role="option" href="${gameHref(g)}" data-index="${i}">
        <span class="game-search-thumb" style="background-image:${cover(g)}"></span>
        <span class="game-search-copy"><b>${esc(g.title)}</b><small>${esc(g.genre || "بازی کامپیوتر")}</small></span>
        <span class="game-search-arrow">←</span>
      </a>`
    ).join("");
    list.hidden = false;
    input.setAttribute("aria-expanded","true");
  };
  const filter = () => {
    const q = input.value.trim().toLocaleLowerCase();
    clear.hidden = !q;
    if (!q) { close(); return; }
    const matches = games.filter(g => String(g.title || "").toLocaleLowerCase().includes(q));
    render(matches);
  };
  input.addEventListener("input", filter);
  clear.addEventListener("click", () => { input.value=""; filter(); input.focus(); });
  input.addEventListener("keydown", (e) => {
    const options = [...list.querySelectorAll(".game-search-option")];
    if (e.key === "Escape") { close(); collapse(); }
    if (e.key === "ArrowDown" && options.length) { e.preventDefault(); active=Math.min(active+1,options.length-1); options.forEach((o,i)=>o.classList.toggle("active",i===active)); }
    if (e.key === "ArrowUp" && options.length) { e.preventDefault(); active=Math.max(active-1,0); options.forEach((o,i)=>o.classList.toggle("active",i===active)); }
    if (e.key === "Enter" && active>=0 && options[active]) { e.preventDefault(); location.href=options[active].href; }
  });
  document.addEventListener("click", (e) => { if (!form.contains(e.target)) { close(); collapse(); } });
  if (sb) fetchHomeGames().then(data => { games=data; filter(); });
}
/* GAME CLUB — منطق مشترک صفحات عمومی */
const CFG = window.GAME_CLUB_CONFIG || {};
const CONFIGURED = !!CFG.SUPABASE_URL && !CFG.SUPABASE_URL.includes("YOUR-PROJECT");
// If the Supabase library failed to load, keep the page running and show a notice instead of stopping here
const sb = CONFIGURED && window.supabase ? window.supabase.createClient(CFG.SUPABASE_URL, CFG.SUPABASE_ANON_KEY) : null;

const CATS = ["action", "adventure", "racing", "sports", "horror", "shooting", "simulation", "strategy", "rpg", "open_world"];

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const safeUrl = (u) => (/^https?:\/\//i.test(u || "") ? u : "#");
const num = (n) => (n === null || n === undefined || Number.isNaN(Number(n)) ? "—" : Number(n).toLocaleString(LANG));
// Years are shown without digit grouping (2026, not ۲٬۰۲۶)
const yearText = (n) => (n ? Number(n).toLocaleString(LANG, { useGrouping: false }) : "");
const gameHref = (g) => `game.html?id=${encodeURIComponent(g.id)}`;
const partsOf = (g) => {
  const list = Array.isArray(g.download_parts) ? g.download_parts.filter((p) => p && p.url) : [];
  return list.length ? list : g.download_url ? [{ label: "", url: g.download_url }] : [];
};

// Color themes: applied on every page from localStorage (gc_theme_v3). Default: peach (cream design)
const THEMES = {
  solum: { name: "سولوم", gold: "#e9e4c8", amber: "#8fc3b4", rgb: "233, 228, 200", rgb2: "143, 195, 180" },
  gold: { name: "طلایی", gold: "#ffc04a", amber: "#ff8a1f", rgb: "255, 190, 80", rgb2: "255, 140, 30" },
  silver: { name: "نقره‌ای", gold: "#e8ecf2", amber: "#9aa4b2", rgb: "232, 236, 242", rgb2: "154, 164, 178" },
  copper: { name: "مسی", gold: "#f0a277", amber: "#b5532a", rgb: "240, 162, 119", rgb2: "181, 83, 42" },
  orange: { name: "نارنجی", gold: "#ffb36b", amber: "#ff6a00", rgb: "255, 179, 107", rgb2: "255, 106, 0" },
  red: { name: "قرمز", gold: "#ff7b7b", amber: "#d62839", rgb: "255, 123, 123", rgb2: "214, 40, 57" },
  pink: { name: "صورتی", gold: "#ff9ad5", amber: "#e6428f", rgb: "255, 154, 213", rgb2: "230, 66, 143" },
  purple: { name: "بنفش", gold: "#c9a2ff", amber: "#7b4dff", rgb: "201, 162, 255", rgb2: "123, 77, 255" },
  indigo: { name: "نیلی", gold: "#9aa8ff", amber: "#3446d6", rgb: "154, 168, 255", rgb2: "52, 70, 214" },
  blue: { name: "آبی", gold: "#6ec6ff", amber: "#2f7de1", rgb: "110, 198, 255", rgb2: "47, 125, 225" },
  sky: { name: "آسمانی", gold: "#a8e6ff", amber: "#3bb8e8", rgb: "168, 230, 255", rgb2: "59, 184, 232" },
  teal: { name: "فیروزه‌ای", gold: "#6ee7d8", amber: "#12a39a", rgb: "110, 231, 216", rgb2: "18, 163, 154" },
  green: { name: "سبز", gold: "#6ee7a0", amber: "#17a86a", rgb: "110, 231, 160", rgb2: "23, 168, 106" },
  lime: { name: "لیمویی", gold: "#d9ff6e", amber: "#8fc41a", rgb: "217, 255, 110", rgb2: "143, 196, 26" },
  yellow: { name: "زرد", gold: "#fff176", amber: "#f9c80e", rgb: "255, 241, 118", rgb2: "249, 200, 14" },
  magenta: { name: "ارغوانی", gold: "#ff8df0", amber: "#c21fb0", rgb: "255, 141, 240", rgb2: "194, 31, 176" },
  crimson: { name: "یاقوتی", gold: "#ff6b8a", amber: "#b0123a", rgb: "255, 107, 138", rgb2: "176, 18, 58" },
  coral: { name: "مرجانی", gold: "#ffa69e", amber: "#ef6351", rgb: "255, 166, 158", rgb2: "239, 99, 81" },
  olive: { name: "زیتونی", gold: "#c5d86d", amber: "#6b7d1d", rgb: "197, 216, 109", rgb2: "107, 125, 29" },
  forest: { name: "جنگلی", gold: "#7fd6a4", amber: "#1f6f4a", rgb: "127, 214, 164", rgb2: "31, 111, 74" },
  jade: { name: "یشمی", gold: "#8ff0c4", amber: "#0f9d72", rgb: "143, 240, 196", rgb2: "15, 157, 114" },
  violet: { name: "بنفش‌آبی", gold: "#b7a8ff", amber: "#5b4bd6", rgb: "183, 168, 255", rgb2: "91, 75, 214" },
  ice: { name: "یخی", gold: "#e0f7ff", amber: "#8fd3f4", rgb: "224, 247, 255", rgb2: "143, 211, 244" },
  brown: { name: "قهوه‌ای", gold: "#d9a46b", amber: "#7a4a22", rgb: "217, 164, 107", rgb2: "122, 74, 34" },
  peach: { name: "هلویی", gold: "#ffd2b3", amber: "#f08a5d", rgb: "255, 210, 179", rgb2: "240, 138, 93" },
  white: { name: "سفید", gold: "#ffffff", amber: "#bfc5cc", rgb: "255, 255, 255", rgb2: "191, 197, 204" },
};
function applyTheme(key) {
  const th = THEMES[key] || THEMES.gold;
  const st = document.documentElement.style;
  st.setProperty("--gold", th.gold);
  st.setProperty("--amber", th.amber);
  st.setProperty("--accent-rgb", th.rgb);
  st.setProperty("--accent2-rgb", th.rgb2);
}
function currentTheme() {
  try { return localStorage.getItem("gc_theme_v3") || "solum"; } catch (x) { return "solum"; }
}
function setTheme(key) {
  try { localStorage.setItem("gc_theme_v3", key); } catch (x) {}
  applyTheme(key);
}
applyTheme(currentTheme());
const cover = (g) =>
  g.cover_url ? `url('${safeUrl(g.cover_url).replace(/'/g, "%27")}')` : "linear-gradient(135deg,#2d3924,#3b4a2e)";

function notice(msg, isError = true) {
  const el = $("#notice");
  if (!el) return;
  el.textContent = msg;
  el.className = "notice" + (isError ? "" : " ok");
}

const NAV = [
  ["index.html", "home"],
  ["games.html", "library"],
  ["admin.html", "admin"],
  ["profile.html", "settings"],
];

function buildLang() {
  const sel = $("#lang");
  if (!sel) return;
  sel.innerHTML = LANGS.map((l) => `<option value="${l.code}" ${l.code === LANG ? "selected" : ""}>${esc(l.name)}</option>`).join("");
  sel.onchange = () => setLang(sel.value);
}

// One black line icon per sidebar tab, drawn inside the circle
const RAIL_ICONS = {
  "index.html": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 11 12 4l9 7"/><path d="M5 10v10h14V10"/><path d="M10 20v-5h4v5"/></svg>',
  "games.html": '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="2.5" y="7" width="19" height="10.5" rx="5"/><path d="M7 12.25h3M8.5 10.75v3"/><circle cx="15.5" cy="11.25" r=".6"/><circle cx="17.75" cy="13.25" r=".6"/></svg>',
  "admin.html": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/></svg>',
  "profile.html": '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="m19.4 15 .1.1 1.4 1.1-1.5 2.6-1.7-.7a8 8 0 0 1-1.6.9l-.3 1.8h-3l-.3-1.8a8 8 0 0 1-1.6-.9l-1.7.7-1.5-2.6 1.4-1.1a7 7 0 0 1 0-1.9l-1.4-1.1 1.5-2.6 1.7.7a8 8 0 0 1 1.6-.9l.3-1.8h3l.3 1.8a8 8 0 0 1 1.6.9l1.7-.7 1.5 2.6-1.4 1.1a7 7 0 0 1 0 1.9Z"/></svg>',
};

const PROFILE_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="8" r="4"/><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6"/></svg>';

function renderShell() {
  const here = location.pathname.split("/").pop() || "index.html";
  const links = NAV.map(
    ([href, key]) =>
      `<a href="${href}" class="${href === here ? "active" : ""}"><span class="rail-ico">${RAIL_ICONS[href] || ""}</span><span class="rail-lbl">${esc(t(key))}</span></a>`
  ).join("");
  // Show the brand logo and profile/menu control on every page, including the homepage.
  const profile = `<button type="button" id="rail-profile" class="rail-profile" aria-expanded="false" aria-controls="rail-nav"><span class="rail-ico">${PROFILE_ICON}</span><span class="rail-lbl">ثبت نام</span><span class="rail-chevron" aria-hidden="true"><svg viewBox="0 0 24 24"><path d="m6 9 6 6 6-6"/></svg><svg viewBox="0 0 24 24"><path d="m6 9 6 6 6-6"/></svg></span></button>`;
  const logo = `<div id="logo-slot" class="logo-slot" data-logo></div>`;
  if ($("#rail")) $("#rail").innerHTML = `${logo}${profile}<nav id="rail-nav" class="rail-nav">${links}</nav>`;
  bindRailProfile();
  buildLang();
}

// Only the blocks that sit beside the open tab column move; everything else stays where it is
function markBesideRail(on) {
  document.querySelectorAll(".beside-rail").forEach((el) => el.classList.remove("beside-rail"));
  if (!on) return;
  const rail = $("#rail");
  if (!rail) return;
  const limit = rail.getBoundingClientRect().bottom + 8;
  document.querySelectorAll(".content > *, .home .col > *").forEach((el) => {
    // Keep the top bar (and its search control) anchored in place.
    // Only the content panels beside the expanded tab rail should contract.
    if (el.matches(".home, .col, .topbar, .game-search-stage") || el.querySelector(".game-search-stage")) return;
    const r = el.getBoundingClientRect();
    if (r.height && r.top < limit) el.classList.add("beside-rail");
  });
}

function bindRailProfile() {
  const btn = $("#rail-profile");
  const rail = $("#rail");
  if (!btn || !rail) return;
  // One tap opens or closes the tabs. Profile is a tab itself, so there is no double-tap shortcut.
  const setOpen = (open) => {
    rail.classList.toggle("open", open);
    btn.setAttribute("aria-expanded", String(open));
    // Measure once the tabs have finished sliding out
    setTimeout(() => markBesideRail(open), open ? 450 : 0);
  };
  btn.addEventListener("click", () => setOpen(!rail.classList.contains("open")));
  // Tapping anywhere outside the tab column closes it, so it never sits on top of content for long
  document.addEventListener("click", (e) => {
    if (!rail.classList.contains("open") || rail.contains(e.target)) return;
    setOpen(false);
  });
}

async function loadLogo() {
  // Home and profile show a top logo; create its box here too, so a cached page without it still shows the logo
  const here = location.pathname.split("/").pop() || "index.html";
  const content = $(".content");
  if (content && here === "profile.html" && !content.querySelector(".profile-logo")) {
    const box = document.createElement("div");
    box.className = "profile-logo";
    content.prepend(box);
  }
  const slots = document.querySelectorAll("[data-logo], .top-logo, .profile-logo, #logo-slot");
  if (!slots.length || !sb) return;
  const { data } = await sb.from("site_settings").select("value").eq("key", "logo_url").maybeSingle();
  if (typeof data?.value === "string" && data.value) {
    // The logo opens the profile page; a small label sits under it everywhere except on the profile page itself
    const label = here === "profile.html" ? "" : `<small class="logo-label">${esc(t("profile"))}</small>`;
    const html = `<a class="logo-link" href="profile.html" aria-label="${esc(t("profile"))}"><img src="${esc(safeUrl(data.value))}" alt="">${label}</a>`;
    slots.forEach((el) => (el.innerHTML = html));
  }
}

async function fetchGames() {
  const { data, error } = await sb.from("games").select("*").eq("is_active", true).order("created_at", { ascending: false });
  if (error) {
    notice(`${t("error")} ${error.message}`);
    return [];
  }
  return data || [];
}

// Share the homepage game request between live search and the dashboard.
let homeGamesPromise = null;
function fetchHomeGames() {
  if (!homeGamesPromise) homeGamesPromise = fetchGames();
  return homeGamesPromise;
}

const tile = (g) =>
  `<a class="glass tile" href="${gameHref(g)}"><div class="tile-img" style="background-image:${cover(g)}"></div>` +
  `<div class="tile-meta"><b>${esc(g.title)}</b><span class="muted">${esc(g.genre || "")}</span></div></a>`;

function smoothPath(pts) {
  if (pts.length < 2) return "";
  let d = `M${pts[0][0].toFixed(1)},${pts[0][1].toFixed(1)}`;
  for (let i = 1; i < pts.length; i++) {
    const [x0, y0] = pts[i - 1];
    const [x1, y1] = pts[i];
    const mx = ((x0 + x1) / 2).toFixed(1);
    d += ` C${mx},${y0.toFixed(1)} ${mx},${y1.toFixed(1)} ${x1.toFixed(1)},${y1.toFixed(1)}`;
  }
  return d;
}

function ring(pct) {
  const r = 46;
  const c = 2 * Math.PI * r;
  const off = c * (1 - Math.min(Math.max(pct, 0), 100) / 100);
  return `<svg viewBox="0 0 120 120">
    <defs><linearGradient id="gr" x1="0" x2="1"><stop offset="0" stop-color="#e9e4c8"/><stop offset="1" stop-color="#8fc3b4"/></linearGradient></defs>
    <circle cx="60" cy="60" r="${r}" fill="none" stroke="rgba(255,255,255,.08)" stroke-width="10"/>
    <circle cx="60" cy="60" r="${r}" fill="none" stroke="url(#gr)" stroke-width="10" stroke-linecap="round"
      stroke-dasharray="${c.toFixed(1)}" stroke-dashoffset="${off.toFixed(1)}" transform="rotate(-90 60 60)"/>
    <text x="60" y="67" text-anchor="middle" fill="#fff" font-size="20" font-weight="800">${num(Math.round(pct))}%</text>
  </svg>`;
}

async function initHome() {
  if (!CONFIGURED) return notice(t("setup_needed"));
  if (!sb) return;

  const [games, social] = await Promise.all([
    fetchHomeGames(),
    sb.from("social_links").select("*").eq("enabled", true).order("sort_order"),
  ]);



  // Latest game
  const latest = games[0];
  $("#update").innerHTML = latest
    ? `<a href="${gameHref(latest)}" class="update"><div class="upd-img" style="background-image:${cover(latest)}"></div>` +
      `<div><b>${esc(latest.title)}</b><div class="muted">${esc(latest.genre || "")}</div></div></a>`
    : `<p class="empty">${esc(t("no_games"))}</p>`;

  // Category counts (real data)
  const counts = {};
  games.forEach((g) => (g.categories || []).forEach((c) => (counts[c] = (counts[c] || 0) + 1)));
  $("#cats").innerHTML = CATS.map(
    (c) => `<a class="chip" href="games.html?cat=${c}">${esc(t("cat_" + c))}${counts[c] ? ` · ${num(counts[c])}` : ""}</a>`
  ).join("");

  // Platform links managed from the admin panel
  $("#social").innerHTML =
    social.error || !social.data?.length
      ? `<p class="empty">${esc(t("no_links"))}</p>`
      : social.data.map((s) => `<a href="${esc(safeUrl(s.url))}" target="_blank" rel="noopener noreferrer">${esc(s.title || s.platform)}</a>`).join("");

  // Wave: ratings of the latest games, oldest to newest
  const series = games.slice(0, 12).reverse().map((g) => Number(g.rating) || 0);
  // Flag the card when there are no real ratings, so the desktop layout can hide it
  $("#wave")?.closest(".card")?.classList.toggle("no-data", !series.some((v) => v > 0));
  if (series.length >= 2) {
    const W = 600, H = 150, step = W / (series.length - 1);
    const pts = series.map((v, i) => [i * step, H - 20 - (v / 5) * (H - 40)]);
    $("#wave").innerHTML =
      `<defs><linearGradient id="gw" x1="0" x2="1"><stop offset="0" stop-color="#8fc3b4"/><stop offset="1" stop-color="#e9e4c8"/></linearGradient></defs>` +
      `<path d="${smoothPath(pts)}" fill="none" stroke="url(#gw)" stroke-width="3" stroke-linecap="round"/>` +
      pts.map(([x, y]) => `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="5" fill="#ffb938" stroke="#0c0c0e" stroke-width="2"/>`).join("");
  }

  // Top categories as bars
  const top = Object.entries(counts).sort((a, b) => b[1] - a[1]).slice(0, 3);
  const max = top[0] ? top[0][1] : 1;
  $("#activity").innerHTML = top.length
    ? top.map(([c, n]) => `<div class="act"><span>${esc(t("cat_" + c))}</span><div class="bar"><i style="width:${Math.round((n / max) * 100)}%"></i></div><b>${num(n)}</b></div>`).join("")
    : `<p class="muted">${esc(t("no_games"))}</p>`;

  // Right column: totals, ring and recommendations
  const avg = games.length ? games.reduce((s, g) => s + Number(g.rating || 0), 0) / games.length : 0;
  $("#total").textContent = num(games.length);
  $("#ring").innerHTML = ring((avg / 5) * 100);
  $("#stats").innerHTML = [
    [t("total_games"), num(games.length)],
    [t("featured"), num(games.filter((g) => g.is_featured).length)],
    [t("popular"), num(games.filter((g) => g.is_popular).length)],
    [t("avg_rating"), num(avg.toFixed(1))],
  ]
    .map(([l, v]) => `<div class="stat-row"><span class="muted">${esc(l)}</span><b>${v}</b></div>`)
    .join("");

  const rec = games.filter((g) => Number(g.rating) >= 4).sort((a, b) => b.rating - a.rating).slice(0, 4);
  $("#recommended").innerHTML = rec.length
    ? rec.map((g) => `<a href="${gameHref(g)}"><span>${esc(g.title)}</span><b class="rating">★ ${num(g.rating)}</b></a>`).join("")
    : `<p class="empty">${esc(t("no_games"))}</p>`;
}

const PAGES = { home: initHome };

async function touchLastSeen() {
  if (!sb) return;
  const { data: { session } } = await sb.auth.getSession();
  if (!session) return;
  await sb.from("profiles").update({ last_seen: new Date().toISOString() }).eq("id", session.user.id);
}

// Count one page view per load (admin page is not counted); errors are ignored so pages never break
function logVisit() {
  const here = location.pathname.split("/").pop() || "index.html";
  if (here === "admin.html") return;
  sb.from("page_views").insert({ path: here }).then(
    () => {},
    () => {}
  );
}

/* XP and levels. The server decides what is awarded and limits repeats (see award_xp). 100 XP per level. */
const XP_PER_LEVEL = 100;
const levelOf = (xp) => Math.floor((Number(xp) || 0) / XP_PER_LEVEL) + 1;

async function awardXp(action, gameId = null) {
  if (!sb) return 0;
  const { data: { session } } = await sb.auth.getSession();
  if (!session) return 0;
  const { data, error } = await sb.rpc("award_xp", { p_action: action, p_game: gameId });
  if (error) return 0;
  return Number(data) || 0;
}

/* Visitor suggestions for games (home page box). Saved as pending rows; the admin reviews them in the admin panel. */
async function submitSuggestion(e) {
  e.preventDefault();
  if (!CONFIGURED || !sb) return notice(t("setup_needed"));
  const form = e.target;
  const gameName = String(new FormData(form).get("game_name") || "").trim();
  if (!gameName) return notice("نام بازی را وارد کن.");
  const btn = form.querySelector("button[type=submit]");
  btn.disabled = true;
  const { error } = await sb.from("game_requests").insert({ game_name: gameName });
  btn.disabled = false;
  if (error) return notice(error.message);
  form.reset();
  notice("پیشنهادت ثبت شد. ممنون!", false);
}

document.addEventListener("DOMContentLoaded", () => {
  renderShell();
  initGameSearch();
  const suggestForm = document.getElementById("suggest-form");
  if (suggestForm) suggestForm.addEventListener("submit", submitSuggestion);
  if (CONFIGURED && !sb) notice(t("error"));
  if (CONFIGURED && sb) {
    loadLogo();
    touchLastSeen();
    logVisit();
  }
  const init = PAGES[document.body.dataset.page];
  if (init) init();
});

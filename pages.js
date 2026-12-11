/* GAME CLUB — کتابخانه و صفحه جزئیات بازی */
let ALL = [];
let ACTIVE_CAT = "";

const SORTS = {
  newest: null,
  rating: (a, b) => (Number(b.rating) || 0) - (Number(a.rating) || 0),
  title: (a, b) => String(a.title).localeCompare(String(b.title), LANG),
};

const gameCard = (g) =>
  `<a class="glass game-card" href="${gameHref(g)}">
    <div class="cover" style="background-image:${cover(g)}">${g.is_featured ? `<span class="badge">${esc(t("featured"))}</span>` : ""}</div>
    <div class="card-body">
      <h3>${esc(g.title)}</h3>
      <div class="meta"><span>${esc(g.genre || "")}</span><span>${yearText(g.release_year)}</span><span class="rating">★ ${num(g.rating)}</span></div>
      <div class="stats-line"><span>👁 ${num(g.views)} ${esc(t("views"))}</span><span>⬇ ${num(g.downloads)} ${esc(t("downloads"))}</span></div>
    </div>
  </a>`;

function markChips() {
  document.querySelectorAll("#cats .chip").forEach((c) => c.classList.toggle("on", c.dataset.cat === ACTIVE_CAT));
}

/* System-spec filters. Requirement text is free-form, so each value is read from its
   "Memory:" / "OS:" line. A game with no readable value is hidden while that filter is set. */
const WIN_RANK = { xp: 5, vista: 6, "7": 7, "8": 8, "8.1": 8, "10": 10, "11": 11 };

const normDigits = (s) =>
  String(s).replace(/[۰-۹]/g, (d) => "۰۱۲۳۴۵۶۷۸۹".indexOf(d)).replace(/[٠-٩]/g, (d) => "٠١٢٣٤٥٦٧٨٩".indexOf(d));

function specLine(text, labels) {
  const re = new RegExp("^\\s*(" + labels + ")\\s*:", "i");
  const line = normDigits(text || "").split("\n").find((l) => re.test(l));
  return line ? line.replace(re, "") : null;
}

function reqRamGb(g) {
  const line = specLine((g.min_specs || {}).text, "memory|ram|حافظه|رم");
  const m = line && line.match(/(\d+(?:\.\d+)?)\s*(gb|گیگ|g\b|mb)/i);
  if (!m) return null;
  return /mb/i.test(m[2]) ? Number(m[1]) / 1024 : Number(m[1]);
}

function reqLowestWin(g) {
  const line = specLine((g.min_specs || {}).text, "operating system|os|سیستم[\u200c ]?عامل");
  const found = line && [...line.matchAll(/\b(xp|vista|8\.1|7|8|10|11)\b/gi)].map((m) => WIN_RANK[m[1].toLowerCase()]);
  return found && found.length ? Math.min(...found) : null;
}

/* Graphics tiers, strongest match wins for each model found in the requirement line.
   The lowest tier among the listed alternatives is what the game needs. */
const GPU_TIERS = [
  [4, /\brtx ?(2080|3\d{3}|4\d{3}|5\d{3})|\brx ?(6[7-9]\d\d|7\d{3})/i],
  [3, /\bgtx ?(1060|1070|1080|1660)|\brtx ?20(60|70)|\brx ?(470|480|570|580|590|5\d{3}|6600)|\br9 ?(fury|290|390)/i],
  [2, /\bgtx ?(950|960|970|980|1050|1650)|\br9 ?(270|280|285)|\brx ?(460|550|560)/i],
  [1, /\bgtx ?\d{3}|\bgt ?\d{3}|\bhd ?\d{4}|\br7 ?\d{3}|geforce [6-9]|radeon x|intel/i],
];

/* Each listed alternative ("A / B", "A or B") is scored on its own, most specific tier first.
   The game needs the lowest-scoring alternative the player can run. */
const gpuTierOf = (text) => {
  for (const [tier, re] of GPU_TIERS) if (re.test(text)) return tier;
  return null;
};

function reqGpuTier(g) {
  const line = specLine((g.min_specs || {}).text, "graphics|video card|gpu|کارت گرافیک|گرافیک|vga");
  if (!line) return null;
  const tiers = line.split(/\/|,| or | یا /i).map(gpuTierOf).filter((t) => t !== null);
  return tiers.length ? Math.min(...tiers) : null;
}

function matchesSystem(g) {
  const ram = $("#f-ram").value;
  const os = $("#f-os").value;
  if (ram) {
    const need = reqRamGb(g);
    if (need === null || need > Number(ram)) return false;
  }
  if (os) {
    const need = reqLowestWin(g);
    if (need === null || need > Number(os)) return false;
  }
  const gpu = $("#f-gpu").value;
  if (gpu) {
    const need = reqGpuTier(g);
    if (need === null || need > Number(gpu)) return false;
  }
  return true;
}

// Cards are grouped into sheets of four (2 x 2). Sheets stack on scroll; see startSheetStack.
function renderSheets(list) {
  const box = $("#results");
  if (!list.length) {
    box.innerHTML = `<p class="empty">${esc(t("no_results"))}</p>`;
    return;
  }
  const sheets = [];
  for (let i = 0; i < list.length; i += 4) sheets.push(list.slice(i, i + 4));
  box.innerHTML = sheets
    .map((cards, i) => `<div class="sheet" style="--i:${i}">${cards.map(gameCard).join("")}</div>`)
    .join("");
}

// Each sheet's cards fade and frost as the next sheet lands on them. Recalculated only when the page moves.
let sheetStackRunning = false;
function startSheetStack() {
  if (sheetStackRunning) return;
  sheetStackRunning = true;
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  let lastScroll = -1;
  window.addEventListener("resize", () => (lastScroll = -1));
  const frame = () => {
    const box = document.getElementById("results");
    if (!box) {
      sheetStackRunning = false;
      return;
    }
    const y = window.scrollY;
    if (y !== lastScroll) {
      lastScroll = y;
      const sheets = box.querySelectorAll(".sheet");
      const vh = window.innerHeight;
      sheets.forEach((sheet, i) => {
        let target = 0;
        const next = sheets[i + 1];
        if (next && !reduce) {
          const pinnedTop = 12 + (i + 1) * 14; // must match the sticky top in styles.css
          const distance = next.getBoundingClientRect().top - pinnedTop;
          const range = Math.min(vh * 0.7, sheet.offsetHeight) || 1;
          target = Math.min(1, Math.max(0, 1 - distance / range));
        }
        const prev = Number(sheet.dataset.p || 0);
        if (Math.abs(target - prev) >= 0.01) {
          sheet.dataset.p = target.toFixed(3);
          sheet.style.setProperty("--p", target.toFixed(3));
        }
      });
    }
    requestAnimationFrame(frame);
  };
  requestAnimationFrame(frame);
}

function applyFilters() {
  const q = $("#q").value.trim().toLowerCase();
  const cmp = SORTS[$("#sort").value];
  let list = ALL.filter(
    (g) =>
      (!ACTIVE_CAT || (g.categories || []).includes(ACTIVE_CAT)) &&
      (!q || [g.title, g.developer, g.genre].join(" ").toLowerCase().includes(q)) &&
      matchesSystem(g)
  );
  if (cmp) list = list.sort(cmp);
  renderSheets(list);
  $("#count").textContent = t("results_count").replace("{n}", num(list.length));
  markChips();
}

async function initGames() {
  if (!CONFIGURED) return notice(t("setup_needed"));
  const params = new URLSearchParams(location.search);
  ACTIVE_CAT = params.get("cat") || "";
  $("#q").value = params.get("q") || "";
  $("#cats").innerHTML = [`<button class="chip" data-cat="">${esc(t("all"))}</button>`]
    .concat(CATS.map((c) => `<button class="chip" data-cat="${c}">${esc(t("cat_" + c))}</button>`))
    .join("");
  $("#cats").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-cat]");
    if (!b) return;
    ACTIVE_CAT = b.dataset.cat;
    applyFilters();
  });
  $("#q").addEventListener("input", applyFilters);
  $("#sort").addEventListener("change", applyFilters);
  $("#f-ram").addEventListener("change", applyFilters);
  $("#f-os").addEventListener("change", applyFilters);
  $("#f-gpu").addEventListener("change", applyFilters);
  ALL = await fetchGames();
  applyFilters();
  startSheetStack();
  restoreGamesScroll();
  // Remember where the list was scrolled when a game is opened, so going back returns there
  $("#results").addEventListener("click", (e) => {
    if (e.target.closest("a")) saveGamesScroll();
  });
}

/* Scroll memory for the games list. Saved when a game is opened; restored once on return.
   Entries older than 30 minutes are ignored. */
const SCROLL_KEY = "gc_games_scroll";
const SCROLL_TTL_MS = 30 * 60 * 1000;

function saveGamesScroll() {
  try {
    sessionStorage.setItem(SCROLL_KEY, JSON.stringify({ y: window.scrollY, t: Date.now() }));
  } catch (_) {}
}

function restoreGamesScroll() {
  let saved = null;
  try {
    saved = JSON.parse(sessionStorage.getItem(SCROLL_KEY) || "null");
    sessionStorage.removeItem(SCROLL_KEY);
  } catch (_) {}
  if (!saved || Date.now() - saved.t > SCROLL_TTL_MS) return;
  // The list is rendered asynchronously and images load later, so try again once the page has settled
  const go = () => (window.lenis ? window.lenis.scrollTo(saved.y, { immediate: true, force: true }) : window.scrollTo(0, saved.y));
  requestAnimationFrame(go);
  window.addEventListener("load", go, { once: true });
}

function videoEmbed(url) {
  const yt = String(url).match(/(?:youtube\.com\/watch\?v=|youtu\.be\/|youtube\.com\/embed\/)([\w-]{11})/);
  if (yt) return `<iframe src="https://www.youtube-nocookie.com/embed/${yt[1]}" allowfullscreen loading="lazy" title="gameplay"></iframe>`;
  return `<video controls playsinline src="${esc(safeUrl(url))}"></video>`;
}

/* Cover area. Shows the cover image first; if the game has a video, the video
   replaces the cover after COVER_SHOW_MS (muted, looping, native controls to unmute). */
const COVER_SHOW_MS = 5000;

function coverVideoMarkup(g) {
  const url = g.video_url;
  const yt = String(url).match(/(?:youtube\.com\/watch\?v=|youtu\.be\/|youtube\.com\/embed\/)([\w-]{11})/);
  if (yt) {
    return `<iframe class="game-cover-img game-cover-video" src="https://www.youtube-nocookie.com/embed/${yt[1]}?autoplay=1&mute=1&loop=1&playlist=${yt[1]}&playsinline=1&rel=0" allow="autoplay; encrypted-media; picture-in-picture" allowfullscreen title="${esc(g.title)}"></iframe>`;
  }
  const poster = g.cover_url ? ` poster="${esc(safeUrl(g.cover_url))}"` : "";
  return `<video class="game-cover-img game-cover-video" src="${esc(safeUrl(url))}"${poster} autoplay muted loop controls playsinline></video>`;
}

function coverMedia(g) {
  const still = g.cover_url
    ? `<img class="game-cover-img" src="${esc(safeUrl(g.cover_url))}" alt="${esc(g.title)}">`
    : `<div class="game-cover-img game-cover-empty"></div>`;
  if (!g.video_url) return still;
  return `<div class="game-cover-stage">${still}<template class="cover-video-tpl">${coverVideoMarkup(g)}</template></div>`;
}

function startCoverVideo() {
  const stage = document.querySelector(".game-cover-stage");
  const tpl = stage && stage.querySelector("template.cover-video-tpl");
  if (!stage || !tpl) return;
  setTimeout(() => {
    if (stage.isConnected) stage.innerHTML = tpl.innerHTML;
  }, COVER_SHOW_MS);
}

function specTable(s) {
  if (!s) return `<p class="empty">—</p>`;
  const rows = [
    [t("os"), s.os],
    [t("cpu"), s.cpu],
    [t("gpu"), s.gpu],
    [t("ram"), s.ram_gb ? `${num(s.ram_gb)} GB` : ""],
    [t("storage"), s.storage_gb ? `${num(s.storage_gb)} GB` : ""],
  ];
  return `<table class="specs">${rows.map(([k, v]) => `<tr><td>${esc(k)}</td><td>${esc(v || "—")}</td></tr>`).join("")}</table>`;
}

async function initGame() {
  if (!CONFIGURED) return notice(t("setup_needed"));
  const id = new URLSearchParams(location.search).get("id");
  if (!id) return notice(t("not_found"));
  const { data: g, error } = await sb.from("games").select("*").eq("id", id).eq("is_active", true).maybeSingle();
  if (error || !g) return notice(t("not_found"));

  document.title = `${g.title} — GAME CLUB`;
  const gallery = g.gallery || [];
  const coverHtml = coverMedia(g);
  const storeHtml = g.official_store_url
    ? `<div class="actions"><a class="btn" href="${esc(safeUrl(g.official_store_url))}" target="_blank" rel="noopener noreferrer">${esc(t("store"))}</a></div>`
    : "";
  const galleryHtml = gallery.length
    ? `<div class="gallery">${gallery.map((src) => `<img src="${esc(safeUrl(src))}" alt="${esc(g.title)}" loading="lazy">`).join("")}</div>`
    : "";
  const mediaHtml = galleryHtml ? `<section class="glass panel">${galleryHtml}</section>` : "";
  const parts = partsOf(g);
  const downloadHtml = parts.length
    ? `<section class="glass panel">
        <h2>${esc(t("download"))}</h2>
        <div class="pass-box"><span>رمز فایل</span><b>${esc(g.download_password || "")}</b></div>
        <div class="download-list">${parts.map((p, i) => `<a class="btn ghost" href="${esc(safeUrl(p.url))}" target="_blank" rel="noopener noreferrer">${esc(p.label || `${t("download")} ${i + 1}`)}</a>`).join("")}</div>
      </section>`
    : "";

  $("#game").innerHTML = `
    <a class="back" href="games.html">‹ ${esc(t("back"))}</a>
    <section class="glass game-top">
      ${coverHtml}
      <div class="game-info">
        <h1>${esc(g.title)}</h1>
        <p class="meta">${esc(g.developer || "")}${g.release_year ? ` · ${yearText(g.release_year)}` : ""}</p>
        <div class="chips" style="margin-top:12px">${(g.categories || []).map((c) => `<span class="chip on">${esc(t("cat_" + c))}</span>`).join("")}</div>
        <p class="desc">${esc(g.description || "")}</p>
        <div class="meta-row">
          <span>${esc(t("user_rating"))}: <b id="user-avg">${num(Number(g.user_rating_avg).toFixed(1))} (${num(g.user_rating_count)})</b></span>
          <span>${esc(t("views"))}: <b>${num(g.views)}</b></span>
          <span>${esc(t("downloads"))}: <b>${num(g.downloads)}</b></span>
          <span>${esc(t("size"))}: <b>${esc(g.download_size || "—")}</b></span>
          <span>${esc(t("platforms"))}: <b>${esc((g.platforms || []).join("، ") || "—")}</b></span>
        </div>
        ${storeHtml}
        <div id="fav-box" class="fav-box"></div>
      </div>
    </section>

    <div class="game-stack">
      ${mediaHtml}
      <section class="glass panel rate-panel">
        <h2>${esc(t("rate_title"))}</h2>
        <div id="rate-box"></div>
      </section>
      <section class="glass panel">
        <h2>${esc(t("requirements"))}</h2>
        <h3 class="sub">${esc(t("minimum"))}</h3>
        <div class="spec-blank">${esc((g.min_specs || {}).text || "")}</div>
        <h3 class="sub">${esc(t("recommended_req"))}</h3>
        <div class="spec-blank">${esc((g.rec_specs || {}).text || "")}</div>
      </section>
      ${downloadHtml}
    </div>`;

  startCoverVideo();
  countView(g);
  recordRecent(g);
  awardXp("view", g.id);
  bindFavorite(g);
  bindDownloads(g);
  bindRating(g);
}

// Count one view per game per browser tab session; mark it only after the server accepts it
async function countView(g) {
  const key = `viewed:${g.id}`;
  try {
    if (sessionStorage.getItem(key)) return;
  } catch (e) {}
  const { error } = await sb.rpc("count_game_view", { p_game: g.id });
  if (error) return console.warn("GAME CLUB view count failed:", error);
  try {
    sessionStorage.setItem(key, "1");
  } catch (e) {}
}

function bindDownloads(g) {
  document.querySelectorAll(".download-list a").forEach((a) =>
    a.addEventListener("click", async () => {
      const { error } = await sb.rpc("count_game_download", { p_game: g.id });
      if (error) console.warn("GAME CLUB download count failed:", error);
      else awardXp("download", g.id);
    })
  );
}

async function bindRating(g) {
  const box = $("#rate-box");
  if (!box) return;
  const { data: { session } } = await sb.auth.getSession();
  if (!session) {
    box.innerHTML = `<p class="muted">${esc(t("rate_login"))} <a href="profile.html">${esc(t("profile"))}</a></p>`;
    return;
  }
  const uid = session.user.id;
  const { data: mine } = await sb.from("game_ratings").select("rating").eq("game_id", g.id).eq("user_id", uid).maybeSingle();
  // Stars only change the selection; the save button writes it to the database
  let saved = mine?.rating || 0;
  let picked = saved;
  const draw = () => {
    box.innerHTML = `<div class="stars">${[1, 2, 3, 4, 5]
      .map((n) => `<button type="button" data-v="${n}" class="${n <= picked ? "on" : ""}" aria-label="${n}">★</button>`)
      .join("")}</div>
      <div class="rate-actions"><button type="button" class="btn" id="rate-save" ${!picked || picked === saved ? "disabled" : ""}>${esc(t("rate_save"))}</button></div>`;
  };
  draw();
  box.onclick = async (e) => {
    const star = e.target.closest("button[data-v]");
    if (star) {
      picked = Number(star.dataset.v);
      draw();
      return;
    }
    if (!e.target.closest("#rate-save") || !picked || picked === saved) return;
    const { error } = await sb.from("game_ratings").upsert(
      { game_id: g.id, user_id: uid, rating: picked, updated_at: new Date().toISOString() },
      { onConflict: "game_id,user_id" }
    );
    if (error) return notice(error.message);
    saved = picked;
    awardXp("rate", g.id);
    draw();
    notice(t("rated_thanks"), false);
    const { data: fresh } = await sb.from("games").select("user_rating_avg,user_rating_count").eq("id", g.id).maybeSingle();
    if (fresh) $("#user-avg").textContent = `${num(Number(fresh.user_rating_avg).toFixed(1))} (${num(fresh.user_rating_count)})`;
  };
}

/* Recently viewed games (signed-in users). One row per game, updated on each visit. */
async function recordRecent(g) {
  if (!sb) return;
  const { data: { session } } = await sb.auth.getSession();
  if (!session) return;
  await sb.from("user_recent_games").upsert(
    { user_id: session.user.id, game_id: g.id, viewed_at: new Date().toISOString() },
    { onConflict: "user_id,game_id" }
  );
}

/* Favorite toggle on the game page (signed-in users). */
async function bindFavorite(g) {
  const host = $("#fav-box");
  if (!host || !sb) return;
  const { data: { session } } = await sb.auth.getSession();
  if (!session) {
    host.innerHTML = `<p class="muted">${esc(t("rate_login"))} <a href="profile.html">${esc(t("profile"))}</a></p>`;
    return;
  }
  const uid = session.user.id;
  const { data: row } = await sb.from("user_favorites").select("game_id").eq("user_id", uid).eq("game_id", g.id).maybeSingle();
  let on = !!row;
  const draw = () => {
    host.innerHTML = `<button type="button" class="btn ${on ? "" : "ghost"}" id="fav-toggle">${on ? "★ در علاقه‌مندی‌ها" : "☆ افزودن به علاقه‌مندی‌ها"}</button>`;
  };
  draw();
  host.onclick = async (e) => {
    if (!e.target.closest("#fav-toggle")) return;
    if (on) {
      const { error } = await sb.from("user_favorites").delete().eq("user_id", uid).eq("game_id", g.id);
      if (error) return notice(error.message);
      on = false;
    } else {
      const { error } = await sb.from("user_favorites").insert({ user_id: uid, game_id: g.id });
      if (error) return notice(error.message);
      on = true;
      awardXp("favorite", g.id);
    }
    draw();
  };
}

PAGES.games = initGames;
PAGES.game = initGame;

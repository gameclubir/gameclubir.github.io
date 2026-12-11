/* GAME CLUB — صفحه پروفایل کاربر عادی (ورود، ثبت‌نام، تنظیمات) */
const pOk = (m) => notice(m, false);
const pErr = (m) => notice(m);

function showProfileView(v) {
  $("#view-guest").classList.toggle("hidden", v !== "guest");
  $("#view-me").classList.toggle("hidden", v !== "me");
}

function fillLangSelect(current) {
  $("#pref-lang").innerHTML = LANGS.map(
    (l) => `<option value="${l.code}" ${l.code === current ? "selected" : ""}>${esc(l.name)}</option>`
  ).join("");
}

async function onSignIn(e) {
  e.preventDefault();
  const fd = new FormData(e.target);
  const { error } = await sb.auth.signInWithPassword({ email: fd.get("email"), password: fd.get("password") });
  if (error) pErr("ورود ناموفق: " + error.message);
}

async function onSignUp(e) {
  e.preventDefault();
  const fd = new FormData(e.target);
  const { data, error } = await sb.auth.signUp({
    email: fd.get("email"),
    password: fd.get("password"),
    options: { data: { display_name: String(fd.get("display_name") || "").trim() } },
  });
  if (error) return pErr("ثبت‌نام ناموفق: " + error.message);
  if (!data.session) return pOk("ثبت‌نام انجام شد. ایمیل خود را برای تأیید حساب بررسی کنید.");
  pOk("حساب شما ساخته شد.");
}

async function loadMe(user) {
  const { data, error } = await sb.from("profiles").select("*").eq("id", user.id).maybeSingle();
  if (pageGone()) return;
  if (error) return pErr(error.message);
  const p = data || { display_name: user.email, language: LANG };
  $("#me-email").textContent = user.email;
  $("#name-form [name='display_name']").value = p.display_name || "";
  fillLangSelect(p.language || LANG);
  showProfileView("me");
  fillAccount(user, p);
  // اگر زبان ذخیره‌شده با زبان این مرورگر فرق دارد، یک بار همگام‌سازی می‌کنیم.
  if (p.language && p.language !== LANG && STRINGS[p.language]) {
    try { localStorage.setItem("gc_lang", p.language); } catch (x) {}
    location.reload();
  }
}

async function onSaveName(e) {
  e.preventDefault();
  const name = String(new FormData(e.target).get("display_name") || "").trim();
  if (!name) return pErr("نام نمایشی نمی‌تواند خالی باشد.");
  const { data: { user } } = await sb.auth.getUser();
  const { error } = await sb.from("profiles").update({ display_name: name }).eq("id", user.id);
  if (error) return pErr(error.message);
  pOk("نام ذخیره شد.");
  awardXp("profile");
  refreshAccount();
}

async function onSaveLang(e) {
  e.preventDefault();
  const code = $("#pref-lang").value;
  if (CONFIGURED) {
    const { data: { session } } = await sb.auth.getSession();
    if (session) {
      const { error } = await sb.from("profiles").update({ language: code }).eq("id", session.user.id);
      if (error) return pErr(error.message);
    }
  }
  setLang(code);
}

/* داشبورد حساب: سطح و XP، نشان‌ها، نام کاربری، عکس، مشخصات سیستم، علاقه‌مندی‌ها و بازی‌های اخیر */
function fillAccount(user, p) {
  $("#username-form [name='username']").value = p.username || "";
  const specs = p.pc_specs || {};
  ["cpu", "gpu", "ram_gb", "os", "storage_gb"].forEach((k) => {
    const el = $(`#specs-form [name='${k}']`);
    if (el) el.value = specs[k] ?? "";
  });
  if (p.avatar_url) {
    $("#avatar-img").src = safeUrl(p.avatar_url);
    $("#avatar-img").hidden = false;
  }
  const xp = Number(p.xp) || 0;
  const lvl = levelOf(xp);
  $("#lvl").textContent = num(lvl);
  $("#xp-text").textContent = `${num(xp)} XP · ${num(XP_PER_LEVEL - (xp % XP_PER_LEVEL))} XP تا سطح بعد`;
  $("#xp-fill").style.width = `${xp % XP_PER_LEVEL}%`;
  loadLists(user.id);
  loadBadges(user, p, lvl);
}

async function refreshAccount() {
  const { data: { user } } = await sb.auth.getUser();
  if (pageGone()) return;
  if (!user) return;
  const { data: p } = await sb.from("profiles").select("*").eq("id", user.id).maybeSingle();
  fillAccount(user, p || {});
}

async function loadLists(uid) {
  const [fav, rec] = await Promise.all([
    sb.from("user_favorites").select("games(id,title,cover_url)").eq("user_id", uid).order("created_at", { ascending: false }),
    sb.from("user_recent_games").select("games(id,title,cover_url)").eq("user_id", uid).order("viewed_at", { ascending: false }).limit(12),
  ]);
  if (pageGone()) return;
  drawMiniGames("#fav-list", fav.data, "هنوز بازی‌ای به علاقه‌مندی‌ها اضافه نکردی.");
  drawMiniGames("#recent-list", rec.data, "هنوز بازی‌ای ندیدی.");
}

function drawMiniGames(sel, rows, emptyText) {
  const games = (rows || []).map((r) => r.games).filter(Boolean);
  $(sel).innerHTML = games.length
    ? games
        .map(
          (g) => `<a class="mini-card" href="game.html?id=${encodeURIComponent(g.id)}">
            ${g.cover_url ? `<img src="${esc(safeUrl(g.cover_url))}" alt="">` : ""}<span>${esc(g.title)}</span></a>`
        )
        .join("")
    : `<p class="empty">${esc(emptyText)}</p>`;
}

// نشان‌ها از روی فعالیت واقعی محاسبه می‌شوند؛ هر شمارش فقط بازی‌های متمایز را حساب می‌کند.
async function loadBadges(user, p, lvl) {
  const uid = user.id;
  const [rec, fav, rat] = await Promise.all([
    sb.from("user_recent_games").select("game_id", { count: "exact", head: true }).eq("user_id", uid),
    sb.from("user_favorites").select("game_id", { count: "exact", head: true }).eq("user_id", uid),
    sb.from("game_ratings").select("game_id", { count: "exact", head: true }).eq("user_id", uid),
  ]);
  if (pageGone()) return;
  const since = Date.parse(p.created_at || user.created_at || "") || Date.now();
  const days = (Date.now() - since) / 86400000;
  const badges = [
    ["New Member", "عضو جدید", true],
    ["Game Explorer", "کاوشگر بازی", (rec.count || 0) >= 10],
    ["Active Gamer", "گیمر فعال", (fav.count || 0) + (rat.count || 0) >= 5],
    ["Veteran Member", "عضو قدیمی", days >= 30],
    ["GAME CLUB Legend", "افسانه GAME CLUB", lvl >= 10],
  ];
  $("#badges").innerHTML = badges
    .map(([en, fa, ok]) => `<span class="ach-badge ${ok ? "" : "locked"}"><b>${esc(fa)}</b><small>${esc(en)}</small></span>`)
    .join("");
}

async function onSaveUsername(e) {
  e.preventDefault();
  const name = String(new FormData(e.target).get("username") || "").trim().toLowerCase();
  if (!/^[a-z0-9_]{3,20}$/.test(name)) return pErr("نام کاربری باید بین ۳ تا ۲۰ حرف انگلیسی، عدد یا _ باشد.");
  const { data: { user } } = await sb.auth.getUser();
  const { error } = await sb.from("profiles").update({ username: name }).eq("id", user.id);
  if (error) return pErr(error.code === "23505" ? "این نام کاربری قبلاً گرفته شده است." : error.message);
  pOk("نام کاربری ذخیره شد.");
  awardXp("profile");
  refreshAccount();
}

async function onSaveSpecs(e) {
  e.preventDefault();
  const fd = new FormData(e.target);
  const specs = {
    cpu: String(fd.get("cpu") || "").trim(),
    gpu: String(fd.get("gpu") || "").trim(),
    ram_gb: Number(fd.get("ram_gb")) || null,
    os: String(fd.get("os") || "").trim(),
    storage_gb: Number(fd.get("storage_gb")) || null,
  };
  const { data: { user } } = await sb.auth.getUser();
  const { error } = await sb.from("profiles").update({ pc_specs: specs }).eq("id", user.id);
  if (error) return pErr(error.message);
  pOk("مشخصات سیستم ذخیره شد.");
}

async function onAvatar(e) {
  const file = e.target.files && e.target.files[0];
  if (!file) return;
  if (!file.type.startsWith("image/")) return pErr("فقط فایل تصویری مجاز است.");
  if (file.size > 2 * 1024 * 1024) return pErr("حجم عکس باید کمتر از ۲ مگابایت باشد.");
  const { data: { user } } = await sb.auth.getUser();
  const ext = ((file.name.split(".").pop() || "jpg").toLowerCase().replace(/[^a-z0-9]/g, "") || "jpg").slice(0, 5);
  const path = `${user.id}/avatar-${Date.now()}.${ext}`;
  const { error: upErr } = await sb.storage.from("avatars").upload(path, file, { upsert: true, contentType: file.type });
  if (upErr) return pErr(upErr.message);
  const url = sb.storage.from("avatars").getPublicUrl(path).data.publicUrl;
  const { error } = await sb.from("profiles").update({ avatar_url: url }).eq("id", user.id);
  if (error) return pErr(error.message);
  e.target.value = "";
  pOk("عکس پروفایل ذخیره شد.");
  refreshAccount();
}

function initProfile() {
  fillLangSelect(LANG);
  if (!CONFIGURED) {
    notice(t("setup_needed"));
    showProfileView("guest");
    return;
  }
  $("#login-form").addEventListener("submit", onSignIn);
  $("#signup-form").addEventListener("submit", onSignUp);
  $("#name-form").addEventListener("submit", onSaveName);
  $("#lang-form").addEventListener("submit", onSaveLang);
  $("#username-form").addEventListener("submit", onSaveUsername);
  $("#specs-form").addEventListener("submit", onSaveSpecs);
  $("#avatar-file").addEventListener("change", onAvatar);
  $("#logout").addEventListener("click", () => sb.auth.signOut());

  sb.auth.onAuthStateChange((event, session) => {
    if (!session) return showProfileView("guest");
    if (event === "INITIAL_SESSION" || event === "SIGNED_IN") loadMe(session.user);
  });
}

PAGES.profile = initProfile;

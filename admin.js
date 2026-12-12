/* GAME CLUB — پنل مدیریت (فقط حساب‌های ثبت‌شده در admin_users) */
let GAMES = [];
let SOCIAL = [];
let EDITING = null;

const CAT_FA = {
  action: "اکشن", adventure: "ماجراجویی", racing: "مسابقه‌ای", sports: "ورزشی", horror: "ترسناک",
  shooting: "شوتر", simulation: "شبیه‌سازی", strategy: "استراتژی", rpg: "نقش‌آفرینی", open_world: "جهان باز",
};
const SOCIAL_LABELS = { instagram: "اینستاگرام", youtube: "یوتیوب", rubika: "روبیکا", telegram: "تلگرام", custom: "لینک سفارشی" };
const SPEC_KEYS = ["os", "cpu", "gpu", "ram_gb", "storage_gb"];

const F = (name) => document.querySelector(`#game-form [name="${name}"]`);
const nul = (v) => String(v ?? "").trim() || null;
const err = (e) => notice(e?.message || "خطا رخ داد.");
const ok = (m) => notice(m, false);

function showView(v) {
  $("#view-login").classList.toggle("hidden", v !== "login");
  $("#view-dash").classList.toggle("hidden", v !== "dash");
}

function buildCategoryBoxes() {
  $("#form-cats").innerHTML = CATS.map(
    (c) => `<label class="chip"><input type="checkbox" name="cat" value="${c}" hidden>${CAT_FA[c]}</label>`
  ).join("");
}

async function onLogin(e) {
  e.preventDefault();
  const fd = new FormData(e.target);
  const { error } = await sb.auth.signInWithPassword({ email: fd.get("email"), password: fd.get("password") });
  if (error) err({ message: "ورود ناموفق: " + error.message });
}

async function enter(user) {
  const { data } = await sb.from("admin_users").select("user_id").eq("user_id", user.id).maybeSingle();
  if (!data) {
    await sb.auth.signOut();
    return err({ message: "این حساب دسترسی مدیریت ندارد." });
  }
  $("#who").textContent = user.email;
  showView("dash");
  await reloadAll();
}

async function reloadAll() {
  await Promise.all([loadGames(), loadSocial(), loadRequests(), loadLogoPreview(), loadContact(), loadUsers()]);
  loadLogo();
}

async function loadGames() {
  const { data, error } = await sb.from("games").select("*").order("created_at", { ascending: false });
  if (error) return err(error);
  GAMES = data || [];
  renderGames();
  renderStats();
}

function renderGames() {
  $("#games-table").innerHTML = GAMES.length
    ? GAMES.map(
        (g) => `<tr>
          <td>${g.cover_url
            ? `<img class="admin-cover" src="${esc(safeUrl(g.cover_url))}" alt="" loading="lazy">`
            : `<span class="admin-cover admin-cover-empty">بدون کاور</span>`}</td>
          <td>${esc(g.title)}</td>
          <td>${esc(g.genre || "—")}</td>
          <td>${num(g.rating)}</td>
          <td><button class="chip ${g.is_featured ? "on" : ""}" data-act="feature" data-id="${g.id}">${g.is_featured ? "بله" : "خیر"}</button></td>
          <td><button class="chip ${g.is_popular ? "on" : ""}" data-act="popular" data-id="${g.id}">${g.is_popular ? "بله" : "خیر"}</button></td>
          <td>
            <button class="chip ${g.is_active === false ? "" : "on"}" data-act="active" data-id="${g.id}">${g.is_active === false ? "غیرفعال" : "فعال"}</button>
            <button class="btn ghost sm" data-act="edit" data-id="${g.id}">ویرایش</button>
            <button class="btn danger sm" data-act="del" data-id="${g.id}">حذف</button>
          </td></tr>`
      ).join("")
    : `<tr><td colspan="7" class="empty">بازی‌ای ثبت نشده است.</td></tr>`;
}

function renderStats() {
  const avg = GAMES.length ? GAMES.reduce((s, g) => s + Number(g.rating || 0), 0) / GAMES.length : 0;
  const items = [
    ["کل بازی‌ها", GAMES.length],
    ["ویژه", GAMES.filter((g) => g.is_featured).length],
    ["محبوب", GAMES.filter((g) => g.is_popular).length],
    ["میانگین امتیاز", avg.toFixed(1)],
    ["لینک‌های فعال", SOCIAL.filter((s) => s.enabled).length],
  ];
  $("#stats").innerHTML = items
    .map(([l, v]) => `<div class="glass stat"><b>${num(v)}</b><span class="muted">${l}</span></div>`)
    .join("");

  const counts = {};
  GAMES.forEach((g) => (g.categories || []).forEach((c) => (counts[c] = (counts[c] || 0) + 1)));
  $("#cat-stats").innerHTML = Object.entries(CAT_FA)
    .map(([k, v]) => {
      const n = counts[k] || 0;
      const p = GAMES.length ? Math.round((n / GAMES.length) * 100) : 0;
      return `<div class="catrow"><div class="catlabel"><span>${v}</span><b>${num(n)}</b></div><div class="bar"><i style="width:${p}%"></i></div></div>`;
    })
    .join("");
}

function partRow(p = {}, n = 1) {
  return `<div class="part-row">
    <input class="part-label" placeholder="نام پارت (مثلاً پارت ۱)" value="${esc(p.label || `پارت ${n}`)}">
    <input class="part-url ltr" placeholder="https://..." value="${esc(p.url || "")}">
    <button class="btn danger sm rm-part" type="button">حذف</button>
  </div>`;
}

function renderParts(list) {
  $("#parts-list").innerHTML = (list.length ? list : [{}]).map((p, i) => partRow(p, i + 1)).join("");
}

function readParts() {
  const list = [...document.querySelectorAll("#parts-list .part-row")]
    .map((r) => ({
      label: r.querySelector(".part-label").value.trim(),
      url: r.querySelector(".part-url").value.trim(),
    }))
    .filter((p) => p.url);
  const bad = list.some((p) => !/^https?:\/\//i.test(p.url));
  return { list, bad };
}

function resetForm() {
  EDITING = null;
  $("#game-form").reset();
  $("#form-title").textContent = "بازی جدید";
  renderParts([]);
}

function fillForm(g) {
  $("#game-form").reset();
  EDITING = g.id;
  $("#form-title").textContent = `ویرایش: ${g.title}`;
  ["title", "developer", "release_year", "genre", "rating", "download_size", "description", "cover_url",
    "video_url", "official_store_url", "download_password"].forEach((n) => (F(n).value = g[n] ?? ""));
  renderParts(partsOf(g));
  F("platforms").value = (g.platforms || []).join(", ");
  F("gallery").value = (g.gallery || []).join("\n");
  ["min", "rec"].forEach((p) => (F(`${p}_text`).value = (g[`${p}_specs`] || {}).text || ""));
  document.querySelectorAll('#game-form [name="cat"]').forEach((cb) => (cb.checked = (g.categories || []).includes(cb.value)));
  F("is_featured").checked = !!g.is_featured;
  F("is_popular").checked = !!g.is_popular;
  $("#game-section").scrollIntoView({ behavior: "smooth" });
}

function readForm() {
  const specs = (p) => ({ text: String(F(`${p}_text`).value || "").trim() || null });
  const lines = (v) => String(v || "").split("\n").map((s) => s.trim()).filter(Boolean);
  return {
    title: F("title").value.trim(),
    developer: nul(F("developer").value),
    release_year: Number(F("release_year").value) || null,
    genre: nul(F("genre").value),
    rating: F("rating").value === "" ? null : Number(F("rating").value),
    download_size: nul(F("download_size").value),
    platforms: F("platforms").value.split(",").map((s) => s.trim()).filter(Boolean),
    categories: [...document.querySelectorAll('#game-form [name="cat"]:checked')].map((c) => c.value),
    description: nul(F("description").value),
    cover_url: nul(F("cover_url").value),
    video_url: nul(F("video_url").value),
    gallery: lines(F("gallery").value),
    official_store_url: nul(F("official_store_url").value),
    download_parts: readParts().list,
    download_url: readParts().list[0]?.url || null,
    download_password: nul(F("download_password").value),
    min_specs: specs("min"),
    rec_specs: specs("rec"),
    is_featured: F("is_featured").checked,
    is_popular: F("is_popular").checked,
  };
}

async function saveGame(e) {
  e.preventDefault();
  const btn = e.target.querySelector('button[type="submit"]');
  if (btn && btn.disabled) return;
  if (btn) {
    btn.disabled = true;
    btn.textContent = "در حال ذخیره...";
  }
  try {
    const p = readForm();
    if (!p.title) return err({ message: "عنوان بازی الزامی است." });
    if (p.rating !== null && (p.rating < 0 || p.rating > 5)) return err({ message: "امتیاز باید بین ۰ و ۵ باشد." });
    if (readParts().bad) return err({ message: "آدرس همه پارت‌های دانلود باید با http:// یا https:// شروع شود." });
    const res = EDITING
      ? await sb.from("games").update(p).eq("id", EDITING)
      : await sb.from("games").insert(p);
    if (res.error) return err(res.error);
    ok("بازی ذخیره شد.");
    resetForm();
    loadGames();
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = "ذخیره";
    }
  }
}

async function onGamesClick(e) {
  const b = e.target.closest("button[data-act]");
  if (!b) return;
  const g = GAMES.find((x) => x.id === b.dataset.id);
  if (!g) return;
  if (b.dataset.act === "edit") return fillForm(g);
  if (b.dataset.act === "del") {
    if (!confirm(`بازی «${g.title}» حذف شود؟`)) return;
    const { error } = await sb.from("games").delete().eq("id", g.id);
    if (error) return err(error);
    if (EDITING === g.id) resetForm();
    return loadGames();
  }
  const col = { feature: "is_featured", popular: "is_popular", active: "is_active" }[b.dataset.act] || "is_popular";
  const { error } = await sb.from("games").update({ [col]: !g[col] }).eq("id", g.id);
  if (error) return err(error);
  loadGames();
}

// Shrink large photos in the browser before upload so pages stay fast on phones.
// Logos keep transparency (PNG, 512px); other images become WebP at 1600px.
async function shrinkImage(file, maxSide, type) {
  if (!file.type.startsWith("image/") || /svg|gif/.test(file.type)) return file;
  try {
    const bmp = await createImageBitmap(file);
    const scale = Math.min(1, maxSide / Math.max(bmp.width, bmp.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(bmp.width * scale);
    canvas.height = Math.round(bmp.height * scale);
    canvas.getContext("2d").drawImage(bmp, 0, 0, canvas.width, canvas.height);
    bmp.close?.();
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, type, 0.85));
    if (!blob) return file;
    const base = file.name.replace(/\.[^.]+$/, "");
    return new File([blob], `${base}.${type === "image/png" ? "png" : "webp"}`, { type });
  } catch {
    return file;
  }
}

async function uploadFile(bucket, file) {
  const maxMB = file.type.startsWith("video/") ? 100 : 10;
  if (file.size > maxMB * 1024 * 1024) throw new Error(`حجم فایل نباید بیشتر از ${maxMB} مگابایت باشد.`);
  const isLogo = bucket === "site-assets";
  const out = await shrinkImage(file, isLogo ? 512 : 1600, isLogo ? "image/png" : "image/webp");
  const path = `${crypto.randomUUID()}-${out.name.replace(/[^\w.-]+/g, "_")}`;
  const { error } = await sb.storage.from(bucket).upload(path, out, {
    cacheControl: "31536000",
    upsert: false,
    contentType: out.type,
  });
  if (error) throw error;
  return sb.storage.from(bucket).getPublicUrl(path).data.publicUrl;
}

async function uploadInto(e, field) {
  const file = e.target.files[0];
  if (!file) return;
  try {
    F(field).value = await uploadFile("game-media", file);
    ok("فایل آپلود شد. برای ثبت نهایی، بازی را ذخیره کنید.");
  } catch (x) {
    err(x);
  }
}

async function onGalleryFiles(e) {
  const urls = [];
  try {
    for (const f of e.target.files) urls.push(await uploadFile("game-media", f));
  } catch (x) {
    return err(x);
  }
  const ta = F("gallery");
  ta.value = [ta.value.trim(), ...urls].filter(Boolean).join("\n");
  ok("تصاویر به گالری اضافه شد. برای ثبت نهایی، بازی را ذخیره کنید.");
}

async function onLogoFile(e) {
  const file = e.target.files[0];
  if (!file) return;
  try {
    const url = await uploadFile("site-assets", file);
    const { error } = await sb.from("site_settings").upsert({ key: "logo_url", value: url });
    if (error) throw error;
    ok("لوگو ذخیره شد.");
    loadLogoPreview();
    loadLogo();
  } catch (x) {
    err(x);
  }
}

async function loadLogoPreview() {
  const { data } = await sb.from("site_settings").select("value").eq("key", "logo_url").maybeSingle();
  $("#logo-preview").innerHTML =
    typeof data?.value === "string" && data.value
      ? `<img src="${esc(safeUrl(data.value))}" alt="">`
      : `<p class="empty">لوگویی تنظیم نشده است.</p>`;
}

async function loadSocial() {
  const { data, error } = await sb.from("social_links").select("*").order("sort_order");
  if (error) return err(error);
  SOCIAL = data || [];
  $("#social-table").innerHTML = SOCIAL.length
    ? SOCIAL.map(
        (s) => `<tr data-platform="${esc(s.platform)}">
          <td>${esc(SOCIAL_LABELS[s.platform] || s.platform)}</td>
          <td>${esc(s.title || "—")}</td>
          <td class="ltr">${esc(s.url)}</td>
          <td>${num(s.sort_order)}</td>
          <td><button class="chip ${s.enabled ? "on" : ""}" data-act="toggle" data-id="${s.id}">${s.enabled ? "فعال" : "غیرفعال"}</button></td>
          <td><button class="btn danger sm" data-act="del" data-id="${s.id}">حذف</button></td>
        </tr>`
      ).join("")
    : `<tr><td colspan="4" class="empty">لینکی ثبت نشده است.</td></tr>`;
  renderStats();
}

async function addSocial(e) {
  e.preventDefault();
  const fd = new FormData(e.target);
  const url = String(fd.get("url") || "").trim();
  if (!/^https?:\/\//i.test(url)) return err({ message: "آدرس باید با http:// یا https:// شروع شود." });
  const { error } = await sb.from("social_links").insert({
    platform: fd.get("platform"),
    title: String(fd.get("title") || "").trim() || null,
    url,
    sort_order: Number(fd.get("sort_order")) || 0,
    enabled: fd.get("enabled") === "on",
  });
  if (error) return err(error);
  e.target.reset();
  ok("لینک افزوده شد.");
  loadSocial();
}

async function onSocialClick(e) {
  const b = e.target.closest("button[data-act]");
  if (!b) return;
  const s = SOCIAL.find((x) => x.id === b.dataset.id);
  if (!s) return;
  if (b.dataset.act === "del") {
    if (!confirm("این لینک حذف شود؟")) return;
    const { error } = await sb.from("social_links").delete().eq("id", s.id);
    if (error) return err(error);
  } else {
    const { error } = await sb.from("social_links").update({ enabled: !s.enabled }).eq("id", s.id);
    if (error) return err(error);
  }
  loadSocial();
}

/* پیشنهادهای بازی کاربران؛ تأیید مدیر به‌صورت امن یک job می‌سازد و پردازش را اجرا می‌کند. */
let REQUESTS = [];
let REQUEST_JOBS = {};

async function loadRequests() {
  const { data, error } = await sb.from("game_requests").select("*").order("created_at", { ascending: false }).limit(500);
  if (error) return err(error);
  REQUESTS = data || [];
  REQUEST_JOBS = {};
  const ids = REQUESTS.map((r) => r.processing_job_id).filter(Boolean);
  if (ids.length) {
    const jobs = await sb.from("game_ai_jobs").select("id,status,error_message").in("id", ids);
    if (!jobs.error) (jobs.data || []).forEach((j) => { REQUEST_JOBS[j.id] = j; });
  }
  renderRequests();
}

function renderRequests() {
  const label = (r) => {
    const job = r.processing_job_id ? REQUEST_JOBS[r.processing_job_id] : null;
    if (!job) return r.processing_job_id ? "در صف پردازش" : "تأیید و انتشار خودکار";
    if (job.status === "published") return "به‌روزرسانی";
    if (job.status === "processing") return "در حال پردازش";
    if (job.status === "queued") return "شروع پردازش";
    if (job.status === "failed") return "تلاش مجدد";
    return "تأیید و انتشار خودکار";
  };
  $("#requests-table").innerHTML = REQUESTS.length
    ? REQUESTS.map((r) => {
        const job = r.processing_job_id ? REQUEST_JOBS[r.processing_job_id] : null;
        const action = job?.status === "published" ? "update" : ["failed", "queued"].includes(job?.status) ? "retry" : "approve";
        const disabled = job?.status === "processing";
        const status = job?.status === "failed" ? (job.error_message || "پردازش ناموفق بود.") : "";
        return `<tr>
          <td class="request-game-cell"><span class="request-game-mark">GC</span><strong>${esc(r.game_name)}</strong></td>
          <td class="request-date-cell"><span>${esc(new Date(r.created_at).toLocaleDateString("fa-IR"))}</span></td>
          <td class="request-action-cell"><button class="chip ${job?.status === "published" ? "on" : ""} ${action === "update" ? "request-update-btn" : ""}" data-act="${action}" data-id="${r.id}" ${disabled ? "disabled" : ""}>${esc(label(r))}</button><a class="chip" href="https://fitgirl-repacks.site/?s=${encodeURIComponent(r.game_name)}" target="_blank" rel="noopener noreferrer" style="display:inline-flex;text-decoration:none;margin-inline-start:6px">جستجو در FitGirl</a>${status ? `<small class="request-error" title="${esc(status)}">${esc(status.slice(0, 70))}</small>` : ""}</td>
          <td class="request-delete-cell"><button class="btn danger sm" data-act="del" data-id="${r.id}" aria-label="حذف پیشنهاد" title="حذف">×</button></td>
        </tr>`;
      }).join("")
    : `<tr><td colspan="6" class="empty">هنوز درخواستی برای تأیید ثبت نشده است.</td></tr>`;
}

async function onRequestsClick(e) {
  const b = e.target.closest("button[data-act]");
  if (!b || b.disabled) return;
  const r = REQUESTS.find((x) => x.id === b.dataset.id);
  if (!r) return;
  if (b.dataset.act === "del") {
    if (!confirm("این پیشنهاد حذف شود؟")) return;
    const { error } = await sb.from("game_requests").delete().eq("id", r.id);
    if (error) return err(error);
    return loadRequests();
  }

  b.disabled = true;
  const oldText = b.textContent;
  b.textContent = "در حال شروع...";
  try {
    let jobId = r.processing_job_id;
    if (b.dataset.act === "approve") {
      const approved = await sb.rpc("approve_game_request", { p_request_id: r.id });
      if (approved.error) throw approved.error;
      jobId = approved.data;
    }
    if (!jobId) throw new Error("شناسه پردازش ساخته نشد.");
    const processed = await sb.functions.invoke("game-ai-processor", { body: { job_id: jobId } });
    if (processed.error) throw processed.error;
    if (processed.data?.ok === false) {
      notice("درخواست ثبت شد، اما پردازش انجام نشد: " + (processed.data.error || "خطای نامشخص"));
    } else {
      notice("پردازش انجام شد و وضعیت بازی به‌روزرسانی شد.", false);
    }
    await loadRequests();
  } catch (x) {
    err(x);
    await loadRequests();
  } finally {
    b.disabled = false;
    b.textContent = oldText;
  }
}

let USERS = [];
let VISITS = { total: 0, today: 0, week: 0 };

async function loadUsers() {
  const { data, error } = await sb
    .from("profiles")
    .select("id,email,display_name,language,created_at,last_seen")
    .order("created_at", { ascending: false })
    .limit(1000);
  if (error) return err(error);
  USERS = data || [];
  await loadVisits();
  renderUsers();
}

async function loadVisits() {
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const week = new Date(Date.now() - 7 * 86400000);
  const count = (from) => {
    let q = sb.from("page_views").select("*", { count: "exact", head: true });
    if (from) q = q.gte("created_at", from.toISOString());
    return q;
  };
  const [all, td, wk] = await Promise.all([count(null), count(today), count(week)]);
  if (all.error || td.error || wk.error) return err(all.error || td.error || wk.error);
  VISITS = { total: all.count || 0, today: td.count || 0, week: wk.count || 0 };
}

function renderUsers() {
  const day = 86400000;
  const now = Date.now();
  const seenAgo = (u) => (u.last_seen ? now - Date.parse(u.last_seen) : Infinity);
  const createdAgo = (u) => now - Date.parse(u.created_at);
  const stats = [
    ["کل کاربران", USERS.length],
    ["ثبت‌نام در ۷ روز اخیر", USERS.filter((u) => createdAgo(u) <= 7 * day).length],
    ["فعال در ۲۴ ساعت اخیر", USERS.filter((u) => seenAgo(u) <= day).length],
    ["فعال در ۷ روز اخیر", USERS.filter((u) => seenAgo(u) <= 7 * day).length],
    ["بازدید امروز", VISITS.today],
    ["بازدید ۷ روز اخیر", VISITS.week],
    ["کل بازدیدها", VISITS.total],
  ];
  $("#user-stats").innerHTML = stats
    .map(([l, v]) => `<div class="glass stat"><b>${num(v)}</b><span class="muted">${l}</span></div>`)
    .join("");
  $("#users-table").innerHTML = USERS.length
    ? USERS.slice(0, 200)
        .map(
          (u) => `<tr>
          <td>${esc(u.display_name || "—")}</td>
          <td class="ltr">${esc(u.email || "—")}</td>
          <td>${esc(new Date(u.created_at).toLocaleDateString("fa-IR"))}</td>
          <td>${u.last_seen ? esc(new Date(u.last_seen).toLocaleString("fa-IR")) : "—"}</td>
          <td>${esc(u.language || "—")}</td>
        </tr>`
        )
        .join("")
    : `<tr><td colspan="5" class="empty">هنوز کاربری ثبت‌نام نکرده است.</td></tr>`;
}

function showTab(name) {
  document.querySelectorAll(".tab-btn").forEach((b) => {
    const on = b.dataset.tab === name;
    b.classList.toggle("active", on);
    b.classList.toggle("ghost", !on);
  });
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("hidden", p.dataset.panel !== name));
  window.scrollTo({ top: 0, behavior: "instant" });
}

async function loadContact() {
  const { data, error } = await sb.from("site_settings").select("value").eq("key", "contact_phone").maybeSingle();
  if (error) return err(error);
  $("#contact-form [name='phone']").value = typeof data?.value === "string" ? data.value : "";
}

async function saveContact(e) {
  e.preventDefault();
  const phone = String(new FormData(e.target).get("phone") || "").trim();
  if (!/^[+0-9 ()-]{6,20}$/.test(phone)) return err({ message: "شماره تلفن معتبر نیست." });
  const { error } = await sb.from("site_settings").upsert({ key: "contact_phone", value: phone });
  if (error) return err(error);
  ok("شماره تماس ذخیره شد.");
}

function initAdmin() {
  if (!CONFIGURED) {
    notice(t("setup_needed"));
    showView("login");
    return;
  }
  buildCategoryBoxes();
  renderParts([]);
  $("#login-form").addEventListener("submit", onLogin);
  $("#logout").addEventListener("click", () => sb.auth.signOut());
  $("#new-game").addEventListener("click", resetForm);
  $("#add-part").addEventListener("click", () => {
    const next = document.querySelectorAll("#parts-list .part-row").length + 1;
    $("#parts-list").insertAdjacentHTML("beforeend", partRow({}, next));
  });
  $("#parts-list").addEventListener("click", (e) => {
    if (e.target.closest(".rm-part")) e.target.closest(".part-row").remove();
  });
  $("#cancel-edit").addEventListener("click", resetForm);
  $("#game-form").addEventListener("submit", saveGame);
  $("#games-table").addEventListener("click", onGamesClick);
  $("#social-form").addEventListener("submit", addSocial);
  $("#social-table").addEventListener("click", onSocialClick);
  $("#requests-table").addEventListener("click", onRequestsClick);
  $("#cover-file").addEventListener("change", (e) => uploadInto(e, "cover_url"));
  $("#video-file").addEventListener("change", (e) => uploadInto(e, "video_url"));
  $("#gallery-file").addEventListener("change", onGalleryFiles);
  $("#logo-file").addEventListener("change", onLogoFile);
  $("#contact-form").addEventListener("submit", saveContact);
  document.querySelectorAll(".tab-btn").forEach((b) => b.addEventListener("click", () => showTab(b.dataset.tab)));

  sb.auth.onAuthStateChange((event, session) => {
    if (!session) return showView("login");
    if (event === "INITIAL_SESSION" || event === "SIGNED_IN") enter(session.user);
  });
}

document.addEventListener("DOMContentLoaded", initAdmin);

/* GAME CLUB — صفحه انتخاب تم رنگی */
function renderThemePicker() {
  const box = $("#theme-picker");
  if (!box) return;
  const cur = currentTheme();
  box.innerHTML = Object.entries(THEMES).map(([k, th]) =>
    `<button type="button" class="swatch ${k === cur ? "on" : ""}" data-theme="${k}" style="--s1:${th.gold};--s2:${th.amber}"><i></i><small>${esc(th.name)}</small></button>`
  ).join("");
  box.addEventListener("click", (e) => {
    const b = e.target.closest("[data-theme]");
    if (!b) return;
    setTheme(b.dataset.theme);
    box.querySelectorAll(".swatch").forEach((x) => x.classList.toggle("on", x === b));
  });
}

document.addEventListener("DOMContentLoaded", renderThemePicker);

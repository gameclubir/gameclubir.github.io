/* Page transitions with Barba.js (vendor/barba.umd.js). Only .content is swapped;
   the side rail and the bottom dock stay in place and are re-rendered by renderShell. */
(function () {
  if (typeof barba === "undefined") return;
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const parser = new DOMParser();

  barba.init({
    prefetch: true,
    transitions: [{
      name: "fade",
      async leave({ current }) {
        if (reduceMotion) return;
        await current.container.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 180, easing: "ease-out", fill: "forwards" }).finished;
      },
      async enter({ next }) {
        if (reduceMotion) return;
        await next.container.animate([{ opacity: 0, transform: "translateY(8px)" }, { opacity: 1, transform: "none" }], { duration: 260, easing: "ease-out" }).finished;
      },
    }],
  });

  // The new page's body attribute decides which init runs, so it must change before the swap.
  barba.hooks.beforeEnter(({ next }) => {
    const doc = parser.parseFromString(next.html, "text/html");
    document.body.dataset.page = doc.body.dataset.page || "";
    document.title = doc.title;
  });

  barba.hooks.afterEnter(() => {
    if (window.lenis) window.lenis.scrollTo(0, { immediate: true, force: true });
    else window.scrollTo(0, 0);
    runPageInit();
  });
})();

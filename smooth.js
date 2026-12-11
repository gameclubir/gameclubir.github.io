/* Smooth scrolling with Lenis (vendor/lenis.min.js). Skipped when the user asks for less motion. */
(function () {
  if (typeof Lenis === "undefined") return;
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

  const lenis = new Lenis({ duration: 1.1, smoothWheel: true, syncTouch: true });
  window.lenis = lenis;

  function raf(time) {
    lenis.raf(time);
    requestAnimationFrame(raf);
  }
  requestAnimationFrame(raf);
})();

/* Smooth scrolling with Lenis (vendor/lenis.min.js). Skipped when the user asks for less motion.
   Lerp mode (not a fixed duration) keeps wheel and touch movement continuous, so repeated scrolls blend into one glide. */
(function () {
  if (typeof Lenis === "undefined") return;
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

  const lenis = new Lenis({
    lerp: 0.085,
    smoothWheel: true,
    wheelMultiplier: 1,
    syncTouch: true,
    syncTouchLerp: 0.07,
    touchInertiaMultiplier: 35,
    touchMultiplier: 1,
  });
  window.lenis = lenis;

  function raf(time) {
    lenis.raf(time);
    requestAnimationFrame(raf);
  }
  requestAnimationFrame(raf);
})();

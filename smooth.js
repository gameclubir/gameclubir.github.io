/* Lightweight smooth wheel scrolling.
   Keep native touch scrolling on phones and stop the animation loop while idle. */
(function () {
  if (typeof Lenis === "undefined") return;
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

  const lenis = new Lenis({
    lerp: 0.105,
    smoothWheel: true,
    wheelMultiplier: 0.92,
    syncTouch: false,
  });
  window.lenis = lenis;

  let frame = 0;
  function tick(time) {
    lenis.raf(time);
    if (lenis.isScrolling) {
      frame = requestAnimationFrame(tick);
    } else {
      frame = 0;
    }
  }
  function wake() {
    if (!frame) frame = requestAnimationFrame(tick);
  }

  /* Lenis handles wheel input; wake its RAF only while a wheel glide is active. */
  window.addEventListener("wheel", wake, { passive: true });
  window.addEventListener("keydown", (event) => {
    if (["ArrowDown", "ArrowUp", "PageDown", "PageUp", "Home", "End", " "].includes(event.key)) wake();
  });
  window.addEventListener("pagehide", () => {
    if (frame) cancelAnimationFrame(frame);
    lenis.destroy();
  }, { once: true });
})();
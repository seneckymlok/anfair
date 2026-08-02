"use client";

import { useEffect } from "react";
import Lenis from "lenis";

/* Momentum smooth-scroll for the landing only (mounted on "/", cleaned up on
   navigation, so the dashboard keeps native scroll). Disabled entirely for
   anyone who asked for reduced motion. `anchors` lets the nav and the section
   index glide to their targets instead of jumping. */
export function SmoothScroll() {
  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    const lenis = new Lenis({
      duration: 1.1,
      easing: (t) => 1 - Math.pow(1 - t, 3),
      smoothWheel: true,
      anchors: true,
    });

    let raf = 0;
    const loop = (time: number) => {
      lenis.raf(time);
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);

    return () => {
      cancelAnimationFrame(raf);
      lenis.destroy();
    };
  }, []);

  return null;
}

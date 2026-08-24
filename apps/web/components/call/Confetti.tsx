"use client";

/** The two seconds after somebody lands a client.
 *
 * Written by hand rather than pulled from a package: this is thirty lines of
 * canvas, and a dependency for it would be a dependency to audit, update and
 * ship forever. It also draws nothing until asked, so the cost on every other
 * render is an unmounted component.
 *
 * Respects prefers-reduced-motion by simply not animating -- the toast still
 * says what happened, which is the part that carries the meaning.
 */

import { useEffect, useRef } from "react";

const COLOURS = ["#e8b923", "#4ade80", "#60a5fa", "#f472b6", "#ffffff"];

export function Confetti({ onDone }: { onDone: () => void }) {
  const ref = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduced) {
      const t = setTimeout(onDone, 1200);
      return () => clearTimeout(t);
    }

    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    canvas.width = window.innerWidth;
    canvas.height = window.innerHeight;

    const pieces = Array.from({ length: 90 }, () => ({
      x: canvas.width / 2 + (Math.random() - 0.5) * 200,
      y: canvas.height / 3,
      vx: (Math.random() - 0.5) * 9,
      vy: Math.random() * -11 - 3,
      size: Math.random() * 7 + 3,
      spin: (Math.random() - 0.5) * 0.3,
      angle: Math.random() * Math.PI,
      colour: COLOURS[Math.floor(Math.random() * COLOURS.length)],
    }));

    let frame = 0;
    let raf = 0;
    const tick = () => {
      frame += 1;
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      for (const p of pieces) {
        p.vy += 0.32;
        p.x += p.vx;
        p.y += p.vy;
        p.angle += p.spin;
        ctx.save();
        ctx.translate(p.x, p.y);
        ctx.rotate(p.angle);
        ctx.fillStyle = p.colour;
        ctx.globalAlpha = Math.max(0, 1 - frame / 130);
        ctx.fillRect(-p.size / 2, -p.size / 2, p.size, p.size * 0.6);
        ctx.restore();
      }
      if (frame < 130) raf = requestAnimationFrame(tick);
      else onDone();
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [onDone]);

  return (
    <canvas
      ref={ref}
      aria-hidden
      className="pointer-events-none fixed inset-0 z-50"
    />
  );
}

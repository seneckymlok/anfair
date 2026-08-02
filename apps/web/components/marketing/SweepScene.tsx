"use client";

import { useEffect, useRef, useState } from "react";

/* "It looked at everyone, and kept the few that matter." A field of companies
   pulled from the registry; on scroll, most dim away and a handful stay lit,
   the ones whose live sites are actually failing. */

const COLS = 12;
const ROWS = 5;
const TOTAL = COLS * ROWS;
// Fixed matches (no randomness) so the scene is identical every render.
const MATCHES = new Set([7, 15, 26, 38, 41, 52]);

export function SweepScene() {
  const ref = useRef<HTMLDivElement | null>(null);
  const [played, setPlayed] = useState(false);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const io = new IntersectionObserver(
      ([e]) => {
        if (e.isIntersecting) {
          setPlayed(true);
          io.disconnect();
        }
      },
      { threshold: 0.4 },
    );
    io.observe(el);
    return () => io.disconnect();
  }, []);

  return (
    <div ref={ref} className="w-full">
      <div
        className="grid gap-1.5 sm:gap-2"
        style={{ gridTemplateColumns: `repeat(${COLS}, minmax(0, 1fr))` }}
      >
        {Array.from({ length: TOTAL }, (_, i) => {
          const match = MATCHES.has(i);
          return (
            <span
              key={i}
              className={`aspect-square rounded-[3px] transition-all duration-700 ${
                played
                  ? match
                    ? "bg-lime shadow-[0_0_10px_1px_rgba(255,149,0,0.5)]"
                    : "bg-surface-2 opacity-30"
                  : "bg-edge-2 opacity-70"
              }`}
              style={{ transitionDelay: `${(i % COLS) * 20 + Math.floor(i / COLS) * 40}ms` }}
            />
          );
        })}
      </div>
      <p
        className={`mt-5 font-mono text-[12px] text-faint transition-opacity duration-700 ${
          played ? "opacity-100" : "opacity-0"
        }`}
      >
        {TOTAL} companies in the register · {MATCHES.size} with a site worth a call
      </p>
    </div>
  );
}

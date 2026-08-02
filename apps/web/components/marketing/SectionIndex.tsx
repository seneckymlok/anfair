"use client";

import { useEffect, useState } from "react";

const SECTIONS = [
  { id: "top", label: "Top" },
  { id: "problem", label: "The problem" },
  { id: "how", label: "How it works" },
  { id: "why", label: "Why it lands" },
  { id: "waitlist", label: "Get access" },
];

/* A quiet fixed index on the right edge (desktop only). The active section's
   dot lights; labels surface on hover. Clicking glides there via Lenis anchors. */
export function SectionIndex() {
  const [active, setActive] = useState("top");

  useEffect(() => {
    const io = new IntersectionObserver(
      (entries) => {
        for (const e of entries) if (e.isIntersecting) setActive(e.target.id);
      },
      { rootMargin: "-45% 0px -50% 0px" },
    );
    SECTIONS.forEach((s) => {
      const el = document.getElementById(s.id);
      if (el) io.observe(el);
    });
    return () => io.disconnect();
  }, []);

  return (
    <nav className="fixed right-6 top-1/2 z-40 hidden -translate-y-1/2 flex-col items-end gap-3.5 lg:flex">
      {SECTIONS.map((s) => {
        const on = active === s.id;
        return (
          <a key={s.id} href={`#${s.id}`} className="group flex items-center gap-2.5" aria-label={s.label}>
            <span
              className={`font-mono text-[11px] uppercase tracking-[0.12em] opacity-0 transition-all duration-300 group-hover:opacity-100 ${
                on ? "text-lime-strong opacity-100" : "text-faint"
              }`}
            >
              {s.label}
            </span>
            <span
              className={`t block rounded-full ${
                on
                  ? "h-2 w-2 bg-lime shadow-[0_0_8px_1px_rgba(255,149,0,0.6)]"
                  : "h-1.5 w-1.5 bg-edge-2 group-hover:bg-muted"
              }`}
            />
          </a>
        );
      })}
    </nav>
  );
}

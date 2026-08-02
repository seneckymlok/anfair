"use client";

import { useEffect, useRef, useState } from "react";
import { OPENER } from "./demoData";

/* The opener writing itself, in the prospect's language. Plays once on scroll.
   Lines backed by a measurement get an orange proof chip wired to them, so the
   viewer sees the message being built only from things Anfair actually measured. */

export function OpenerCard() {
  const ref = useRef<HTMLDivElement | null>(null);
  const [n, setN] = useState(0); // lines revealed
  const [done, setDone] = useState(false);
  const total = OPENER.lines.length;

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const timers: ReturnType<typeof setTimeout>[] = [];
    const io = new IntersectionObserver(
      ([e]) => {
        if (!e.isIntersecting) return;
        io.disconnect();
        if (reduce) {
          setN(total);
          setDone(true);
          return;
        }
        for (let i = 1; i <= total; i++)
          timers.push(setTimeout(() => setN(i), 500 + (i - 1) * 850));
        timers.push(setTimeout(() => setDone(true), 500 + total * 850));
      },
      { threshold: 0.4 },
    );
    io.observe(el);
    return () => {
      io.disconnect();
      timers.forEach(clearTimeout);
    };
  }, [total]);

  return (
    <div
      ref={ref}
      className="t w-full overflow-hidden rounded-2xl border border-edge bg-surface/70 shadow-[0_1px_0_0_rgba(255,255,255,0.04)_inset,0_30px_80px_-40px_rgba(0,0,0,0.9)] backdrop-blur-sm hover:border-lime/25"
    >
      <div className="flex items-center justify-between border-b border-edge px-4 py-3">
        <div className="flex items-center gap-2.5">
          <span className="h-2 w-2 rounded-full bg-lime" />
          <span className="font-mono text-[11px] uppercase tracking-[0.14em] text-muted">
            Opener
          </span>
        </div>
        <span className="font-mono text-[11px] text-faint">written in Slovak</span>
      </div>

      <div className="px-5 py-5 font-sans text-[15.5px] leading-[1.8] text-ink sm:px-6">
        <p className="mb-1 text-muted">{OPENER.greeting}</p>
        <div className="space-y-2.5">
          {OPENER.lines.map((ln, i) => {
            const on = n > i;
            return (
              <div
                key={i}
                className={`flex flex-wrap items-center gap-x-2 gap-y-1.5 transition-all duration-500 ${
                  on ? "opacity-100" : "translate-y-1 opacity-0"
                }`}
              >
                <span>
                  {ln.text}
                  {on && i === n - 1 && !done && (
                    <span className="caret ml-0.5 inline-block h-[1.05em] w-[2px] translate-y-[2px] bg-lime" />
                  )}
                </span>
                {ln.proof && on && (
                  <span className="stamp inline-flex items-center gap-1.5 rounded-full border border-lime/30 bg-lime/[0.07] px-2.5 py-0.5 font-mono text-[10.5px] text-lime-strong">
                    <svg width="9" height="9" viewBox="0 0 12 12" fill="none" aria-hidden="true">
                      <path d="M2.5 6.5 5 9l4.5-5" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
                    </svg>
                    {ln.proof}
                  </span>
                )}
              </div>
            );
          })}
        </div>
      </div>

      <div className="flex items-center justify-between border-t border-edge px-5 py-2.5 sm:px-6">
        <span className="font-mono text-[11px] text-faint">2 facts · both sourced · 0 invented</span>
        <span
          className={`font-mono text-[11px] uppercase tracking-[0.12em] text-lime-strong transition-opacity duration-500 ${
            done ? "opacity-100" : "opacity-0"
          }`}
        >
          ready to send
        </span>
      </div>
    </div>
  );
}

"use client";

import { useEffect, useRef, useState } from "react";

/* The money shot: not a lead, a receipt. A company that is growing, spending on
   ads, and pointing that spend at a site that can't hold it. The three signals
   check in one by one and the priority flag Anfair actually uses stamps in. */

const SIGNALS = [
  { label: "Financial health", value: "Revenue +23% YoY", source: "registeruz.sk", weight: 40 },
  { label: "Active ad spend", value: "Meta Pixel firing", source: "homepage, live", weight: 35 },
  { label: "Technical failure", value: "Mobile speed 34 / 100", source: "Lighthouse", weight: 25 },
];

export function ReceiptCard() {
  const ref = useRef<HTMLDivElement | null>(null);
  const [lit, setLit] = useState(0); // signals checked in
  const [flag, setFlag] = useState(false);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    const io = new IntersectionObserver(
      ([entry]) => {
        if (!entry.isIntersecting) return;
        io.disconnect();
        if (reduce) {
          setLit(3);
          setFlag(true);
          return;
        }
        const timers: ReturnType<typeof setTimeout>[] = [];
        [0, 1, 2].forEach((n) =>
          timers.push(setTimeout(() => setLit(n + 1), 400 + n * 560)),
        );
        timers.push(setTimeout(() => setFlag(true), 400 + 3 * 560 + 250));
        cleanup = () => timers.forEach(clearTimeout);
      },
      { threshold: 0.4 },
    );
    let cleanup = () => {};
    io.observe(el);
    return () => {
      io.disconnect();
      cleanup();
    };
  }, []);

  const score = SIGNALS.slice(0, lit).reduce((n, s) => n + s.weight, 0);

  return (
    <div
      ref={ref}
      className="w-full overflow-hidden rounded-2xl border border-edge bg-surface/70 shadow-[0_1px_0_0_rgba(255,255,255,0.04)_inset,0_30px_80px_-40px_rgba(0,0,0,0.9)] backdrop-blur-sm"
    >
      {/* header: the company, deliberately masked */}
      <div className="flex items-center justify-between border-b border-edge px-5 py-4">
        <div>
          <div className="flex items-center gap-2">
            <span className="font-serif text-[19px] text-ink">████████ s.r.o.</span>
          </div>
          <span className="font-mono text-[11px] text-faint">IČO ██ ██ ██ ██ · Bratislava, SK</span>
        </div>
        <div className="text-right">
          <div className="font-mono text-[11px] uppercase tracking-[0.12em] text-faint">
            Priority
          </div>
          <div className="font-serif text-[26px] leading-none text-lime-strong tabular-nums">
            {score}
          </div>
        </div>
      </div>

      {/* the three signals */}
      <ul className="divide-y divide-edge/70">
        {SIGNALS.map((s, i) => {
          const on = lit > i;
          return (
            <li
              key={s.label}
              className={`flex items-center gap-4 px-5 py-3.5 transition-colors duration-500 ${
                on ? "" : "opacity-35"
              }`}
            >
              <span
                className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full transition-colors duration-300 ${
                  on ? "bg-lime text-bg" : "border border-edge-2 text-faint"
                }`}
              >
                {on ? (
                  <svg width="12" height="12" viewBox="0 0 12 12" fill="none" aria-hidden="true">
                    <path
                      d="M2.5 6.5 5 9l4.5-5"
                      stroke="currentColor"
                      strokeWidth="2"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                    />
                  </svg>
                ) : (
                  <span className="h-1 w-1 rounded-full bg-current" />
                )}
              </span>
              <div className="min-w-0 flex-1">
                <div className="font-mono text-[10.5px] uppercase tracking-[0.1em] text-faint">
                  {s.label}
                </div>
                <div className="text-[15px] text-ink">{s.value}</div>
              </div>
              <span className="shrink-0 font-mono text-[11px] text-muted">{s.source}</span>
            </li>
          );
        })}
      </ul>

      {/* the flag Anfair actually writes to the lead */}
      <div className="border-t border-edge px-5 py-4">
        <div
          className={`flex items-center gap-2.5 transition-all duration-500 ${
            flag ? "stamp opacity-100" : "opacity-0"
          }`}
        >
          <span className="h-1.5 w-1.5 rounded-full bg-lime" />
          <span className="font-mono text-[12px] uppercase tracking-[0.16em] text-lime-strong">
            High priority waste
          </span>
        </div>
      </div>
    </div>
  );
}

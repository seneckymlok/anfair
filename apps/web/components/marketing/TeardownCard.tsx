"use client";

import { useEffect, useRef, useState } from "react";
import { AUDIT } from "./demoData";

/* The teardown: a masked prospect site gets scanned, then its real, measured
   faults resolve one by one. Used two ways: `loop` in the hero (alive on load)
   and once, on scroll, inside the pipeline. Every number comes from demoData,
   which comes from a real audit. */

type State = { scanning: boolean; metrics: number; verdict: boolean };
const IDLE: State = { scanning: false, metrics: 0, verdict: false };
const REST: State = { scanning: false, metrics: 3, verdict: true };

const METRICS = [
  { label: "Fully loaded", value: AUDIT.fullLoadS, dec: 1, suffix: "s", tag: "slow" },
  { label: "Largest content", value: AUDIT.lcpS, dec: 1, suffix: "s", tag: "slow" },
  { label: "Footer copyright", year: AUDIT.footerYear, tag: `${2026 - AUDIT.footerYear} yrs stale` },
] as const;

export function TeardownCard({ loop = false }: { loop?: boolean }) {
  const ref = useRef<HTMLDivElement | null>(null);
  const [s, setS] = useState<State>(IDLE);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let timers: ReturnType<typeof setTimeout>[] = [];
    const clear = () => {
      timers.forEach(clearTimeout);
      timers = [];
    };
    const play = () => {
      clear();
      setS({ scanning: true, metrics: 0, verdict: false });
      timers.push(setTimeout(() => setS({ scanning: false, metrics: 1, verdict: false }), 1650));
      timers.push(setTimeout(() => setS((p) => ({ ...p, metrics: 2 })), 2350));
      timers.push(setTimeout(() => setS((p) => ({ ...p, metrics: 3 })), 3050));
      timers.push(setTimeout(() => setS((p) => ({ ...p, verdict: true })), 3850));
      if (loop) timers.push(setTimeout(play, 7200));
    };
    const io = new IntersectionObserver(
      ([e]) => {
        if (!e.isIntersecting) return;
        if (reduce) {
          setS(REST);
          io.disconnect();
          return;
        }
        play();
        if (!loop) io.disconnect();
      },
      { threshold: 0.35 },
    );
    io.observe(el);
    return () => {
      io.disconnect();
      clear();
    };
  }, [loop]);

  return (
    <div
      ref={ref}
      className="t w-full overflow-hidden rounded-2xl border border-edge bg-surface/70 shadow-[0_1px_0_0_rgba(255,255,255,0.04)_inset,0_30px_80px_-40px_rgba(0,0,0,0.9)] backdrop-blur-sm hover:border-lime/25"
    >
      {/* instrument header */}
      <div className="flex items-center justify-between border-b border-edge px-4 py-3">
        <div className="flex items-center gap-2.5">
          <span className={`h-2 w-2 rounded-full ${s.scanning ? "bg-lime" : "bg-lime/60"}`} />
          <span className="font-mono text-[11px] uppercase tracking-[0.14em] text-muted">
            Site audit
          </span>
        </div>
        <span className="font-mono text-[11px] text-faint">mobile · live</span>
      </div>

      <div className="grid gap-0 sm:grid-cols-[1fr_1.1fr]">
        {/* the captured (masked) site */}
        <div className="relative overflow-hidden border-b border-edge p-4 sm:border-b-0 sm:border-r">
          <div className="relative aspect-[4/3] overflow-hidden rounded-lg border border-edge bg-bg">
            {/* fake chrome */}
            <div className="flex items-center gap-1.5 border-b border-edge/70 px-2.5 py-1.5">
              <span className="h-1.5 w-1.5 rounded-full bg-edge-2" />
              <span className="h-1.5 w-1.5 rounded-full bg-edge-2" />
              <span className="ml-2 font-mono text-[9px] text-faint">████████.sk</span>
            </div>
            {/* abstract page skeleton, deliberately not a real site */}
            <div className="space-y-2 p-3">
              <div className="h-3 w-1/2 rounded bg-surface-2" />
              <div className="h-14 w-full rounded bg-surface-2/80" />
              <div className="h-2 w-5/6 rounded bg-surface-2/60" />
              <div className="h-2 w-2/3 rounded bg-surface-2/60" />
              <div className="h-2 w-3/4 rounded bg-surface-2/60" />
            </div>
            {/* the scan-line */}
            {s.scanning && (
              <div className="scanline absolute inset-x-0 h-[2px] bg-lime shadow-[0_0_12px_2px_rgba(255,149,0,0.6)]" />
            )}
          </div>
        </div>

        {/* the measured faults */}
        <div className="flex flex-col justify-center gap-3 p-4 sm:p-5">
          {METRICS.map((m, i) => {
            const on = s.metrics > i;
            return (
              <div
                key={m.label}
                className={`flex items-baseline justify-between gap-3 transition-all duration-500 ${
                  on ? "opacity-100" : "translate-y-1 opacity-0"
                }`}
              >
                <span className="font-mono text-[10.5px] uppercase tracking-[0.1em] text-faint">
                  {m.label}
                </span>
                <span className="flex items-baseline gap-2">
                  <span className="font-serif text-[22px] leading-none text-lime-strong tabular-nums">
                    {"year" in m ? (
                      on ? m.year : ""
                    ) : (
                      <Counter to={m.value} dec={m.dec} suffix={m.suffix} run={on} />
                    )}
                  </span>
                  <span className="font-mono text-[10px] text-danger/90">{m.tag}</span>
                </span>
              </div>
            );
          })}
        </div>
      </div>

      {/* verdict */}
      <div className="flex items-center justify-between border-t border-edge px-4 py-2.5">
        <span className="font-mono text-[11px] text-faint">
          {AUDIT.requests} requests · {AUDIT.weightMB} MB
        </span>
        <span
          className={`flex items-center gap-1.5 font-mono text-[11px] uppercase tracking-[0.12em] text-lime-strong transition-opacity duration-500 ${
            s.verdict ? "opacity-100" : "opacity-0"
          }`}
        >
          <span className="flex h-4 w-4 items-center justify-center rounded-full bg-lime text-bg">
            <svg width="9" height="9" viewBox="0 0 12 12" fill="none" aria-hidden="true">
              <path d="M2.5 6.5 5 9l4.5-5" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </span>
          measured live
        </span>
      </div>
    </div>
  );
}

function Counter({
  to,
  dec = 0,
  suffix = "",
  run,
  duration = 750,
}: {
  to: number;
  dec?: number;
  suffix?: string;
  run: boolean;
  duration?: number;
}) {
  const [v, setV] = useState(0);
  useEffect(() => {
    if (!run) {
      setV(0);
      return;
    }
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setV(to);
      return;
    }
    let raf = 0;
    const start = performance.now();
    const tick = (now: number) => {
      const p = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - p, 3);
      setV(to * eased);
      if (p < 1) raf = requestAnimationFrame(tick);
      else setV(to);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [run, to, duration]);
  return (
    <>
      {v.toFixed(dec)}
      {suffix}
    </>
  );
}

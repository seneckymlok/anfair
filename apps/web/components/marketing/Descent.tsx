"use client";

/** The hero: four numbers falling from the whole register to one company.
 *
 * The argument of the page is a ratio, so the hero is the ratio. Two and a
 * half million records at the top, a single company at the bottom, and the
 * eye travels the distance rather than reading about it.
 *
 * Each figure counts up as it lands. Counting is the cheapest way to make a
 * number feel measured rather than claimed -- it arrives the way a total
 * arrives, not the way a slogan does. The last one does not count: "1" is
 * instant, and that contrast is the whole point.
 *
 * Every step is a real number from the live database. If any of these were
 * rounded for effect, this page would be doing the thing the product exists
 * to stop.
 */

import { useEffect, useRef, useState } from "react";
import { DESCENT } from "@/components/marketing/demoData";
import type { Lang } from "@/lib/landing-copy";

function Figure({
  target,
  play,
  delay,
}: {
  target: string;
  play: boolean;
  delay: number;
}) {
  const digits = target.replace(/[^\d]/g, "");
  const [shown, setShown] = useState(play ? "0" : target);

  useEffect(() => {
    if (!play) return;
    if (digits.length <= 1) {
      setShown(target);
      return;
    }
    let raf = 0;
    let start = 0;
    const total = Number(digits);
    const dur = 1100;
    const tick = (now: number) => {
      if (!start) start = now;
      const p = Math.min(1, (now - start) / dur);
      // Ease-out: the count decelerates into its final value the way a tally
      // settles, instead of stopping dead.
      const eased = 1 - Math.pow(1 - p, 3);
      const value = Math.round(total * eased);
      setShown(value.toLocaleString(target.includes(",") ? "en-US" : "sk-SK"));
      if (p < 1) raf = requestAnimationFrame(tick);
      else setShown(target);
    };
    const t = setTimeout(() => {
      raf = requestAnimationFrame(tick);
    }, delay);
    return () => {
      clearTimeout(t);
      cancelAnimationFrame(raf);
    };
  }, [play, digits, target, delay]);

  return <>{shown}</>;
}

export function Descent({ lang }: { lang: Lang }) {
  const steps = DESCENT[lang];
  const [play, setPlay] = useState(false);
  const host = useRef<HTMLOListElement | null>(null);

  useEffect(() => {
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduced) return; // figures render at their final value already
    const el = host.current;
    if (!el) return;
    const io = new IntersectionObserver(
      ([e]) => e.isIntersecting && setPlay(true),
      { threshold: 0.4 },
    );
    io.observe(el);
    return () => io.disconnect();
  }, []);

  return (
    <ol ref={host} className="relative">
      {steps.map((s, i) => {
        const last = i === steps.length - 1;
        return (
          <li
            key={s.label}
            className={`relative flex items-baseline gap-5 border-t py-4 sm:gap-7 ${
              last ? "border-lime/60" : "border-edge/70"
            }`}
            style={{
              // Each row indents a little further, so the column narrows as
              // the numbers do. The shape says "funnel" before a word is read.
              paddingLeft: `${i * 1.4}rem`,
            }}
          >
            <span
              className={`font-serif tabular-nums leading-none tracking-tight ${
                last
                  ? "text-lime-strong text-[clamp(3rem,9vw,5.5rem)]"
                  : "text-ink text-[clamp(1.5rem,4.2vw,2.6rem)]"
              }`}
            >
              <Figure target={s.n} play={play} delay={i * 160} />
            </span>
            <span
              className={`max-w-[26ch] text-[13px] leading-snug sm:text-[14px] ${
                last ? "text-ink" : "text-faint"
              }`}
            >
              {s.label}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

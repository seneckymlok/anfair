"use client";

/** The product's central moment, playing itself.
 *
 * The old hero proved Anfair could find a broken website. This one shows what
 * that is *for*: a company, a number, a reason, and three buttons. It is the
 * screen the team actually lives in, rendered at rest.
 *
 * Self-playing rather than clickable, because the page has to work before
 * anybody has an account -- and a hero that invites a click it cannot honour
 * is worse than one that simply performs. The loop dwells on the card, taps an
 * answer, and deals the next one, so a visitor who watches for ten seconds has
 * seen the whole rhythm of the job.
 *
 * The company is masked and the number is a reserved non-routable range. A
 * landing page that printed a working Slovak number would send strangers to
 * somebody's shop.
 */

import { useEffect, useRef, useState } from "react";
import { QUEUE_CARD } from "@/components/marketing/demoData";
import type { Lang } from "@/lib/landing-copy";

export function QueueCard({ lang }: { lang: Lang }) {
  const reasons = QUEUE_CARD.reasons[lang];
  const actions = QUEUE_CARD.actions[lang];

  // Which button is lit, and whether the card is mid-deal. -1 is at rest.
  const [pressed, setPressed] = useState(-1);
  const [dealing, setDealing] = useState(false);
  const [dealt, setDealt] = useState(0);
  const timers = useRef<ReturnType<typeof setTimeout>[]>([]);

  useEffect(() => {
    if (
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches
    ) {
      return; // at rest, permanently: the card still reads as the product
    }

    const run = () => {
      // Long enough to read the reason before anything moves.
      timers.current.push(
        setTimeout(() => setPressed(2), 2600),
        setTimeout(() => {
          setDealing(true);
          setPressed(-1);
        }, 3400),
        setTimeout(() => {
          setDealt((n) => n + 1);
          setDealing(false);
          run();
        }, 4000),
      );
    };
    run();
    return () => {
      timers.current.forEach(clearTimeout);
      timers.current = [];
    };
  }, []);

  return (
    <div className="relative">
      {/* The stack behind the card: there is always a next one. */}
      <div
        aria-hidden
        className="absolute inset-x-3 -bottom-2 h-full rounded-[22px] border border-edge/60 bg-surface/40"
      />
      <div
        aria-hidden
        className="absolute inset-x-6 -bottom-4 h-full rounded-[22px] border border-edge/40 bg-surface/20"
      />

      <div
        className={`relative rounded-[22px] border border-edge bg-surface p-7 transition-all duration-500 ${
          dealing ? "translate-y-2 opacity-0" : "translate-y-0 opacity-100"
        }`}
        key={dealt}
      >
        <p className="font-mono text-[11px] uppercase tracking-[0.18em] text-faint">
          {QUEUE_CARD.town}
        </p>
        <h3 className="mt-2 font-serif text-[26px] leading-tight tracking-tight text-ink">
          {QUEUE_CARD.name}
        </h3>

        <p className="mt-5 font-serif text-[30px] tracking-tight text-lime-strong">
          {QUEUE_CARD.phone}
        </p>

        <ul className="mt-5 space-y-1.5 border-t border-edge/70 pt-4">
          {reasons.map((r) => (
            <li key={r} className="flex items-start gap-2.5 text-[13.5px] text-muted">
              <span className="mt-[7px] h-1 w-1 shrink-0 rounded-full bg-lime" />
              {r}
            </li>
          ))}
        </ul>

        <div className="mt-6 flex flex-wrap gap-2">
          {actions.map((a, i) => (
            <span
              key={a}
              className={`rounded-full px-3.5 py-2 text-[12.5px] transition-all duration-300 ${
                i === 2
                  ? pressed === 2
                    ? "scale-[0.97] bg-lime-strong font-semibold text-bg"
                    : "bg-ink font-semibold text-bg"
                  : "border border-edge text-faint"
              }`}
            >
              {a}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}

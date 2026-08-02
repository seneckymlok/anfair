"use client";

import { useEffect, useReducer } from "react";

/* The signature. One cold email, drafted live: the generic flattery gets
   written, flagged as unverifiable, and struck out; then the real message
   assembles, each hard fact lighting up with the source it was pulled from.
   Every claim on screen is one Anfair can actually source — that is the entire
   product, shown rather than described. */

type Facts = {
  slop: number; // generic lines revealed (0..2)
  struck: boolean; // slop crossed out + flagged
  real: boolean; // switched to the verified draft
  lines: number; // verified lines revealed (0..4)
  chips: number; // source chips stamped (0..3)
  verdict: boolean; // final validation stamp
};

const EMPTY: Facts = {
  slop: 0,
  struck: false,
  real: false,
  lines: 0,
  chips: 0,
  verdict: false,
};

// The resting state a static viewer (reduced motion) should see: the finished,
// fully-verified draft. No slop, all chips, validated.
const RESTING: Facts = { slop: 0, struck: false, real: true, lines: 4, chips: 3, verdict: true };

type Step = { d: number; set: Partial<Facts> | "reset" };

const SCRIPT: Step[] = [
  { d: 500, set: { slop: 1 } },
  { d: 1200, set: { slop: 2 } },
  { d: 1400, set: { struck: true } },
  { d: 1300, set: { real: true, lines: 0 } },
  { d: 450, set: { lines: 1 } },
  { d: 650, set: { chips: 1 } },
  { d: 750, set: { lines: 2 } },
  { d: 650, set: { chips: 2 } },
  { d: 750, set: { lines: 3 } },
  { d: 650, set: { chips: 3 } },
  { d: 800, set: { lines: 4 } },
  { d: 800, set: { verdict: true } },
  { d: 4200, set: "reset" },
];

function reducer(state: Facts, action: Partial<Facts> | "reset"): Facts {
  return action === "reset" ? EMPTY : { ...state, ...action };
}

const REAL_LINES = [
  { text: "Your revenue grew ", fact: "23%", tail: " last year," },
  { text: "you're putting real budget into Meta ads,", fact: null, tail: "" },
  { text: "but your site scores ", fact: "34/100", tail: " on mobile speed," },
  { text: "so part of that spend never even loads.", fact: null, tail: "" },
];

const CHIPS = [
  "registeruz.sk · 2024 filing",
  "Meta Pixel · detected live",
  "Lighthouse · audited today",
];

export function FactCheckDemo() {
  const [f, dispatch] = useReducer(reducer, EMPTY);

  useEffect(() => {
    const reduce =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduce) {
      // Skip the choreography; show the finished verified draft.
      dispatch(RESTING);
      return;
    }

    let i = 0;
    let timer: ReturnType<typeof setTimeout>;
    const run = () => {
      const step = SCRIPT[i];
      timer = setTimeout(() => {
        dispatch(step.set);
        i = (i + 1) % SCRIPT.length;
        run();
      }, step.d);
    };
    run();
    return () => clearTimeout(timer);
  }, []);

  return (
    <div className="w-full overflow-hidden rounded-2xl border border-edge bg-surface/70 shadow-[0_1px_0_0_rgba(255,255,255,0.04)_inset,0_30px_80px_-40px_rgba(0,0,0,0.9)] backdrop-blur-sm">
      {/* instrument header */}
      <div className="flex items-center justify-between border-b border-edge px-4 py-3">
        <div className="flex items-center gap-2.5">
          <span className="h-2 w-2 rounded-full bg-lime" />
          <span className="font-mono text-[11px] uppercase tracking-[0.14em] text-muted">
            Draft
          </span>
        </div>
        <span className="font-mono text-[11px] text-faint">lens · performance &amp; growth</span>
      </div>

      {/* body */}
      <div className="min-h-[248px] px-5 py-5 font-sans text-[15px] leading-[1.85] text-ink sm:px-6">
        {!f.real ? (
          // ── generic flattery, being rejected ──
          <div className="space-y-1.5">
            <SlopLine show={f.slop >= 1} struck={f.struck}>
              Hi Marek, I&apos;ve been a huge fan of your work for years.
            </SlopLine>
            <SlopLine show={f.slop >= 2} struck={f.struck} caret={f.slop >= 2 && !f.struck}>
              Your company is doing incredible things in the space.
            </SlopLine>
            {f.struck && (
              <p className="stamp pt-2 font-mono text-[11.5px] text-danger">
                2 claims removed · nothing to back them
              </p>
            )}
          </div>
        ) : (
          // ── the verified draft, assembling ──
          <div className="space-y-2.5">
            {REAL_LINES.map((ln, idx) => (
              <div
                key={idx}
                className={`flex flex-wrap items-center gap-x-1 gap-y-1.5 transition-opacity duration-500 ${
                  f.lines > idx ? "opacity-100" : "opacity-0"
                }`}
              >
                <span>
                  {ln.text}
                  {ln.fact && (
                    <mark className="rounded bg-lime/15 px-1 font-medium text-lime-strong">
                      {ln.fact}
                    </mark>
                  )}
                  {ln.tail}
                  {f.lines === idx + 1 && !f.verdict && (
                    <span className="caret ml-0.5 inline-block h-[1.1em] w-[2px] translate-y-[2px] bg-lime" />
                  )}
                </span>
                {idx < 3 && f.chips > idx && (
                  <SourceChip>{CHIPS[idx]}</SourceChip>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* verdict footer */}
      <div className="flex items-center justify-between border-t border-edge px-5 py-3 sm:px-6">
        <span className="font-mono text-[11px] text-faint">
          3 facts checked · <span className="text-muted">3 verified</span> · 0 invented
        </span>
        <span
          className={`flex items-center gap-1.5 font-mono text-[11px] uppercase tracking-[0.12em] transition-opacity duration-500 ${
            f.verdict ? "opacity-100" : "opacity-0"
          }`}
        >
          <span className="flex h-4 w-4 items-center justify-center rounded-full bg-lime text-bg">
            <svg width="9" height="9" viewBox="0 0 12 12" fill="none" aria-hidden="true">
              <path
                d="M2.5 6.5 5 9l4.5-5"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </span>
          <span className="text-lime-strong">Validated</span>
        </span>
      </div>
    </div>
  );
}

function SlopLine({
  children,
  show,
  struck,
  caret = false,
}: {
  children: React.ReactNode;
  show: boolean;
  struck: boolean;
  caret?: boolean;
}) {
  return (
    <p
      className={`t transition-all duration-500 ${
        show ? "opacity-100" : "opacity-0"
      } ${struck ? "text-faint line-through decoration-danger/70" : "text-muted"}`}
    >
      {children}
      {caret && (
        <span className="caret ml-0.5 inline-block h-[1.1em] w-[2px] translate-y-[2px] bg-muted" />
      )}
    </p>
  );
}

function SourceChip({ children }: { children: React.ReactNode }) {
  return (
    <span className="stamp inline-flex items-center gap-1.5 rounded-full border border-lime/30 bg-lime/[0.07] px-2.5 py-0.5 font-mono text-[10.5px] text-lime-strong">
      <svg width="9" height="9" viewBox="0 0 12 12" fill="none" aria-hidden="true">
        <path
          d="M2.5 6.5 5 9l4.5-5"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
      {children}
    </span>
  );
}

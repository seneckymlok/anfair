"use client";

/** The hunt, as a short conversation instead of a guess.
 *
 * A prompt used to go straight to the engine, which filled in whatever it was
 * not told — how many companies to research (which is money), which region,
 * which industry, what makes a lead worth having — and then discarded two of
 * those readings without using them. This asks instead, but only for what is
 * actually missing: a specific prompt still runs in one step.
 *
 * Options are queried from the pool, never invented, and every one carries the
 * number of companies it would match, so no choice here can lead to an empty
 * hunt. There is always a free-text escape, because a fixed list of options is
 * a guess about the question as much as the answer.
 */

import { useState } from "react";
import {
  clarifyHunt,
  type ClarifyResult,
} from "@/app/actions";

type Answers = Record<string, string[]>;

export function HuntFlow({
  onRun,
  running,
}: {
  /** Handed the confirmed criteria; the parent owns the actual submit so the
   * existing runHunt action and its result message stay in one place. */
  onRun: (prompt: string, criteria: Record<string, unknown>) => void;
  running: boolean;
}) {
  const [prompt, setPrompt] = useState("");
  const [answers, setAnswers] = useState<Answers>({});
  const [result, setResult] = useState<ClarifyResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [custom, setCustom] = useState<Record<string, string>>({});

  async function ask(nextAnswers: Answers, carry?: Record<string, unknown>) {
    setBusy(true);
    const res = await clarifyHunt(prompt, nextAnswers, carry);
    setResult(res);
    setBusy(false);
  }

  function reset() {
    setResult(null);
    setAnswers({});
    setCustom({});
  }

  const questions = result?.questions ?? [];
  // Every question needs an answer before moving on — a half-answered round
  // would send the engine back with the same gap and ask again.
  const allAnswered = questions.every((q) => (answers[q.id]?.length ?? 0) > 0);

  return (
    <div className="mt-8 w-full max-w-2xl text-left">
      {/* ── the ask ── */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          reset();
          ask({});
        }}
      >
        <div className="t flex items-center gap-2 rounded-[28px] border border-edge bg-surface pl-4 pr-2.5 py-2 shadow-[0_1px_0_0_rgba(255,255,255,0.03)_inset,0_8px_24px_-16px_rgba(0,0,0,0.6)] focus-within:border-edge-2">
          <input
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="Koho má Anfair nájsť?"
            aria-label="Koho má Anfair nájsť"
            className="min-w-0 flex-1 bg-transparent px-1 py-2 text-[15px] outline-none placeholder:text-muted"
          />
          <button
            type="submit"
            disabled={busy || running || prompt.trim().length < 3}
            aria-label="Spustiť prieskum"
            className="t flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-ink text-[15px] font-semibold text-bg hover:bg-white disabled:opacity-40"
          >
            {busy ? "…" : "↑"}
          </button>
        </div>
      </form>

      {result && !result.ok && (
        <p className="mt-3 px-3 text-[13px] text-danger" role="alert">
          {result.message}
        </p>
      )}

      {/* ── questions ── */}
      {result?.ok && questions.length > 0 && (
        <div className="rise mt-4 space-y-3">
          {questions.map((q) => {
            const picked = answers[q.id] ?? [];
            return (
              <fieldset
                key={q.id}
                className="rounded-2xl border border-edge bg-surface px-4 py-3.5"
              >
                <legend className="sr-only">{q.question}</legend>
                <p className="text-[11px] font-medium uppercase tracking-wide text-muted">
                  {q.header}
                </p>
                <p className="mt-0.5 text-[14px] text-ink">{q.question}</p>
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {q.options.map((o) => {
                    const on = picked.includes(o.value);
                    return (
                      <button
                        key={o.value}
                        type="button"
                        aria-pressed={on}
                        onClick={() =>
                          setAnswers((prev) => {
                            const cur = prev[q.id] ?? [];
                            const next = q.multi_select
                              ? cur.includes(o.value)
                                ? cur.filter((v) => v !== o.value)
                                : [...cur, o.value]
                              : [o.value];
                            return { ...prev, [q.id]: next };
                          })
                        }
                        className={`t rounded-full border px-2.5 py-1 text-[12.5px] ${
                          on
                            ? "border-transparent bg-ink text-bg"
                            : "border-edge text-muted hover:border-edge-2 hover:text-ink"
                        }`}
                      >
                        {o.label}
                        {o.count != null && (
                          <span
                            className={`ml-1.5 tabular-nums ${on ? "opacity-60" : "opacity-70"}`}
                          >
                            {o.count.toLocaleString("sk-SK")}
                          </span>
                        )}
                      </button>
                    );
                  })}
                </div>

                {/* Always an escape hatch. For the count question it is a
                    number; elsewhere it is a phrase folded back into the
                    prompt, since a free-typed industry is not a NACE code and
                    pretending otherwise would filter on nothing. */}
                <div className="mt-2.5 flex items-center gap-2">
                  <input
                    value={custom[q.id] ?? ""}
                    onChange={(e) =>
                      setCustom((p) => ({ ...p, [q.id]: e.target.value }))
                    }
                    onKeyDown={(e) => {
                      if (e.key !== "Enter") return;
                      e.preventDefault();
                      const v = (custom[q.id] ?? "").trim();
                      if (!v) return;
                      if (q.id === "count") {
                        setAnswers((p) => ({ ...p, [q.id]: [v] }));
                      } else {
                        setPrompt((p) => `${p} ${v}`.trim());
                        setAnswers((p) => ({ ...p, [q.id]: [v] }));
                      }
                    }}
                    placeholder={
                      q.id === "count" ? "vlastný počet…" : "iné, napíšte vlastné…"
                    }
                    inputMode={q.id === "count" ? "numeric" : "text"}
                    aria-label={`Vlastná odpoveď: ${q.header}`}
                    className="min-w-0 flex-1 rounded-lg border border-edge bg-bg/40 px-2.5 py-1 text-[12.5px] outline-none placeholder:text-muted focus:border-edge-2"
                  />
                </div>
              </fieldset>
            );
          })}

          <div className="flex items-center gap-3 px-1">
            <button
              type="button"
              disabled={busy || !allAnswered}
              onClick={() => ask(answers, result?.criteria)}
              className="t rounded-full bg-ink px-4 py-1.5 text-[13px] font-medium text-bg hover:bg-white disabled:opacity-40"
            >
              {busy ? "…" : "Pokračovať"}
            </button>
            <button
              type="button"
              onClick={reset}
              className="t text-[12.5px] text-muted hover:text-ink"
            >
              zrušiť
            </button>
          </div>
        </div>
      )}

      {/* ── confirm: what it will do, and what it will cost ── */}
      {result?.ok && result.ready && result.criteria && (
        <div className="rise mt-4 rounded-2xl border border-edge bg-surface px-4 py-3.5">
          <p className="text-[11px] font-medium uppercase tracking-wide text-muted">
            Pred spustením
          </p>
          <dl className="mt-2 space-y-1 text-[13px]">
            <Row label="Optika" value={result.lensName ?? "—"} />
            <Row
              label={result.criteria.place_resolution === "city" ? "Mesto" : "Región"}
              value={
                result.criteria.place_resolution === "city"
                  ? (result.criteria.city_labels as string[])?.join(", ")
                  : (result.criteria.region_labels as string[])?.join(", ") ||
                    "celé Slovensko"
              }
            />
            {/* A search that widened has to say so. Naming a town that turned
                out to hold too few companies quietly becomes a regional
                search, and the person who typed the town needs to see that
                before they spend credits on it. */}
            {result.criteria.place_resolution === "region" &&
              (result.criteria.widened_from_labels as string[])?.length > 0 && (
                <p className="pt-0.5 text-[12px] text-muted">
                  V meste{" "}
                  {(result.criteria.widened_from_labels as string[]).join(", ")}{" "}
                  nie je dosť neoslovených firiem — hľadá sa v celom kraji.
                </p>
              )}
            <Row
              label="Odvetvie"
              value={
                (result.criteria.nace_labels as string[])?.join(", ") ||
                "bez obmedzenia"
              }
            />
            <Row label="Cieľ" value={`${result.criteria.count} kvalifikovaných leadov`} />
            <Row
              label="V fonde"
              value={`${(result.poolMatches ?? 0).toLocaleString("sk-SK")} neoslovených firiem`}
            />
          </dl>

          {result.estimate && (
            <p className="mt-3 border-t border-edge pt-2.5 text-[12.5px] text-muted">
              Odhad: až {result.estimate.companies} firiem ×{" "}
              {result.estimate.per_company} kr ={" "}
              <span className="text-ink">~{result.estimate.credits} kreditov</span>
              {result.balance != null && ` · zostatok ${result.balance.toLocaleString("sk-SK")}`}
              {result.balance != null && result.estimate.credits > result.balance && (
                <span className="text-danger"> · nemáte dosť kreditov</span>
              )}
            </p>
          )}

          <div className="mt-3 flex items-center gap-3">
            <button
              type="button"
              disabled={running}
              onClick={() => onRun(prompt, result.criteria!)}
              className="t rounded-full bg-lime px-4 py-1.5 text-[13px] font-semibold text-bg hover:bg-lime-strong disabled:opacity-40"
            >
              {running ? "Spúšťam…" : "Spustiť prieskum"}
            </button>
            <button
              type="button"
              onClick={reset}
              className="t text-[12.5px] text-muted hover:text-ink"
            >
              zrušiť
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex gap-3">
      <dt className="w-24 shrink-0 text-muted">{label}</dt>
      <dd className="min-w-0 flex-1 text-ink">{value}</dd>
    </div>
  );
}

"use client";

/** AI talking points, fetched on request and grounded the same way a letter
 * is: nothing here is a claim the model wasn't handed as a measured fact.
 *
 * The free reasons above this (no HTTPS, a stale footer) cost nothing and
 * cover most calls; this is for when somebody wants more to say before
 * dialling, or the free reasons are thin. A real model call, so it is behind
 * a button rather than run on every hand-out -- the queue moves forty times
 * an hour and most of those calls do not need it.
 */

import { useState } from "react";
import { suggestCallBullets } from "@/app/actions";

export function CallPrepBullets({ companyId }: { companyId: string }) {
  const [bullets, setBullets] = useState<string[] | null>(null);
  const [question, setQuestion] = useState<string | null>(null);
  const [answer, setAnswer] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function ask(extraContext?: string) {
    setBusy(true);
    setError(null);
    const result = await suggestCallBullets(companyId, extraContext);
    setBusy(false);
    if (!result.ok) {
      setError(result.message);
      return;
    }
    setBullets(result.bullets);
    setQuestion(result.followUpQuestion);
  }

  if (bullets === null) {
    return (
      <div>
        <button
          disabled={busy}
          onClick={() => void ask()}
          className="t w-full rounded-xl border border-edge px-4 py-2.5 text-[13px] text-muted hover:border-edge-2 hover:text-ink disabled:opacity-40"
        >
          {busy ? "Pripravujem…" : "💡 Navrhni body na hovor"}
        </button>
        {error && <p className="mt-1.5 text-[12px] text-danger">{error}</p>}
      </div>
    );
  }

  return (
    <div className="rounded-xl border border-edge bg-bg px-4 py-3.5">
      <p className="text-[11px] uppercase tracking-wide text-faint">
        Body na hovor
      </p>
      <ul className="mt-2 space-y-1.5">
        {bullets.map((b, i) => (
          <li key={i} className="flex gap-2 text-[13.5px] leading-snug text-ink">
            <span className="mt-[7px] h-1 w-1 shrink-0 rounded-full bg-lime-strong" />
            {b}
          </li>
        ))}
      </ul>

      {question && (
        <div className="mt-3.5 border-t border-edge pt-3">
          <p className="text-[12.5px] leading-snug text-muted">{question}</p>
          <div className="mt-2 flex gap-2">
            <input
              value={answer}
              onChange={(e) => setAnswer(e.target.value)}
              placeholder="Čo si všimla…"
              className="t min-w-0 flex-1 rounded-lg border border-edge bg-surface px-2.5 py-1.5 text-[12.5px] outline-none placeholder:text-faint focus:border-edge-2"
            />
            <button
              disabled={busy || !answer.trim()}
              onClick={() => void ask(answer)}
              className="t shrink-0 rounded-lg border border-edge px-2.5 py-1.5 text-[12px] text-ink hover:border-edge-2 disabled:opacity-40"
            >
              {busy ? "…" : "Prepracovať"}
            </button>
          </div>
        </div>
      )}
      {error && <p className="mt-2 text-[12px] text-danger">{error}</p>}
    </div>
  );
}

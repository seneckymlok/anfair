"use client";

/** One company, one phone number, three answers.
 *
 * A list would be the obvious shape and it is the wrong one: choosing is work,
 * and somebody with an hour and a phone should spend it talking rather than
 * picking. So the queue shows exactly one company and the only decisions on
 * screen are the three things that can come of ringing it.
 *
 * The reason is shown because a queue that just says "call this" gets ignored
 * by the third call. It is also strictly what was measured -- no HTTPS, a
 * stale footer year -- never an adjective somebody would have to defend on the
 * phone.
 */

import { startTransition, useActionState, useState } from "react";
import {
  companyDossier,
  recordCall,
  type ActionState,
  type CallCard as Card,
} from "@/app/actions";
import { CallPrepBullets } from "@/components/call/CallPrepBullets";
import { Dossier, type DossierData } from "@/components/call/Dossier";

function reasons(card: Card): string[] {
  const out: string[] = [];
  if (card.https === false) out.push("web beží bez HTTPS");
  if (card.footer_year) out.push(`v pätičke majú ${card.footer_year}`);
  if (!out.length && card.tech_weak) out.push("web má technické nedostatky");
  if (!out.length) out.push("web sme zatiaľ nehodnotili");
  return out;
}

export function CallCard({
  card,
  onDone,
}: {
  card: Card;
  onDone: () => void;
}) {
  const [note, setNote] = useState("");
  // Loaded on demand rather than with the card: most calls need the three
  // lines already on screen, and fetching a full dossier for every hand-out
  // would slow the queue for the minority that open it.
  const [dossier, setDossier] = useState<DossierData | null>(null);
  const [loadingDossier, setLoadingDossier] = useState(false);
  const [state, action, pending] = useActionState<ActionState | null, FormData>(
    async (prev, fd) => {
      const result = await recordCall(prev, fd);
      if (result.ok) onDone();
      return result;
    },
    null,
  );

  function answer(outcome: string) {
    const fd = new FormData();
    fd.set("attempt_id", card.attempt_id);
    fd.set("company_id", card.company_id);
    fd.set("outcome", outcome);
    fd.set("note", note);
    startTransition(() => action(fd));
  }

  return (
    <div className="mx-auto w-full max-w-lg">
      <div className="rounded-3xl border border-edge bg-surface p-7 text-center">
        <h2 className="font-serif text-[26px] leading-tight tracking-tight">
          {card.name}
        </h2>
        {card.municipality && (
          <p className="mt-1 text-[13px] text-faint">{card.municipality}</p>
        )}

        {/* The phone is the point of the screen, so it is the biggest thing on
            it and it dials on a tap rather than asking to be copied. */}
        {card.phone ? (
          <a
            href={`tel:${card.phone.replace(/\s/g, "")}`}
            className="t mt-6 block font-serif text-[34px] tracking-tight text-ink hover:text-white"
          >
            {card.phone}
          </a>
        ) : (
          <p className="mt-6 text-[15px] text-faint">číslo nemáme</p>
        )}

        <div className="mt-6 rounded-2xl border border-edge bg-bg px-4 py-3 text-left">
          <p className="text-[11px] uppercase tracking-wide text-faint">
            Prečo práve oni
          </p>
          <ul className="mt-1.5 space-y-0.5">
            {reasons(card).map((r) => (
              <li key={r} className="text-[13.5px] text-ink">
                {r}
              </li>
            ))}
          </ul>
          {card.website_url && (
            <a
              href={card.website_url}
              target="_blank"
              rel="noreferrer noopener"
              className="t mt-2 inline-block text-[12.5px] text-faint underline hover:text-ink"
            >
              pozrieť ich web
            </a>
          )}
        </div>

        {dossier ? (
          <div className="mt-4 rounded-2xl border border-edge bg-bg p-4">
            <Dossier data={dossier} />
            <button
              onClick={() => setDossier(null)}
              className="t mt-3 text-[12.5px] text-faint hover:text-ink"
            >
              skryť
            </button>
          </div>
        ) : (
          <button
            disabled={loadingDossier}
            onClick={async () => {
              setLoadingDossier(true);
              try {
                setDossier((await companyDossier(card.company_id)) as DossierData);
              } finally {
                setLoadingDossier(false);
              }
            }}
            className="t mt-4 w-full rounded-xl border border-edge px-4 py-2.5 text-[13px] text-muted hover:border-edge-2 hover:text-ink disabled:opacity-40"
          >
            {loadingDossier ? "…" : "Celá analýza"}
          </button>
        )}

        <div className="mt-3">
          <CallPrepBullets companyId={card.company_id} />
        </div>

        <input
          value={note}
          onChange={(e) => setNote(e.target.value)}
          placeholder="poznámka (nepovinné)"
          className="t mt-3 w-full rounded-xl border border-edge bg-bg px-3.5 py-2.5 text-[13.5px] outline-none placeholder:text-faint focus:border-edge-2"
        />
      </div>

      <div className="mt-4 grid grid-cols-2 gap-2.5">
        <button
          disabled={pending}
          onClick={() => answer("no_answer")}
          className="t rounded-2xl border border-edge bg-surface px-4 py-4 text-[14px] font-medium hover:border-edge-2 disabled:opacity-40"
        >
          Nedvíhajú
        </button>
        <button
          disabled={pending}
          onClick={() => answer("not_interested")}
          className="t rounded-2xl border border-edge bg-surface px-4 py-4 text-[14px] font-medium text-faint hover:border-edge-2 hover:text-ink disabled:opacity-40"
        >
          Nemajú záujem
        </button>
        <button
          disabled={pending}
          onClick={() => answer("interested")}
          className="t col-span-2 rounded-2xl bg-ink px-4 py-4 text-[15px] font-semibold text-bg hover:bg-white disabled:opacity-40"
        >
          Majú záujem →
        </button>
      </div>

      {state && !state.ok && (
        <p className="mt-3 text-center text-[13px] text-danger">{state.message}</p>
      )}
      <p className="mt-3 text-center text-[12px] text-faint">
        „Nedvíhajú" firmu nezahodí — vráti sa o dva dni.
      </p>
    </div>
  );
}

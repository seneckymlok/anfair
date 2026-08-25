"use client";

/** The companies somebody is working, and the one button this all exists for.
 *
 * Deliberately not the library. /kniha shows every lead in the organisation
 * with filters, folders, a dossier and a letter -- everything you could want
 * once. This shows what somebody said yes to on the phone and the single next
 * thing to do about it, which is what they need forty times a week.
 */

import { startTransition, useActionState, useState } from "react";
import { deleteLead, markWon, type ActionState } from "@/app/actions";
import { Confetti } from "@/components/call/Confetti";

export type MyLead = {
  id: string;
  status: string;
  updated_at: string;
  company: { name: string; municipality: string | null } | null;
  phone: string | null;
};

const STATUS_LABEL: Record<string, string> = {
  interested: "má záujem",
  contacted: "oslovená",
  replied: "odpovedali",
  won: "klient",
  lost: "nevyšlo",
};

export function MyLeads({ leads }: { leads: MyLead[] }) {
  const [celebrating, setCelebrating] = useState(false);
  // Which lead is asking to be confirmed. Deleting takes everything with it
  // and cannot be undone, so it costs two clicks -- but the second one is
  // right there, not behind a modal that stops the rest of the page.
  const [confirming, setConfirming] = useState<string | null>(null);
  const [, removeAction, removing] = useActionState<ActionState | null, FormData>(
    deleteLead,
    null,
  );
  const [, action, pending] = useActionState<ActionState | null, FormData>(
    async (prev, fd) => {
      const result = await markWon(prev, fd);
      if (result.ok) {
        setCelebrating(true);
        // A short, quiet chime built from an oscillator: no audio file to
        // ship, and nothing plays until somebody actually wins.
        try {
          const Ctx =
            window.AudioContext ||
            (window as unknown as { webkitAudioContext: typeof AudioContext })
              .webkitAudioContext;
          const ctx = new Ctx();
          [0, 0.12, 0.24].forEach((at, i) => {
            const osc = ctx.createOscillator();
            const gain = ctx.createGain();
            osc.frequency.value = [523.25, 659.25, 783.99][i];
            gain.gain.setValueAtTime(0.0001, ctx.currentTime + at);
            gain.gain.exponentialRampToValueAtTime(0.18, ctx.currentTime + at + 0.02);
            gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + at + 0.3);
            osc.connect(gain).connect(ctx.destination);
            osc.start(ctx.currentTime + at);
            osc.stop(ctx.currentTime + at + 0.32);
          });
        } catch {
          // No audio permission, or no audio at all. The confetti and the
          // status change carry the moment on their own.
        }
      }
      return result;
    },
    null,
  );

  const open = leads.filter((l) => l.status !== "won" && l.status !== "lost");
  const won = leads.filter((l) => l.status === "won");

  if (!leads.length) {
    return (
      <div className="py-20 text-center">
        <p className="font-serif text-[22px]">Zatiaľ nič.</p>
        <p className="mx-auto mt-2 max-w-xs text-[13.5px] leading-relaxed text-faint">
          Firmy, ktoré na telefóne prejavia záujem, sa objavia tu.
        </p>
      </div>
    );
  }

  return (
    <>
      {celebrating && <Confetti onDone={() => setCelebrating(false)} />}

      {won.length > 0 && (
        <p className="mb-6 text-center text-[13px] text-faint">
          získaných klientov: <span className="text-ink">{won.length}</span>
        </p>
      )}

      <div className="space-y-3">
        {open.map((lead) => (
          <div
            key={lead.id}
            className="rounded-2xl border border-edge bg-surface p-5"
          >
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h3 className="font-serif text-[19px] tracking-tight">
                {lead.company?.name ?? "—"}
              </h3>
              <span className="text-[12px] text-faint">
                {STATUS_LABEL[lead.status] ?? lead.status}
              </span>
            </div>
            {lead.company?.municipality && (
              <p className="mt-0.5 text-[12.5px] text-faint">
                {lead.company.municipality}
              </p>
            )}
            {lead.phone && (
              <a
                href={`tel:${lead.phone.replace(/\s/g, "")}`}
                className="t mt-2 inline-block text-[15px] text-ink hover:text-white"
              >
                {lead.phone}
              </a>
            )}

            <form
              action={(fd) => startTransition(() => action(fd))}
              className="mt-4"
            >
              <input type="hidden" name="lead_id" value={lead.id} />
              <button
                disabled={pending}
                className="t w-full rounded-2xl bg-ink px-4 py-3.5 text-[15px] font-semibold text-bg hover:bg-white disabled:opacity-40"
              >
                🎉 Je to klient!
              </button>
            </form>

            {confirming === lead.id ? (
              <div className="mt-3 flex items-center justify-end gap-3 text-[12.5px]">
                <span className="text-faint">Naozaj zmazať?</span>
                <form
                  action={(fd) => startTransition(() => removeAction(fd))}
                >
                  <input type="hidden" name="lead_id" value={lead.id} />
                  <button
                    disabled={removing}
                    className="t text-danger hover:underline disabled:opacity-40"
                  >
                    Áno, zmazať
                  </button>
                </form>
                <button
                  onClick={() => setConfirming(null)}
                  className="t text-faint hover:text-ink"
                >
                  Späť
                </button>
              </div>
            ) : (
              <button
                onClick={() => setConfirming(lead.id)}
                className="t mt-3 block w-full text-right text-[12.5px] text-faint hover:text-ink"
              >
                Zmazať
              </button>
            )}
          </div>
        ))}
      </div>

      {won.length > 0 && (
        <div className="mt-8">
          <p className="text-[11px] uppercase tracking-wide text-faint">
            Získané
          </p>
          <div className="mt-2 space-y-1.5">
            {won.map((lead) => (
              <p key={lead.id} className="text-[13.5px] text-muted">
                {lead.company?.name ?? "—"}
              </p>
            ))}
          </div>
        </div>
      )}
    </>
  );
}

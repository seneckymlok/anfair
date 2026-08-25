"use client";

/** The companies somebody is working, and the one button this all exists for.
 *
 * Deliberately not the library's own list view. /kniha filters, sorts and
 * groups every lead in the organisation; this is a short list of what one
 * person is holding right now, which is what they need forty times a week.
 *
 * Clicking a card opens the same detail panel Knižnica uses -- pinned note,
 * full history, the dossier -- so "richer notes" did not need a second
 * note-taking surface built for this page specifically.
 */

import { startTransition, useActionState, useState } from "react";
import { deleteLead, markWon, type ActionState } from "@/app/actions";
import { Confetti } from "@/components/call/Confetti";
import { LeadDetailDrawer } from "@/components/library/LeadDetailDrawer";
import type { LibraryLead } from "@/components/library/Library";

/** A LibraryLead plus what this page's own card needs to show without
 * opening the drawer: the phone (why anyone is here) and the town (context
 * while dialling). A structural superset, so it can be handed to
 * LeadDetailDrawer wherever a LibraryLead is expected. */
export type MyLead = LibraryLead & {
  company: (LibraryLead["company"] & { municipality: string | null }) | null;
  phone: string | null;
};

const STATUS_LABEL: Record<string, string> = {
  new: "nová",
  interested: "má záujem",
  contacted: "oslovená",
  replied: "odpovedali",
  won: "klient",
  lost: "nevyšlo",
};

export function MyLeads({
  leads,
  currentUserId,
}: {
  leads: MyLead[];
  currentUserId: string;
}) {
  const [celebrating, setCelebrating] = useState(false);
  const [confirming, setConfirming] = useState<string | null>(null);
  const [openLead, setOpenLead] = useState<MyLead | null>(null);
  const [, removeAction, removing] = useActionState<ActionState | null, FormData>(
    deleteLead,
    null,
  );
  const [, action, pending] = useActionState<ActionState | null, FormData>(
    async (prev, fd) => {
      const result = await markWon(prev, fd);
      if (result.ok) {
        setCelebrating(true);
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
      {openLead && (
        <LeadDetailDrawer
          lead={openLead}
          currentUserId={currentUserId}
          onClose={() => setOpenLead(null)}
        />
      )}

      {won.length > 0 && (
        <p className="mb-6 text-center text-[13px] text-faint">
          získaných klientov: <span className="text-ink">{won.length}</span>
        </p>
      )}

      <div className="space-y-3">
        {open.map((lead) => (
          <div
            key={lead.id}
            className="t rounded-2xl border border-edge bg-surface p-5 hover:border-edge-2"
          >
            {/* The card itself opens the panel; the buttons inside stop that
                click from reaching it, so a fast "🎉" tap never has to fight
                a note editor for focus. */}
            <button
              onClick={() => setOpenLead(lead)}
              className="t w-full text-left"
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
              {lead.notes && (
                <p className="mt-2 line-clamp-2 rounded-lg bg-bg/60 px-2.5 py-1.5 text-[12.5px] leading-snug text-muted">
                  {lead.notes}
                </p>
              )}
            </button>

            {lead.phone && (
              <a
                href={`tel:${lead.phone.replace(/\s/g, "")}`}
                onClick={(e) => e.stopPropagation()}
                className="t mt-2 inline-block text-[15px] text-ink hover:text-white"
              >
                {lead.phone}
              </a>
            )}

            <div className="mt-3 flex items-center justify-between gap-2">
              <button
                onClick={() => setOpenLead(lead)}
                className="t text-[12.5px] text-faint hover:text-ink"
              >
                {lead.notes ? "Upraviť poznámku" : "+ Pridať poznámku"}
              </button>
              {confirming === lead.id ? (
                <div className="flex items-center gap-3 text-[12.5px]">
                  <span className="text-faint">Naozaj?</span>
                  <form action={(fd) => startTransition(() => removeAction(fd))}>
                    <input type="hidden" name="lead_id" value={lead.id} />
                    <button
                      disabled={removing}
                      className="t text-danger hover:underline disabled:opacity-40"
                    >
                      Zmazať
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
                  className="t text-[12.5px] text-faint hover:text-ink"
                >
                  Zmazať
                </button>
              )}
            </div>

            <form
              action={(fd) => startTransition(() => action(fd))}
              className="mt-3"
            >
              <input type="hidden" name="lead_id" value={lead.id} />
              <button
                disabled={pending}
                className="t w-full rounded-2xl bg-ink px-4 py-3.5 text-[15px] font-semibold text-bg hover:bg-white disabled:opacity-40"
              >
                🎉 Je to klient!
              </button>
            </form>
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
              <button
                key={lead.id}
                onClick={() => setOpenLead(lead)}
                className="t block w-full text-left text-[13.5px] text-muted hover:text-ink"
              >
                {lead.company?.name ?? "—"}
              </button>
            ))}
          </div>
        </div>
      )}
    </>
  );
}

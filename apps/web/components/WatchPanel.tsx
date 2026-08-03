"use client";

import { useActionState, useState } from "react";
import {
  createWatch,
  deleteWatch,
  setWatchStatus,
  type ActionState,
} from "@/app/actions";
import { daysAgoLabel } from "@/lib/findings";

export type WatchCard = {
  id: string;
  prompt: string;
  status: string;
  max_leads_per_day: number;
  leads_created: number;
  last_run_at: string | null;
  created_at: string;
  lens_name: string | null;
};

function lastRunLabel(iso: string | null): string {
  if (!iso) return "ešte nekontrolovala";
  const minutes = Math.floor((Date.now() - +new Date(iso)) / 60_000);
  if (minutes < 1) return "kontrolovala pred chvíľou";
  if (minutes < 60) return `kontrolovala pred ${minutes} min`;
  if (minutes < 1440) return `kontrolovala pred ${Math.floor(minutes / 60)} h`;
  return `kontrolovala ${daysAgoLabel(iso)}`;
}

/** One control that submits a hidden field. Each gets its own form so a
 * pending pause never blocks a delete on another card. */
function WatchButton({
  action,
  watchId,
  label,
  extra,
  tone = "text-muted",
  confirmText,
}: {
  action: (s: ActionState | null, f: FormData) => Promise<ActionState>;
  watchId: string;
  label: string;
  extra?: Record<string, string>;
  tone?: string;
  confirmText?: string;
}) {
  const [, submit, pending] = useActionState<ActionState | null, FormData>(
    action,
    null,
  );
  return (
    <form
      action={submit}
      onSubmit={(e) => {
        if (confirmText && !confirm(confirmText)) e.preventDefault();
      }}
    >
      <input type="hidden" name="watch_id" value={watchId} />
      {Object.entries(extra ?? {}).map(([k, v]) => (
        <input key={k} type="hidden" name={k} value={v} />
      ))}
      <button
        disabled={pending}
        className={`t rounded-full border border-edge px-3 py-1.5 text-[12px] font-medium hover:border-edge-2 hover:text-ink disabled:opacity-40 ${tone}`}
      >
        {pending ? "…" : label}
      </button>
    </form>
  );
}

function NewWatchForm({ onDone }: { onDone: () => void }) {
  const [state, submit, pending] = useActionState<ActionState | null, FormData>(
    async (prev, form) => {
      const result = await createWatch(prev, form);
      if (result.ok) onDone();
      return result;
    },
    null,
  );
  return (
    <form action={submit} className="rounded-2xl border border-edge bg-bg/40 p-4">
      <label className="block">
        <span className="text-[13px] text-muted">Čo má stráž sledovať?</span>
        <textarea
          name="prompt"
          rows={2}
          required
          placeholder="Slovenské IT firmy, ktoré vyhrajú verejnú zákazku a majú slabý web"
          className="t mt-1.5 w-full resize-none rounded-xl border border-edge bg-surface px-3.5 py-2.5 text-[14px] outline-none placeholder:text-faint focus:border-edge-2"
        />
      </label>
      <div className="mt-3 flex flex-wrap items-center gap-4">
        <label className="flex items-center gap-2 text-[13px] text-muted">
          Najviac
          <input
            name="max_leads_per_day"
            type="number"
            min={1}
            max={25}
            defaultValue={5}
            className="t w-16 rounded-lg border border-edge bg-surface px-2 py-1.5 text-center text-[13px] outline-none focus:border-edge-2"
          />
          leadov denne
        </label>
        <button
          disabled={pending}
          className="t rounded-full bg-ink px-4 py-2 text-[13px] font-semibold text-bg hover:bg-white disabled:opacity-40"
        >
          {pending ? "Zakladám…" : "Spustiť stráž"}
        </button>
        <button
          type="button"
          onClick={onDone}
          className="t text-[13px] text-faint hover:text-ink"
        >
          Zrušiť
        </button>
      </div>
      {state && !state.ok && (
        <p className="mt-2 text-[13px] text-danger">{state.message}</p>
      )}
      <p className="mt-3 text-[12px] leading-relaxed text-faint">
        Stráž sa ozve len vtedy, keď firma naozaj niečo vyhrá. V pokojný deň
        mlčí, a to je správne. Vytvorenie stojí 1 kredit, každý nájdený lead
        potom toľko, čo bežný prieskum.
      </p>
    </form>
  );
}

/** Standing rules, and the one place the user can see that the system works
 * without them. A watch with zero leads on a quiet week is not broken, so the
 * card always says when it last looked. */
export function WatchPanel({ watches }: { watches: WatchCard[] }) {
  const [creating, setCreating] = useState(false);

  return (
    <section className="mt-14">
      <div className="mb-4 flex items-baseline justify-between px-1">
        <h2 className="font-serif text-2xl text-ink">Stráže</h2>
        {!creating && (
          <button
            onClick={() => setCreating(true)}
            className="t text-[13px] text-lime-strong hover:text-lime"
          >
            + Nová stráž
          </button>
        )}
      </div>

      {creating && (
        <div className="mb-4">
          <NewWatchForm onDone={() => setCreating(false)} />
        </div>
      )}

      {watches.length === 0 && !creating && (
        <div className="rounded-2xl border border-dashed border-edge px-5 py-6">
          <p className="text-[14px] text-muted">
            Zatiaľ nemáte žiadnu stráž.
          </p>
          <p className="mt-2 text-[13px] leading-relaxed text-faint">
            Stráž je uložené pravidlo, ktoré beží aj keď tu nie ste. Každých
            30 minút sa pozrie, ktoré firmy práve vyhrali verejnú zákazku, a tie
            zodpovedajúce vášmu zadaniu sama preskúma.
          </p>
        </div>
      )}

      <ul className="space-y-3">
        {watches.map((w) => {
          const paused = w.status === "paused";
          return (
            <li
              key={w.id}
              className={`rounded-2xl border px-5 py-4 ${
                paused ? "border-edge bg-bg/20" : "border-edge bg-surface"
              }`}
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span
                      className={`inline-block h-2 w-2 shrink-0 rounded-full ${
                        paused ? "bg-faint" : "bg-lime"
                      }`}
                    />
                    <span className="text-[12px] uppercase tracking-wide text-faint">
                      {paused ? "pozastavená" : "aktívna"}
                    </span>
                    {w.lens_name && (
                      <span className="text-[12px] text-faint">
                        · {w.lens_name}
                      </span>
                    )}
                  </div>
                  <p
                    className={`mt-1.5 text-[15px] ${paused ? "text-muted" : "text-ink"}`}
                  >
                    {w.prompt}
                  </p>
                  <p className="mt-1 text-[12.5px] text-faint">
                    {w.leads_created}{" "}
                    {w.leads_created === 1
                      ? "lead"
                      : w.leads_created < 5
                        ? "leady"
                        : "leadov"}{" "}
                    · najviac {w.max_leads_per_day} denne ·{" "}
                    {lastRunLabel(w.last_run_at)}
                  </p>
                </div>

                <div className="flex shrink-0 items-center gap-2">
                  <WatchButton
                    action={setWatchStatus}
                    watchId={w.id}
                    label={paused ? "Spustiť" : "Pozastaviť"}
                    extra={{ to_status: paused ? "active" : "paused" }}
                    tone={paused ? "text-lime-strong" : "text-muted"}
                  />
                  <WatchButton
                    action={deleteWatch}
                    watchId={w.id}
                    label="Zmazať"
                    tone="text-faint"
                    confirmText="Zmazať túto stráž? Leady, ktoré už priniesla, zostanú."
                  />
                </div>
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

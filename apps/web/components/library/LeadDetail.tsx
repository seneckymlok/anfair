"use client";

/** One company, everything known about it, and the next action.
 *
 * The dossier is fetched here rather than handed down from the page, so moving
 * the cursor through a few hundred rows costs one small query per selection
 * instead of loading every lead's scrape results, drafts and contacts up front.
 * The list stays instant; the panel fills in.
 *
 * Order is the argument: who they are, the one thing to remember (pinned), what
 * to do next (label), what we know (findings), then the record of what has
 * happened. A note you must scroll past evidence to find is a note nobody
 * writes.
 */

import { startTransition, useActionState, useEffect, useState } from "react";
import { supabaseBrowser } from "@/lib/supabase/client";
import {
  addLeadNote,
  claimLead,
  savePinnedNote,
  updateLeadStatus,
  type ActionState,
} from "@/app/actions";
import {
  daysAgoLabel,
  deriveFindings,
  SIGNAL_LABELS,
  STATUS_LABELS,
  type AwardRow,
  type ContactRow,
  type Finding,
  type ScrapeJobRow,
} from "@/lib/findings";
import { TODO_LABELS, type TodoReason } from "@/lib/queue";
import type { LibraryLead } from "@/components/library/Library";

/** The legal next stages, matching LEAD_TRANSITIONS on the server. The keyboard
 * binds 1..n to whatever this returns for the selected lead, so the numbers
 * always mean something valid rather than a fixed map that half-fails. */
const NEXT: Record<string, { to: string; label: string; tone?: string }[]> = {
  new: [{ to: "contacted", label: "Oslovený" }],
  queued: [{ to: "contacted", label: "Oslovený" }],
  needs_manual_review: [{ to: "contacted", label: "Oslovený" }],
  contacted: [
    { to: "replied", label: "Odpovedal" },
    { to: "lost", label: "Bez odpovede" },
  ],
  replied: [
    { to: "interested", label: "Má záujem" },
    { to: "lost", label: "Stratený" },
  ],
  interested: [
    { to: "won", label: "Získaný" },
    { to: "lost", label: "Stratený" },
  ],
  lost: [{ to: "contacted", label: "Osloviť znova" }],
  won: [],
  do_not_contact: [],
};

const TONE: Record<Finding["tone"], string> = {
  hit: "text-lime-strong",
  info: "text-ink/90",
  miss: "text-muted",
};

type Dossier = {
  scrape_jobs: ScrapeJobRow[];
  contacts: ContactRow[];
  award: AwardRow | null;
  events: {
    id: string;
    from_status: string | null;
    to_status: string | null;
    note: string | null;
    created_at: string;
  }[];
  draft: { draft_text: string; model: string } | null;
};

export function LeadDetail({
  lead,
  todo,
  currentUserId,
  folders = [],
  onClose,
}: {
  lead: LibraryLead;
  todo?: TodoReason;
  currentUserId: string;
  /** The folders this company is filed in, with whether each is still holding
   * it out of the way. Now that filing removes a row from Nezaradené, "where
   * did this go" has to be answerable from the company itself -- otherwise the
   * only way to find out is to open every folder in turn.
   *
   * Optional because Moje opens this same panel in a drawer, and filing is not
   * a thing that screen does -- it works the leads one person has taken, and
   * the library's grouping is not part of that job. */
  folders?: { id: string; name: string; woken: boolean }[];
  onClose: () => void;
}) {
  const [dossier, setDossier] = useState<Dossier | null>(null);
  const [, statusAction, movingStatus] = useActionState<
    ActionState | null,
    FormData
  >(updateLeadStatus, null);
  const steps = NEXT[lead.status] ?? [];
  const mine = lead.assigned_to === currentUserId;
  const takenByOther = Boolean(lead.assigned_to) && !mine;

  useEffect(() => {
    let live = true;
    setDossier(null);
    const supabase = supabaseBrowser();
    (async () => {
      const [jobs, contacts, events, drafts, awards] = await Promise.all([
        supabase
          .from("scrape_jobs")
          .select("scraper_key, status, result, finished_at")
          .eq("lead_id", lead.id),
        lead.company
          ? supabase
              .from("contacts")
              .select("kind, value, role, source_kind, source_url, confidence")
              .eq("company_id", lead.company.id)
          : Promise.resolve({ data: [] }),
        supabase
          .from("lead_events")
          .select("id, from_status, to_status, note, created_at")
          .eq("lead_id", lead.id)
          .order("created_at", { ascending: false }),
        supabase
          .from("drafts")
          .select("draft_text, model, created_at")
          .eq("lead_id", lead.id)
          .order("created_at", { ascending: false })
          .limit(1),
        lead.company
          ? supabase
              .from("procurement_awards")
              .select(
                "notice_number, buyer_name, title, amount, currency, publication_date, source_url",
              )
              .eq("winner_ico", lead.company.ico)
              .order("publication_date", { ascending: false })
              .limit(1)
          : Promise.resolve({ data: [] }),
      ]);
      if (!live) return;
      setDossier({
        scrape_jobs: (jobs.data ?? []) as ScrapeJobRow[],
        contacts: (contacts.data ?? []) as ContactRow[],
        award: ((awards.data ?? [])[0] ?? null) as AwardRow | null,
        events: (events.data ?? []) as Dossier["events"],
        draft: ((drafts.data ?? [])[0] ?? null) as Dossier["draft"],
      });
    })();
    return () => {
      live = false;
    };
  }, [lead.id, lead.company]);

  // 1..n label the lead through its own legal transitions.
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      const el = e.target as HTMLElement | null;
      if (
        el &&
        (el.tagName === "INPUT" ||
          el.tagName === "TEXTAREA" ||
          el.isContentEditable)
      )
        return;
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      const n = Number(e.key);
      if (!Number.isInteger(n) || n < 1 || n > steps.length) return;
      e.preventDefault();
      const fd = new FormData();
      fd.set("lead_id", lead.id);
      fd.set("to_status", steps[n - 1].to);
      startTransition(() => statusAction(fd));
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [lead.id, steps, statusAction]);

  const findings =
    dossier && lead.company
      ? deriveFindings(lead.company, dossier.scrape_jobs, dossier.award)
      : [];
  const max = lead.lens
    ? Object.values(lead.lens.signal_weights).reduce((a, b) => a + b, 0)
    : null;
  // Heaviest-weighted first, so the strongest reason reads first.
  const weights = lead.lens?.signal_weights ?? {};
  const passed = Object.entries(lead.signals ?? {})
    .filter(([, v]) => v)
    .map(([k]) => k)
    .sort((a, b) => (weights[b] ?? 0) - (weights[a] ?? 0));

  return (
    <div className="scroll-y min-h-0 flex-1">
      {/* Left-aligned, not centred: the panel already sits in its own column
          beside the list, and centring a 2xl block inside it opened a dead
          200px gutter against the divider that read as a broken layout. */}
      <div className="max-w-3xl px-6 py-5 xl:px-8">
        {/* ── kto ── */}
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0">
            <h1 className="text-[19px] font-semibold leading-snug text-ink">
              {lead.company?.name ?? "…"}
            </h1>
            <p className="mt-1 flex flex-wrap items-center gap-x-2 text-[12.5px] text-muted">
              <span>IČO {lead.company?.ico}</span>
              <span aria-hidden>·</span>
              <span>{STATUS_LABELS[lead.status] ?? lead.status}</span>
              <span aria-hidden>·</span>
              <span
                className={lead.priority_flag ? "text-lime-strong" : undefined}
              >
                {lead.priority_score}
                {max != null && `/${max}`}
              </span>
              {lead.company?.website_url && (
                <>
                  <span aria-hidden>·</span>
                  <a
                    href={lead.company.website_url}
                    target="_blank"
                    rel="noreferrer"
                    className="t underline decoration-edge-2 underline-offset-2 hover:text-ink"
                  >
                    web ↗
                  </a>
                </>
              )}
            </p>
            {/* Where this company has been filed. Deliberately above the
                signals: the signals are the engine's opinion, and this is
                yours -- and it is the line that explains why the company is
                not in Nezaradené. */}
            {folders.length > 0 && (
              <p className="mt-2 flex flex-wrap items-center gap-1.5 text-[11.5px] text-muted">
                <span className="text-faint">v priečinku</span>
                {folders.map((f) => (
                  <span
                    key={f.id}
                    className={`rounded-full px-2 py-0.5 ${
                      f.woken
                        ? "bg-lime/15 text-lime-strong"
                        : "border border-edge text-muted"
                    }`}
                  >
                    {f.name}
                    {f.woken && " · prebudené"}
                  </span>
                ))}
              </p>
            )}
            {/* Which signals actually fired. The score alone is a number to
                trust on faith; these are the reasons behind it, and they are
                the same words the rail filters by. */}
            {passed.length > 0 && (
              <div className="mt-2 flex flex-wrap gap-1.5">
                {passed.map((key) => (
                  <span
                    key={key}
                    className="rounded-full border border-edge px-2 py-0.5 text-[11px] text-muted"
                  >
                    {SIGNAL_LABELS[key] ?? key}
                  </span>
                ))}
              </div>
            )}
            {todo && (
              <p className="mt-2 inline-block rounded-full bg-lime/15 px-2.5 py-1 text-[11.5px] font-medium text-lime-strong">
                {TODO_LABELS[todo]}
              </p>
            )}
          </div>
          <button
            onClick={onClose}
            aria-label="Zavrieť detail"
            className="t shrink-0 rounded-full border border-edge px-2.5 py-1 text-[12px] text-muted hover:border-edge-2 hover:text-ink lg:hidden"
          >
            ✕
          </button>
        </div>

        <Ownership lead={lead} mine={mine} takenByOther={takenByOther} />

        <PinnedNote lead={lead} />

        {/* ── ďalší krok ── */}
        {steps.length > 0 && (
          <div className="mt-5 flex flex-wrap items-center gap-2">
            {steps.map((s, i) => (
              <form key={s.to} action={statusAction}>
                <input type="hidden" name="lead_id" value={lead.id} />
                <input type="hidden" name="to_status" value={s.to} />
                <button
                  disabled={movingStatus}
                  className="t rounded-full border border-edge px-3 py-1.5 text-[12.5px] font-medium text-ink hover:border-edge-2 hover:bg-surface disabled:opacity-40"
                >
                  {s.label}
                  <span className="ml-1.5 text-muted">{i + 1}</span>
                </button>
              </form>
            ))}
            <form action={statusAction} className="ml-auto">
              <input type="hidden" name="lead_id" value={lead.id} />
              <input type="hidden" name="to_status" value="do_not_contact" />
              <button
                disabled={movingStatus || lead.status === "do_not_contact"}
                className="t rounded-full px-2 py-1.5 text-[12px] text-muted hover:text-danger disabled:opacity-30"
              >
                Nekontaktovať
              </button>
            </form>
          </div>
        )}

        {/* ── zistenia ── */}
        <Section title="Zistenia">
          {dossier === null ? (
            <Skeleton rows={4} />
          ) : findings.length === 0 ? (
            <p className="text-[13px] text-muted">Žiadne overené zistenia.</p>
          ) : (
            <ul className="divide-y divide-edge/60 rounded-xl border border-edge bg-bg/40">
              {findings.map((f, i) => (
                <li
                  key={i}
                  className="grid grid-cols-[minmax(0,8.5rem)_minmax(0,1fr)_auto] items-baseline gap-x-3 px-3.5 py-2.5 text-[13px]"
                >
                  <span className="text-muted">{f.label}</span>
                  <span className={`min-w-0 ${TONE[f.tone]}`}>{f.value}</span>
                  {f.source && (
                    <a
                      href={f.source.href}
                      target="_blank"
                      rel="noreferrer"
                      className="t text-[12px] text-muted underline decoration-edge-2 underline-offset-2 hover:text-ink"
                    >
                      {f.source.label}
                    </a>
                  )}
                </li>
              ))}
            </ul>
          )}
        </Section>

        {/* ── kontakt ── */}
        {dossier && dossier.contacts.length > 0 && (
          <Section title="Kontakt">
            <ul className="divide-y divide-edge/60 rounded-xl border border-edge bg-bg/40">
              {dossier.contacts.map((c) => (
                <li
                  key={`${c.kind}-${c.value}`}
                  className="grid grid-cols-[5rem_minmax(0,1fr)_auto] items-baseline gap-x-3 px-3.5 py-2.5 text-[13px]"
                >
                  <span className="text-muted">
                    {c.kind === "person"
                      ? "Štatutár"
                      : c.kind === "email"
                        ? "E-mail"
                        : "Telefón"}
                  </span>
                  <span className="min-w-0">
                    {c.kind === "email" ? (
                      <a
                        href={`mailto:${c.value}`}
                        className="t break-all text-ink hover:text-lime-strong"
                      >
                        {c.value}
                      </a>
                    ) : c.kind === "phone" ? (
                      <a
                        href={`tel:${c.value}`}
                        className="t text-ink hover:text-lime-strong"
                      >
                        {c.value}
                      </a>
                    ) : (
                      <span className="text-ink">{c.value}</span>
                    )}
                    {c.role && (
                      <span className="ml-2 text-[12px] text-muted">
                        {c.role}
                      </span>
                    )}
                  </span>
                  <span className="text-[11.5px] text-muted">
                    {c.source_kind === "rpo" ? "register" : "web"}
                  </span>
                </li>
              ))}
            </ul>
          </Section>
        )}

        {/* ── história ── */}
        <Section title="História">
          <NoteComposer leadId={lead.id} />
          {dossier === null ? (
            <Skeleton rows={2} />
          ) : dossier.events.length === 0 ? (
            <p className="mt-3 text-[13px] text-muted">Zatiaľ žiadny záznam.</p>
          ) : (
            <ol className="mt-4 space-y-3">
              {dossier.events.map((ev) => (
                <li key={ev.id} className="flex gap-3 text-[13px]">
                  <span className="w-24 shrink-0 pt-px text-[12px] text-muted">
                    {daysAgoLabel(ev.created_at)}
                  </span>
                  <span className="min-w-0 flex-1">
                    {ev.to_status && (
                      <span className="text-ink">
                        {STATUS_LABELS[ev.to_status] ?? ev.to_status}
                      </span>
                    )}
                    {ev.note && (
                      <span
                        className={ev.to_status ? "text-muted" : "text-ink"}
                      >
                        {ev.to_status ? ` — ${ev.note}` : ev.note}
                      </span>
                    )}
                  </span>
                </li>
              ))}
            </ol>
          )}
        </Section>

        {dossier?.draft && (
          <Section title="Návrh listu">
            <pre className="whitespace-pre-wrap rounded-xl border border-edge bg-bg/40 px-4 py-3.5 font-sans text-[13.5px] leading-relaxed text-ink/90">
              {dossier.draft.draft_text}
            </pre>
          </Section>
        )}
      </div>
    </div>
  );
}

function Section({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section className="mt-6">
      <h2 className="mb-2.5 text-[11.5px] font-medium uppercase tracking-wide text-muted">
        {title}
      </h2>
      {children}
    </section>
  );
}

function Skeleton({ rows }: { rows: number }) {
  return (
    <div className="space-y-2" aria-hidden>
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="h-8 animate-pulse rounded-lg bg-surface" />
      ))}
    </div>
  );
}

/** Editable in place, and only offered as a save when it has actually changed —
 * a button that does nothing is worse than no button. */
/** Who owns this lead, and the one action that changes it.
 *
 * Shown even when unclaimed -- especially then, because an unclaimed lead is
 * the shared pool and taking one is the whole point. A lead somebody else
 * holds says so and offers nothing: migration 0040's policy would refuse the
 * write anyway, and a button that exists only to fail is worse than no button.
 */
function Ownership({
  lead,
  mine,
  takenByOther,
}: {
  lead: LibraryLead;
  mine: boolean;
  takenByOther: boolean;
}) {
  const [state, action, pending] = useActionState<ActionState | null, FormData>(
    claimLead,
    null,
  );

  if (takenByOther) {
    return (
      <p className="mt-4 text-[12.5px] text-faint">
        Na tomto leade už niekto pracuje.
      </p>
    );
  }

  return (
    <form action={action} className="mt-4 flex items-center gap-2">
      <input type="hidden" name="lead_id" value={lead.id} />
      <input type="hidden" name="release" value={mine ? "1" : "0"} />
      <button
        disabled={pending}
        className={
          mine
            ? "t rounded-full border border-edge px-3 py-1.5 text-[12.5px] text-faint hover:border-edge-2 hover:text-ink disabled:opacity-40"
            : "t rounded-full bg-ink px-3 py-1.5 text-[12.5px] font-semibold text-bg hover:bg-white disabled:opacity-40"
        }
      >
        {pending ? "…" : mine ? "Uvoľniť" : "Beriem si ho"}
      </button>
      {mine && (
        <span className="text-[12.5px] text-faint">Pracuješ na ňom ty.</span>
      )}
      {state && !state.ok && (
        <span className="text-[12.5px] text-danger">{state.message}</span>
      )}
    </form>
  );
}

function PinnedNote({ lead }: { lead: LibraryLead }) {
  const [state, action, saving] = useActionState<ActionState | null, FormData>(
    savePinnedNote,
    null,
  );
  const [value, setValue] = useState(lead.notes ?? "");
  useEffect(() => setValue(lead.notes ?? ""), [lead.id, lead.notes]);
  const dirty = value.trim() !== (lead.notes ?? "").trim();

  return (
    <form action={action} className="mt-4">
      <input type="hidden" name="lead_id" value={lead.id} />
      <input type="hidden" name="note" value={value} />
      <div className="rounded-xl border border-edge bg-surface px-3.5 py-3">
        <div className="flex items-baseline justify-between gap-3">
          <label
            htmlFor={`pin-${lead.id}`}
            className="text-[11.5px] font-medium uppercase tracking-wide text-muted"
          >
            Pripnutá poznámka
          </label>
          {dirty && (
            <button
              disabled={saving}
              className="t rounded-full border border-edge px-2.5 py-0.5 text-[12px] font-medium text-ink hover:border-edge-2 disabled:opacity-40"
            >
              {saving ? "Ukladám…" : "Uložiť"}
            </button>
          )}
        </div>
        <textarea
          id={`pin-${lead.id}`}
          value={value}
          onChange={(e) => setValue(e.target.value)}
          rows={value ? 2 : 1}
          placeholder="Čo si treba pamätať pred kontaktom…"
          className="mt-1.5 w-full resize-none bg-transparent text-[13.5px] leading-relaxed text-ink outline-none placeholder:text-muted/70"
        />
      </div>
      {state && !state.ok && (
        <p className="mt-1.5 text-[12px] text-danger" role="alert">
          {state.message}
        </p>
      )}
    </form>
  );
}

function NoteComposer({ leadId }: { leadId: string }) {
  const [state, action, pending] = useActionState<ActionState | null, FormData>(
    addLeadNote,
    null,
  );
  const [value, setValue] = useState("");
  useEffect(() => {
    if (state?.ok) setValue("");
  }, [state]);

  return (
    <form action={action} className="flex items-start gap-2">
      <input type="hidden" name="lead_id" value={leadId} />
      <input
        name="note"
        value={value}
        onChange={(e) => setValue(e.target.value)}
        placeholder="Pridať záznam…"
        aria-label="Pridať poznámku do histórie"
        className="min-w-0 flex-1 rounded-lg border border-edge bg-surface px-3 py-1.5 text-[13px] text-ink outline-none placeholder:text-muted/70 focus:border-edge-2"
      />
      <button
        disabled={pending || !value.trim()}
        className="t shrink-0 rounded-lg border border-edge px-3 py-1.5 text-[12.5px] font-medium text-ink hover:border-edge-2 disabled:opacity-30"
      >
        {pending ? "…" : "Pridať"}
      </button>
    </form>
  );
}

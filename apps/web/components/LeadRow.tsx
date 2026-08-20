"use client";

import { useActionState, useState } from "react";
import { draftLead, updateLeadStatus, type ActionState } from "@/app/actions";
import {
  daysAgoLabel,
  deriveFindings,
  formatAward,
  SIGNAL_LABELS,
  STATUS_LABELS,
  type AwardRow,
  type CompanyRow,
  type ContactRow,
  type Finding,
  type ScrapeJobRow,
} from "@/lib/findings";
import { TIER_LABELS, passedSignals, tierOf } from "@/lib/tiers";

export type Lead = {
  id: string;
  status: string;
  priority_score: number;
  priority_flag: string | null;
  signals: Record<string, boolean> | null;
  created_at: string;
  updated_at: string;
  companies: CompanyRow | null;
  scrape_jobs: ScrapeJobRow[];
  draft_jobs: { status: string; error: string | null; created_at: string }[];
  drafts: {
    id: string;
    draft_text: string;
    model: string;
    attempt_number: number;
    created_at: string;
  }[];
  lens: { signal_weights: Record<string, number>; priority_threshold: number } | null;
  award: AwardRow | null;
  contacts: ContactRow[];
  /** Set when a watch produced this lead, holding the rule that did. */
  from_watch: string | null;
};

// Ďalší krok v pipeline: pre každý stav ťahy, ako o nich premýšľa obchodník.
const NEXT_STEPS: Record<string, { to: string; label: string }[]> = {
  new: [{ to: "contacted", label: "Označiť ako oslovený" }],
  queued: [{ to: "contacted", label: "Označiť ako oslovený" }],
  needs_manual_review: [{ to: "contacted", label: "Označiť ako oslovený" }],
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

const STATUS_TONE: Record<string, string> = {
  won: "text-verify",
  interested: "text-lime-strong",
  replied: "text-lime-strong",
  lost: "text-faint",
  do_not_contact: "text-danger",
};

const TONE_STYLE: Record<Finding["tone"], string> = {
  hit: "text-lime-strong",
  info: "text-ink/85",
  miss: "text-faint",
};

const STALE_DAYS = 3;

function StepButton({
  leadId,
  to,
  label,
  tone,
}: {
  leadId: string;
  to: string;
  label: string;
  tone?: string;
}) {
  const [, action, pending] = useActionState<ActionState | null, FormData>(
    updateLeadStatus,
    null,
  );
  return (
    <form action={action}>
      <input type="hidden" name="lead_id" value={leadId} />
      <input type="hidden" name="to_status" value={to} />
      <button
        disabled={pending}
        className={`t rounded-full border border-edge px-3 py-1.5 text-[12px] font-medium hover:border-edge-2 hover:text-ink disabled:opacity-40 ${tone ?? "text-muted"}`}
      >
        {pending ? "…" : label}
      </button>
    </form>
  );
}

/** Skóre rozložené na signály: každý riadok = signál, váha, verdikt. */
function ScoreBreakdown({ lead }: { lead: Lead }) {
  const weights = lead.lens?.signal_weights ?? {};
  const signals = lead.signals ?? {};
  const entries = Object.entries(weights);
  if (entries.length === 0) return null;
  return (
    <div className="flex flex-wrap gap-2">
      {entries.map(([signal, weight]) => {
        const passed = signals[signal] === true;
        return (
          <span
            key={signal}
            className={`rounded-full border px-2.5 py-1 text-[11.5px] ${
              passed
                ? "border-lime/40 bg-lime/10 text-lime-strong"
                : "border-edge text-faint"
            }`}
          >
            {passed ? "✓" : "·"} {SIGNAL_LABELS[signal] ?? signal}
            <span className="ml-1 opacity-70">
              {passed ? `+${weight}` : `0/${weight}`}
            </span>
          </span>
        );
      })}
    </div>
  );
}

const CONTACT_ORDER = { person: 0, email: 1, phone: 2 } as const;

/** The recipient. Everything else on this card describes a company; this is
 * who a letter actually goes to, so it sits directly above the letter. */
function Contacts({ contacts }: { contacts: ContactRow[] }) {
  if (contacts.length === 0) {
    return (
      <p className="text-[13px] text-faint">
        Na webe firmy sa nenašla žiadna kontaktná adresa.
      </p>
    );
  }
  const ordered = [...contacts].sort(
    (a, b) => CONTACT_ORDER[a.kind] - CONTACT_ORDER[b.kind],
  );
  return (
    <div>
      <h3 className="mb-3 text-[12px] font-medium uppercase tracking-wide text-faint">
        Kontakt
      </h3>
      <ul className="space-y-1.5">
        {ordered.map((c) => (
          <li key={`${c.kind}-${c.value}`} className="flex items-baseline gap-3 text-[13px]">
            <span className="w-24 shrink-0 text-faint">
              {c.kind === "person" ? "Štatutár" : c.kind === "email" ? "E-mail" : "Telefón"}
            </span>
            {c.kind === "email" ? (
              <a href={`mailto:${c.value}`} className="t text-ink hover:text-lime-strong">
                {c.value}
              </a>
            ) : c.kind === "phone" ? (
              <a href={`tel:${c.value}`} className="t text-ink hover:text-lime-strong">
                {c.value}
              </a>
            ) : (
              <span className="text-ink">{c.value}</span>
            )}
            {c.role && <span className="text-[12px] text-faint">{c.role}</span>}
            {/* Where it came from, because a name from the register and an
                address off a footer are not equally certain. */}
            <span className="ml-auto shrink-0 text-[11.5px] text-faint">
              {c.source_kind === "rpo" ? "register" : "web"}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Zistenia: každý fakt s hodnotou a zdrojom. Toto je dôkazová stránka
 * produktu — nič tu nie je vymyslené a nič vymyslené nikdy nebude. */
function Dossier({ lead }: { lead: Lead }) {
  if (!lead.companies) return null;
  const findings = deriveFindings(
    lead.companies,
    lead.scrape_jobs ?? [],
    lead.award,
  );
  if (findings.length === 0) {
    return (
      <p className="text-[13px] text-faint">
        Prieskum zatiaľ nepriniesol žiadne overené zistenia.
      </p>
    );
  }
  return (
    <div>
      <div className="mb-3 flex items-center justify-between">
        <h3 className="text-[12px] font-medium uppercase tracking-wide text-faint">
          Zistenia
        </h3>
        <a
          href={`https://finstat.sk/${lead.companies.ico}`}
          target="_blank"
          rel="noreferrer"
          className="t text-[12px] text-faint hover:text-ink"
        >
          FinStat profil ↗
        </a>
      </div>
      <ul className="divide-y divide-edge/60 rounded-xl border border-edge bg-bg/40">
        {findings.map((f, i) => (
          <li
            key={i}
            className="flex items-baseline gap-3 px-4 py-2.5 text-[13px]"
          >
            <span className="w-40 shrink-0 text-faint">{f.label}</span>
            <span className={`min-w-0 flex-1 ${TONE_STYLE[f.tone]}`}>
              {f.value}
            </span>
            {f.source && (
              <a
                href={f.source.href}
                target="_blank"
                rel="noreferrer"
                className="t shrink-0 text-[12px] text-faint underline decoration-edge-2 underline-offset-2 hover:text-ink"
              >
                {f.source.label}
              </a>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function LeadRow({ lead }: { lead: Lead }) {
  const [open, setOpen] = useState(false);
  const [copied, setCopied] = useState(false);
  const [draftState, draftAction, drafting] = useActionState<
    ActionState | null,
    FormData
  >(draftLead, null);
  const [, statusAction] = useActionState<ActionState | null, FormData>(
    updateLeadStatus,
    null,
  );

  const latestDraft = [...(lead.drafts ?? [])].sort(
    (a, b) => +new Date(b.created_at) - +new Date(a.created_at),
  )[0];
  const draftJobs = [...(lead.draft_jobs ?? [])].sort(
    (a, b) => +new Date(b.created_at) - +new Date(a.created_at),
  );
  // Drafting runs in the worker, so the button reflects the queue, not this
  // component's own pending state: a reload mid-draft still shows it working.
  const writing = draftJobs.some(
    (j) => j.status === "queued" || j.status === "running",
  );
  const lastDraftJob = draftJobs[0];
  const draftFailed = !writing && lastDraftJob?.status === "failed";
  const isFallback = latestDraft?.model === "template_fallback";
  const flagged = lead.priority_flag != null;
  const tier = tierOf(lead);
  const passed = passedSignals(lead);
  const steps = NEXT_STEPS[lead.status] ?? [];
  const daysSinceTouch = Math.floor(
    (Date.now() - +new Date(lead.updated_at)) / 86_400_000,
  );
  const needsFollowUp =
    lead.status === "contacted" && daysSinceTouch >= STALE_DAYS;

  async function copyDraft() {
    if (!latestDraft) return;
    await navigator.clipboard.writeText(latestDraft.draft_text);
    setCopied(true);
    setTimeout(() => setCopied(false), 1600);
    // Skopírovanie listu JE moment oslovenia — posuň pipeline automaticky.
    if (["new", "queued", "needs_manual_review"].includes(lead.status)) {
      const fd = new FormData();
      fd.set("lead_id", lead.id);
      fd.set("to_status", "contacted");
      statusAction(fd);
    }
  }

  return (
    <li className="t rise rounded-2xl border border-edge bg-surface hover:border-edge-2">
      <div className="flex items-center gap-5 px-5 py-4">
        <div className="w-12 shrink-0 text-center">
          <p
            className={`text-[26px] font-semibold tabular-nums leading-none ${
              flagged ? "text-lime-strong" : "text-muted"
            }`}
          >
            {lead.priority_score}
          </p>
          <p className="mt-1 text-[10px] uppercase tracking-wide text-faint">
            skóre
          </p>
        </div>

        <div className="min-w-0 flex-1">
          <p className="truncate text-[15px] font-semibold">
            {lead.companies?.name ?? "…"}
          </p>
          {/* The reason to write today, visible without opening anything.
              Every other line on this card was equally true last month. */}
          {lead.award && (
            <p className="mt-1 flex items-baseline gap-2 text-[13px]">
              <span className="shrink-0 rounded-full bg-lime/15 px-2 py-0.5 text-[11px] font-medium text-lime-strong">
                {daysAgoLabel(lead.award.publication_date)}
              </span>
              <span className="truncate text-ink/85">
                vyhrala {formatAward(lead.award)}
              </span>
              {(lead.award.total ?? 1) > 1 && (
                <span className="shrink-0 text-[12px] text-faint">
                  +{(lead.award.total ?? 1) - 1} ďalšia
                </span>
              )}
            </p>
          )}
          {lead.from_watch && (
            <p className="mt-1 truncate text-[12px] text-faint">
              <span className="text-lime-strong">◈ zo stráže</span>{" "}
              {lead.from_watch}
            </p>
          )}
          <p className="mt-0.5 text-[13px] text-faint">
            IČO {lead.companies?.ico} ·{" "}
            <span className={STATUS_TONE[lead.status] ?? "text-muted"}>
              {STATUS_LABELS[lead.status] ?? lead.status}
            </span>
            {needsFollowUp && (
              <span className="ml-2 text-lime-strong">
                · pripomenúť sa? ({daysSinceTouch} d bez odpovede)
              </span>
            )}
          </p>
        </div>

        {/* Why this row is where it is: the tier, and the signals that put it
            there. Without the second half a score is a number to trust on
            faith, which is the opposite of what this product sells. */}
        <div className="hidden shrink-0 items-center gap-1.5 lg:flex">
          {tier === "qualified" && (
            <span className="rounded-full bg-lime/15 px-2.5 py-1 text-[11px] font-medium text-lime-strong">
              {TIER_LABELS.qualified}
            </span>
          )}
          {passed.slice(0, 2).map((key) => (
            <span
              key={key}
              className="rounded-full border border-edge px-2 py-1 text-[11px] text-muted"
            >
              {SIGNAL_LABELS[key] ?? key}
            </span>
          ))}
          {passed.length > 2 && (
            <span className="text-[11px] text-faint">+{passed.length - 2}</span>
          )}
        </div>

        <div className="flex shrink-0 items-center gap-2">
          {steps.map((s) => (
            <StepButton key={s.to} leadId={lead.id} to={s.to} label={s.label} />
          ))}
          <form action={draftAction}>
            <input type="hidden" name="lead_id" value={lead.id} />
            <button
              disabled={drafting || writing}
              className="t flex items-center gap-1.5 rounded-full border border-edge px-3 py-1.5 text-[12px] font-medium text-muted hover:border-edge-2 hover:text-ink disabled:opacity-40"
            >
              {writing && (
                <span className="inline-block h-3 w-3 animate-spin rounded-full border border-edge-2 border-t-lime" />
              )}
              {writing
                ? "Píšem list…"
                : drafting
                  ? "Zaraďujem…"
                  : latestDraft
                    ? "Nový návrh"
                    : "Napísať list"}
            </button>
          </form>
          <button
            onClick={() => setOpen(!open)}
            aria-expanded={open}
            className="t text-[13px] text-faint hover:text-ink"
          >
            {open ? "skryť" : "detail"}
          </button>
        </div>
      </div>

      {draftState && !draftState.ok && (
        <p className="px-5 pb-4 text-[13px] text-danger" role="alert">
          {draftState.message}
        </p>
      )}
      {draftFailed && (
        <p className="px-5 pb-4 text-[13px] text-danger" role="alert">
          Písanie listu zlyhalo, kredity boli vrátené. Skúste to znova.
        </p>
      )}

      {open && (
        <div className="rise space-y-5 border-t border-edge px-5 py-5">
          <ScoreBreakdown lead={lead} />
          <Contacts contacts={lead.contacts ?? []} />
        <Dossier lead={lead} />

          <div>
            <h3 className="mb-3 text-[12px] font-medium uppercase tracking-wide text-faint">
              Návrh listu
            </h3>
            {writing ? (
              <p className="flex items-center gap-2 text-[13px] text-muted">
                <span className="inline-block h-3 w-3 animate-spin rounded-full border border-edge-2 border-t-lime" />
                Píšem list z overených zistení a kontrolujem každé tvrdenie…
              </p>
            ) : latestDraft ? (
              <>
                <div className="mb-3 flex flex-wrap items-center gap-2 text-[12px]">
                  {isFallback ? (
                    <span className="rounded-full bg-danger/10 px-2.5 py-0.5 font-medium text-danger">
                      vyžaduje ručnú kontrolu
                    </span>
                  ) : (
                    <span className="rounded-full bg-verify/10 px-2.5 py-0.5 font-medium text-verify">
                      ✓ fakticky overený
                    </span>
                  )}
                  <span className="text-faint">
                    {isFallback
                      ? "poskladaný len z overených faktov"
                      : "každé tvrdenie skontrolované proti zisteniam"}
                  </span>
                  <button
                    onClick={copyDraft}
                    className="t ml-auto rounded-full border border-edge px-3 py-1 font-medium text-muted hover:border-edge-2 hover:text-ink"
                  >
                    {copied ? "Skopírované ✓" : "Kopírovať a označiť ako oslovený"}
                  </button>
                </div>
                <pre className="max-w-2xl whitespace-pre-wrap font-sans text-[14px] leading-relaxed text-ink/90">
                  {latestDraft.draft_text}
                </pre>
              </>
            ) : (
              <p className="text-[13px] text-faint">
                Zatiaľ žiadny list. Napíšte ho, keď sú zistenia kompletné.
              </p>
            )}
          </div>

          {!["do_not_contact", "won"].includes(lead.status) && (
            <div className="border-t border-edge pt-3">
              <StepButton
                leadId={lead.id}
                to="do_not_contact"
                label="Nikdy nekontaktovať túto firmu"
                tone="text-danger"
              />
            </div>
          )}
        </div>
      )}
    </li>
  );
}

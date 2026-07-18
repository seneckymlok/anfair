"use client";

import { useActionState, useState } from "react";
import { draftLead, updateLeadStatus, type ActionState } from "@/app/actions";

export type Lead = {
  id: string;
  status: string;
  priority_score: number;
  priority_flag: string | null;
  created_at: string;
  updated_at: string;
  companies: { name: string; ico: string; country: string } | null;
  drafts: {
    id: string;
    draft_text: string;
    model: string;
    attempt_number: number;
    created_at: string;
  }[];
};

// The next-action model: for each status, the moves that make sense, in the
// order a salesperson thinks about them. DNC lives behind the expanded view.
const NEXT_STEPS: Record<string, { to: string; label: string }[]> = {
  new: [{ to: "contacted", label: "Mark contacted" }],
  queued: [{ to: "contacted", label: "Mark contacted" }],
  needs_manual_review: [{ to: "contacted", label: "Mark contacted" }],
  contacted: [
    { to: "replied", label: "Replied" },
    { to: "lost", label: "No reply" },
  ],
  replied: [
    { to: "interested", label: "Interested" },
    { to: "lost", label: "Lost" },
  ],
  interested: [
    { to: "won", label: "Won" },
    { to: "lost", label: "Lost" },
  ],
  lost: [{ to: "contacted", label: "Re-engage" }],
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
  const isFallback = latestDraft?.model === "template_fallback";
  const flagged = lead.priority_flag != null;
  const steps = NEXT_STEPS[lead.status] ?? [];
  const daysSinceTouch = Math.floor(
    (Date.now() - +new Date(lead.updated_at)) / 86_400_000,
  );
  const needsFollowUp = lead.status === "contacted" && daysSinceTouch >= STALE_DAYS;

  async function copyDraft() {
    if (!latestDraft) return;
    await navigator.clipboard.writeText(latestDraft.draft_text);
    setCopied(true);
    setTimeout(() => setCopied(false), 1600);
    // Copying the letter IS the outreach moment — advance the pipeline for them.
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
            score
          </p>
        </div>

        <div className="min-w-0 flex-1">
          <p className="truncate text-[15px] font-semibold">
            {lead.companies?.name ?? "—"}
          </p>
          <p className="mt-0.5 text-[13px] text-faint">
            {lead.companies?.country} · IČO {lead.companies?.ico} ·{" "}
            <span className={STATUS_TONE[lead.status] ?? "text-muted"}>
              {lead.status.replaceAll("_", " ")}
            </span>
            {needsFollowUp && (
              <span className="ml-2 text-lime-strong">
                · follow up? ({daysSinceTouch}d quiet)
              </span>
            )}
          </p>
        </div>

        {flagged && (
          <span className="hidden shrink-0 rounded-full bg-danger/10 px-3 py-1 text-[12px] font-medium text-danger lg:inline">
            {lead.priority_flag!.replaceAll("_", " ").toLowerCase()}
          </span>
        )}

        <div className="flex shrink-0 items-center gap-2">
          {steps.map((s) => (
            <StepButton key={s.to} leadId={lead.id} to={s.to} label={s.label} />
          ))}
          <form action={draftAction}>
            <input type="hidden" name="lead_id" value={lead.id} />
            <button
              disabled={drafting}
              className="t rounded-full border border-edge px-3 py-1.5 text-[12px] font-medium text-muted hover:border-edge-2 hover:text-ink disabled:opacity-40"
            >
              {drafting ? "Drafting…" : latestDraft ? "Redraft" : "Draft"}
            </button>
          </form>
          <button
            onClick={() => setOpen(!open)}
            aria-expanded={open}
            className="t text-[13px] text-faint hover:text-ink"
          >
            {open ? "hide" : latestDraft ? "view draft" : "more"}
          </button>
        </div>
      </div>

      {draftState && !draftState.ok && (
        <p className="px-5 pb-4 text-[13px] text-danger" role="alert">
          {draftState.message}
        </p>
      )}

      {open && (
        <div className="rise border-t border-edge px-5 py-4">
          {latestDraft ? (
            <>
              <div className="mb-3 flex flex-wrap items-center gap-2 text-[12px]">
                {isFallback ? (
                  <span className="rounded-full bg-danger/10 px-2.5 py-0.5 font-medium text-danger">
                    needs manual review
                  </span>
                ) : (
                  <span className="rounded-full bg-verify/10 px-2.5 py-0.5 font-medium text-verify">
                    ✓ validated against facts
                  </span>
                )}
                <span className="text-faint">
                  {isFallback
                    ? "composed from verified facts only"
                    : `${latestDraft.model} · attempt ${latestDraft.attempt_number}`}
                </span>
                <button
                  onClick={copyDraft}
                  className="t ml-auto rounded-full border border-edge px-3 py-1 font-medium text-muted hover:border-edge-2 hover:text-ink"
                >
                  {copied ? "Copied ✓" : "Copy & mark contacted"}
                </button>
              </div>
              <pre className="max-w-2xl whitespace-pre-wrap font-sans text-[14px] leading-relaxed text-ink/90">
                {latestDraft.draft_text}
              </pre>
            </>
          ) : (
            <p className="text-[13px] text-faint">
              No letter yet — draft one when the facts are in.
            </p>
          )}
          {!["do_not_contact", "won"].includes(lead.status) && (
            <div className="mt-4 border-t border-edge pt-3">
              <StepButton
                leadId={lead.id}
                to="do_not_contact"
                label="Never contact this company"
                tone="text-danger"
              />
            </div>
          )}
        </div>
      )}
    </li>
  );
}

"use client";

import { useActionState, useState } from "react";
import { draftLead, type ActionState } from "@/app/actions";

export type Lead = {
  id: string;
  status: string;
  priority_score: number;
  priority_flag: string | null;
  created_at: string;
  companies: { name: string; ico: string; country: string } | null;
  drafts: {
    id: string;
    draft_text: string;
    model: string;
    attempt_number: number;
    created_at: string;
  }[];
};

export function LeadRow({ lead }: { lead: Lead }) {
  const [open, setOpen] = useState(false);
  const [state, action, pending] = useActionState<ActionState | null, FormData>(
    draftLead,
    null,
  );

  const latestDraft = [...(lead.drafts ?? [])].sort(
    (a, b) => +new Date(b.created_at) - +new Date(a.created_at),
  )[0];
  const isFallback = latestDraft?.model === "template_fallback";
  const flagged = lead.priority_flag != null;

  return (
    <li className="t rise rounded-2xl border border-edge bg-surface hover:border-edge-2">
      <div className="flex items-center gap-5 px-5 py-4">
        {/* score — the number carries the weight, quietly */}
        <div className="w-12 shrink-0 text-center">
          <p
            className={`text-[26px] font-semibold tabular-nums leading-none ${
              flagged ? "text-amber-strong" : "text-muted"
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
            {lead.status.replaceAll("_", " ")}
          </p>
        </div>

        {flagged && (
          <span className="hidden shrink-0 rounded-full bg-danger/10 px-3 py-1 text-[12px] font-medium text-danger sm:inline">
            {lead.priority_flag!.replaceAll("_", " ").toLowerCase()}
          </span>
        )}

        <form action={action} className="shrink-0">
          <input type="hidden" name="lead_id" value={lead.id} />
          <button
            disabled={pending}
            className="t rounded-full border border-edge px-4 py-2 text-[13px] font-medium text-muted hover:border-edge-2 hover:text-ink disabled:opacity-40"
          >
            {pending ? "Drafting…" : latestDraft ? "Redraft" : "Draft"}
          </button>
        </form>

        {latestDraft && (
          <button
            onClick={() => setOpen(!open)}
            aria-expanded={open}
            className="t shrink-0 text-[13px] text-faint hover:text-ink"
          >
            {open ? "hide" : "view draft"}
          </button>
        )}
      </div>

      {state && !state.ok && (
        <p className="px-5 pb-4 text-[13px] text-danger" role="alert">
          {state.message}
        </p>
      )}

      {open && latestDraft && (
        <div className="rise border-t border-edge px-5 py-4">
          <div className="mb-3 flex items-center gap-2 text-[12px]">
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
          </div>
          <pre className="max-w-2xl whitespace-pre-wrap font-sans text-[14px] leading-relaxed text-ink/90">
            {latestDraft.draft_text}
          </pre>
        </div>
      )}
    </li>
  );
}

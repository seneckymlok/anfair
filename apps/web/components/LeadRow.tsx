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

  const scoreTone =
    lead.priority_flag != null
      ? "text-acid"
      : lead.priority_score > 0
        ? "text-warn"
        : "text-muted";

  return (
    <li className="bg-panel transition-colors hover:bg-panel-2">
      <div className="flex items-center gap-4 px-5 py-4">
        <span
          className={`w-12 shrink-0 text-right font-mono text-xl font-semibold ${scoreTone}`}
        >
          {lead.priority_score}
        </span>
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-bold">
            {lead.companies?.name ?? "—"}
          </p>
          <p className="font-mono text-xs text-muted">
            {lead.companies?.country} · IČO {lead.companies?.ico} ·{" "}
            {lead.status}
          </p>
        </div>
        {lead.priority_flag && (
          <span className="hidden shrink-0 border border-acid px-2 py-1 font-mono text-[10px] uppercase tracking-widest text-acid sm:inline">
            {lead.priority_flag.replaceAll("_", " ")}
          </span>
        )}
        <form action={action}>
          <input type="hidden" name="lead_id" value={lead.id} />
          <button
            disabled={pending}
            className="shrink-0 border border-line px-3 py-2 font-mono text-xs uppercase tracking-widest text-ink transition-colors hover:border-acid hover:text-acid disabled:opacity-40"
          >
            {pending ? "Drafting…" : latestDraft ? "Redraft" : "Draft"}
          </button>
        </form>
        {latestDraft && (
          <button
            onClick={() => setOpen(!open)}
            className="shrink-0 font-mono text-xs text-muted hover:text-acid"
            aria-expanded={open}
          >
            {open ? "hide" : "view draft"}
          </button>
        )}
      </div>

      {state && !state.ok && (
        <p className="px-5 pb-3 font-mono text-xs text-danger" role="alert">
          {state.message}
        </p>
      )}

      {open && latestDraft && (
        <div className="border-t border-line px-5 py-4">
          <p className="font-mono text-[10px] uppercase tracking-widest text-muted">
            {latestDraft.model === "template_fallback"
              ? "template fallback — needs manual review"
              : `drafted by ${latestDraft.model} · attempt ${latestDraft.attempt_number} · validated`}
          </p>
          <pre className="mt-3 whitespace-pre-wrap font-mono text-xs leading-relaxed text-ink">
            {latestDraft.draft_text}
          </pre>
        </div>
      )}
    </li>
  );
}

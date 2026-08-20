/** "Treba konať" — the leads that owe you an action today.
 *
 * Every rule here is derived from data the app already stores; nothing new is
 * recorded to make this view possible. That matters, because a to-do list you
 * have to maintain by hand goes stale and then lies to you. These reasons
 * cannot go stale: they are recomputed from status and timestamps on every
 * read, so acting on a lead removes it from the queue as a side effect of the
 * work rather than as a second chore.
 *
 * Ordered by how much is being wasted by inaction, not by score. A written
 * letter nobody sent, or a qualified company with a name and address sitting
 * untouched, is research already paid for and earning nothing — that outranks
 * chasing a reply that may never come.
 */

import type { Lead } from "@/components/LeadRow";

/** A contacted lead goes stale fast: three days matches the follow-up hint
 * the lead row already showed, so the two never disagree. */
export const STALE_DAYS = 3;
/** Interest cools slower than a cold outreach, but it still cools. */
export const INTEREST_STALE_DAYS = 7;

export type TodoReason =
  | "draft_unsent"
  | "ready_to_contact"
  | "no_reply"
  | "interest_cooling";

export const TODO_LABELS: Record<TodoReason, string> = {
  draft_unsent: "list napísaný, neodoslaný",
  ready_to_contact: "pripravený osloviť",
  no_reply: "bez odpovede",
  interest_cooling: "záujem chladne",
};

/** Statuses that mean "nobody has written to this company yet". */
const UNTOUCHED = new Set(["new", "queued", "needs_manual_review"]);

function daysSince(iso: string): number {
  return Math.floor((Date.now() - +new Date(iso)) / 86_400_000);
}

/** Why this lead needs attention, or null if it does not. One reason per
 * lead — the most wasteful one — so the queue reads as a list of next actions
 * rather than a list of leads with footnotes. */
export function todoReason(
  lead: Lead,
  opts: { hasContact: boolean; hasDraft: boolean },
): TodoReason | null {
  // Money already spent, sitting idle: the letter exists and was never sent.
  if (opts.hasDraft && UNTOUCHED.has(lead.status)) return "draft_unsent";

  // Qualified, reachable, and untouched. Everything needed to act is present.
  if (
    UNTOUCHED.has(lead.status) &&
    lead.priority_flag != null &&
    opts.hasContact
  ) {
    return "ready_to_contact";
  }

  if (lead.status === "contacted" && daysSince(lead.updated_at) >= STALE_DAYS) {
    return "no_reply";
  }

  // "Interested" is the most expensive stage to let rot — the company said yes
  // to a conversation and is waiting on us.
  if (
    (lead.status === "interested" || lead.status === "replied") &&
    daysSince(lead.updated_at) >= INTEREST_STALE_DAYS
  ) {
    return "interest_cooling";
  }

  return null;
}

/** Queue order: wasted work first, then cooling interest, then chasing. */
const REASON_RANK: Record<TodoReason, number> = {
  draft_unsent: 0,
  ready_to_contact: 1,
  interest_cooling: 2,
  no_reply: 3,
};

export function compareTodo(
  a: { reason: TodoReason; lead: Lead },
  b: { reason: TodoReason; lead: Lead },
): number {
  return (
    REASON_RANK[a.reason] - REASON_RANK[b.reason] ||
    b.lead.priority_score - a.lead.priority_score
  );
}

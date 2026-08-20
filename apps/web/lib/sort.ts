/** How the library can be ordered, and why these five.
 *
 * Each answers a question someone actually arrives with. Score answers "who is
 * worth calling"; last activity answers "where was I"; newest answers "what
 * did the last hunt bring"; name answers "I know who I'm looking for" (and is
 * the only stable one, which matters when you are working down a list over
 * days); stage answers "what does my pipeline look like".
 *
 * Deliberately not offered: anything the engine computes but a person cannot
 * verify at a glance, and anything that changes under you while you work —
 * a sort by "needs action" would reorder itself as you clear items, losing
 * your place every time you act.
 */

import type { LibraryLead } from "@/components/library/Library";

export type SortKey = "score" | "activity" | "newest" | "name" | "stage";

export const SORT_LABELS: Record<SortKey, string> = {
  score: "Skóre",
  activity: "Naposledy upravené",
  newest: "Najnovšie pridané",
  name: "Názov A–Z",
  stage: "Fáza",
};

/** Pipeline order for the stage sort: the journey, not the alphabet. Kept in
 * step with the rail's own ordering so the two never disagree. */
const STAGE_RANK: Record<string, number> = {
  new: 0,
  queued: 1,
  needs_manual_review: 2,
  contacted: 3,
  replied: 4,
  interested: 5,
  won: 6,
  lost: 7,
  do_not_contact: 8,
};

const time = (iso: string) => +new Date(iso);

export function sortLeads(leads: LibraryLead[], key: SortKey): LibraryLead[] {
  const rows = [...leads];
  switch (key) {
    case "score":
      // Ties broken by recency, so two 60s are not in arbitrary order.
      return rows.sort(
        (a, b) =>
          b.priority_score - a.priority_score ||
          time(b.updated_at) - time(a.updated_at),
      );
    case "activity":
      return rows.sort((a, b) => time(b.updated_at) - time(a.updated_at));
    case "newest":
      return rows.sort((a, b) => time(b.created_at) - time(a.created_at));
    case "name":
      // Locale-aware: Slovak diacritics sort where a Slovak reader expects.
      return rows.sort((a, b) =>
        (a.company?.name ?? "").localeCompare(b.company?.name ?? "", "sk"),
      );
    case "stage":
      return rows.sort(
        (a, b) =>
          (STAGE_RANK[a.status] ?? 99) - (STAGE_RANK[b.status] ?? 99) ||
          b.priority_score - a.priority_score,
      );
  }
}

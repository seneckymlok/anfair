/** Lead tiers: the honest three-way answer to "is this worth my time?".
 *
 * A single flat list sorted by score cannot say that. The scores it sorts are
 * not a gradient of quality but a sum of discrete signals, and the Lens draws
 * one line through them: at or above its threshold two strong signals were
 * found, below it at most one was. That line is the difference between a
 * company to call and a company to glance at, so the interface draws it too.
 *
 * The third tier is not a lesser version of the second. A lead scoring zero
 * was researched and nothing was found — an answer, not a weak result — and
 * saying so plainly is what keeps the other two tiers meaning something.
 */

import type { Lead } from "@/components/LeadRow";

export type Tier = "qualified" | "partial" | "empty";

export const TIER_LABELS: Record<Tier, string> = {
  qualified: "kvalifikované",
  partial: "čiastočný signál",
  empty: "bez signálu",
};

/** Headings carry the reasoning; the chips above only carry the name. */
export const TIER_BLURBS: Record<Tier, string> = {
  qualified:
    "Dva alebo viac silných signálov — firmy, ktoré prešli latkou tejto optiky.",
  partial:
    "Jeden signál. Nestačí na latku, ale prieskum už je zaplatený a fakty sú overené.",
  empty:
    "Preverené, nič využiteľné sa nenašlo. Kredity za neúspešné kontroly boli vrátené.",
};

export const TIER_TONE: Record<Tier, string> = {
  qualified: "text-lime-strong",
  partial: "text-muted",
  empty: "text-faint",
};

/** The Lens's own threshold decides, never a constant: each persona weights
 * its signals differently, so a score of 60 qualifies under one Lens and not
 * under another. A lead whose lens row is missing falls back to its stored
 * flag, which scoring wrote at the time from the threshold then in force. */
export function tierOf(lead: Lead): Tier {
  if (lead.priority_score <= 0) return "empty";
  const threshold = lead.lens?.priority_threshold;
  if (threshold == null) return lead.priority_flag ? "qualified" : "partial";
  return lead.priority_score >= threshold ? "qualified" : "partial";
}

/** Signals that actually passed, in the order the Lens weights them, so the
 * chips on a row read heaviest-evidence-first rather than alphabetically. */
export function passedSignals(lead: Lead): string[] {
  const signals = lead.signals ?? {};
  const weights = lead.lens?.signal_weights ?? {};
  return Object.keys(signals)
    .filter((key) => signals[key])
    .sort((a, b) => (weights[b] ?? 0) - (weights[a] ?? 0));
}

/** The lens's own weights, not a fixed 100 -- 0032 added a supporting signal
 * that pushed every lens's real ceiling to 110. Reading it from the lens row
 * is what keeps "X zo N" honest instead of quietly wrong. */
export function maxScore(lead: Lead): number | null {
  const weights = lead.lens?.signal_weights;
  if (!weights) return null;
  return Object.values(weights).reduce((sum, w) => sum + w, 0);
}

export function hasContact(lead: Lead): boolean {
  return (lead.contacts ?? []).some((c) => c.kind === "email" || c.kind === "phone");
}

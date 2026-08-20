/** Is this lead worth my time — as a label, not a number.
 *
 * A score is a sum of discrete signals, not a gradient of quality, and the
 * Lens draws exactly one line through it: at or above its threshold two strong
 * signals were found, below it at most one was. `tierOf` is that line, so a
 * badge can say "kvalifikované" without the reader having to remember which
 * threshold this persona uses.
 *
 * The library groups by pipeline stage rather than by tier — once you have
 * labelled a company, what it scored matters less than what you owe it — so
 * these tiers now serve the badge and the score denominator, not a layout.
 */

import type { Lead } from "@/components/LeadRow";

export type Tier = "qualified" | "partial" | "empty";

export const TIER_LABELS: Record<Tier, string> = {
  qualified: "kvalifikované",
  partial: "čiastočný signál",
  empty: "bez signálu",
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


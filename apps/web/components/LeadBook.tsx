"use client";

/** The lead book: one filterable surface over everything research has settled.
 *
 * Three things this replaces a flat list to do.
 *
 * It draws the Lens's line. Leads are grouped into tiers rather than sorted
 * into a gradient, because the score is a sum of discrete signals and the
 * threshold is the only meaningful cut through it (see lib/tiers).
 *
 * It answers "where are the companies from the hunt I just ran". A finished
 * hunt's companies are pulled out of the book and shown first, with the funnel
 * that produced them, until the page is next loaded outside that window. A
 * company arriving in a list of two hundred is otherwise indistinguishable
 * from one that has been sitting there for a week.
 *
 * It filters on the facets people actually work by: which signal fired, what
 * stage the lead is at, and whether there is anybody to write to. Filtering
 * happens here rather than on the server because the book is already loaded
 * and a round trip per chip would make the whole thing feel slow.
 */

import { useMemo, useState } from "react";
import { LeadRow, type Lead } from "@/components/LeadRow";
import { SIGNAL_LABELS, STATUS_LABELS } from "@/lib/findings";
import {
  TIER_BLURBS,
  TIER_LABELS,
  TIER_TONE,
  hasContact,
  passedSignals,
  tierOf,
  type Tier,
} from "@/lib/tiers";

const TIER_ORDER: Tier[] = ["qualified", "partial", "empty"];

export type FreshHunt = {
  requested: number;
  qualified: number;
  tried: number;
  status: string;
};

export function LeadBook({
  leads,
  freshLeadIds,
  freshHunt,
}: {
  leads: Lead[];
  freshLeadIds: string[];
  freshHunt: FreshHunt | null;
}) {
  const [tier, setTier] = useState<Tier | "all">("all");
  const [signal, setSignal] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [contactOnly, setContactOnly] = useState(false);

  const fresh = useMemo(() => new Set(freshLeadIds), [freshLeadIds]);

  // Facet counts come from the whole book, not the filtered view, so a chip
  // never advertises a number that changes when you press it.
  const facets = useMemo(() => {
    const tiers: Record<string, number> = {};
    const signals: Record<string, number> = {};
    const statuses: Record<string, number> = {};
    let withContact = 0;
    for (const lead of leads) {
      tiers[tierOf(lead)] = (tiers[tierOf(lead)] ?? 0) + 1;
      for (const key of passedSignals(lead)) {
        signals[key] = (signals[key] ?? 0) + 1;
      }
      statuses[lead.status] = (statuses[lead.status] ?? 0) + 1;
      if (hasContact(lead)) withContact += 1;
    }
    return { tiers, signals, statuses, withContact };
  }, [leads]);

  const visible = useMemo(
    () =>
      leads.filter((lead) => {
        if (tier !== "all" && tierOf(lead) !== tier) return false;
        if (signal && !passedSignals(lead).includes(signal)) return false;
        if (status && lead.status !== status) return false;
        if (contactOnly && !hasContact(lead)) return false;
        return true;
      }),
    [leads, tier, signal, status, contactOnly],
  );

  const freshVisible = visible.filter((l) => fresh.has(l.id));
  const restVisible = visible.filter((l) => !fresh.has(l.id));
  const filtering = tier !== "all" || signal || status || contactOnly;

  function reset() {
    setTier("all");
    setSignal(null);
    setStatus(null);
    setContactOnly(false);
  }

  if (leads.length === 0) return null;

  return (
    <section className="mt-14 pb-8">
      <div className="mb-4 flex items-baseline justify-between gap-4 px-1">
        <h2 className="font-serif text-2xl text-ink">Vaše leady</h2>
        <span className="text-[13px] text-faint">
          {filtering ? `${visible.length} z ${leads.length}` : `${leads.length}`}
        </span>
      </div>

      {/* ── filtre ── */}
      {/* Opaque, not translucent: pinned over a scrolling row, a see-through
          bar let company names ghost through it and read as a rendering bug. */}
      <div className="sticky top-0 z-10 -mx-1 mb-5 flex flex-wrap items-center gap-1.5 border-b border-edge bg-bg px-1 py-2.5">
        <Chip
          label="všetko"
          count={leads.length}
          active={tier === "all" && !signal && !status && !contactOnly}
          onClick={reset}
        />
        <span className="mx-1 h-4 w-px bg-edge" aria-hidden />
        {TIER_ORDER.filter((t) => facets.tiers[t]).map((t) => (
          <Chip
            key={t}
            label={TIER_LABELS[t]}
            count={facets.tiers[t]}
            active={tier === t}
            tone={t === "qualified" ? "accent" : undefined}
            onClick={() => setTier(tier === t ? "all" : t)}
          />
        ))}
        {Object.keys(facets.signals).length > 0 && (
          <span className="mx-1 h-4 w-px bg-edge" aria-hidden />
        )}
        {Object.entries(facets.signals)
          .sort((a, b) => b[1] - a[1])
          .map(([key, count]) => (
            <Chip
              key={key}
              label={SIGNAL_LABELS[key] ?? key}
              count={count}
              active={signal === key}
              onClick={() => setSignal(signal === key ? null : key)}
            />
          ))}
        {facets.withContact > 0 && (
          <>
            <span className="mx-1 h-4 w-px bg-edge" aria-hidden />
            <Chip
              label="má kontakt"
              count={facets.withContact}
              active={contactOnly}
              onClick={() => setContactOnly(!contactOnly)}
            />
          </>
        )}
        {Object.keys(facets.statuses).length > 1 && (
          <select
            value={status ?? ""}
            onChange={(e) => setStatus(e.target.value || null)}
            aria-label="Filtrovať podľa stavu"
            className="t ml-auto rounded-full border border-edge bg-surface px-3 py-1 text-[12px] text-muted hover:border-edge-2"
          >
            <option value="">každý stav</option>
            {Object.entries(facets.statuses)
              .sort((a, b) => b[1] - a[1])
              .map(([key, count]) => (
                <option key={key} value={key}>
                  {STATUS_LABELS[key] ?? key} ({count})
                </option>
              ))}
          </select>
        )}
      </div>

      {/* ── z posledného prieskumu ── */}
      {freshVisible.length > 0 && (
        <div className="mb-8 rounded-2xl border border-lime/30 bg-lime/[0.03] p-4">
          <div className="mb-3 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 px-1">
            <h3 className="text-[14px] font-semibold text-lime-strong">
              Z posledného prieskumu
            </h3>
            {freshHunt && (
              <p className="text-[12.5px] text-faint">
                preverených {freshHunt.tried} firiem · kvalifikovaných{" "}
                {freshHunt.qualified} z {freshHunt.requested} žiadaných
                {freshHunt.status === "exhausted" &&
                  " · registrový fond pre toto zadanie vyčerpaný"}
              </p>
            )}
          </div>
          <ul className="space-y-3">
            {freshVisible.map((lead) => (
              <LeadRow key={lead.id} lead={lead} />
            ))}
          </ul>
        </div>
      )}

      {/* ── zvyšok knihy, po úrovniach ── */}
      {visible.length === 0 ? (
        <p className="px-1 py-8 text-center text-[13px] text-faint">
          Žiadny lead nevyhovuje filtru.{" "}
          <button onClick={reset} className="t text-lime-strong hover:text-lime">
            zrušiť filtre
          </button>
        </p>
      ) : (
        TIER_ORDER.map((t) => {
          const group = restVisible.filter((l) => tierOf(l) === t);
          if (group.length === 0) return null;
          return (
            <div key={t} className="mb-8">
              <div className="mb-3 px-1">
                <h3 className={`text-[14px] font-semibold ${TIER_TONE[t]}`}>
                  {TIER_LABELS[t]}{" "}
                  <span className="font-normal text-faint">
                    ({group.length})
                  </span>
                </h3>
                <p className="mt-0.5 text-[12.5px] text-faint">
                  {TIER_BLURBS[t]}
                </p>
              </div>
              <ul className={`space-y-3 ${t === "empty" ? "opacity-60" : ""}`}>
                {group.map((lead) => (
                  <LeadRow key={lead.id} lead={lead} />
                ))}
              </ul>
            </div>
          );
        })
      )}
    </section>
  );
}

function Chip({
  label,
  count,
  active,
  tone,
  onClick,
}: {
  label: string;
  count: number;
  active: boolean;
  tone?: "accent";
  onClick: () => void;
}) {
  return (
    <button
      onClick={onClick}
      aria-pressed={active}
      className={`t rounded-full border px-3 py-1 text-[12px] ${
        active
          ? "border-transparent bg-ink text-bg"
          : tone === "accent"
            ? "border-lime/40 text-lime-strong hover:border-lime"
            : "border-edge text-muted hover:border-edge-2 hover:text-ink"
      }`}
    >
      {label}
      <span className={`ml-1.5 tabular-nums ${active ? "opacity-60" : "text-faint"}`}>
        {count}
      </span>
    </button>
  );
}

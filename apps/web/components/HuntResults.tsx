"use client";

/** What the hunt you just ran actually found.
 *
 * /app is the hunting surface and /kniha is the library, so this deliberately
 * shows *only* the companies from the most recent finished hunt. The full book
 * — with its stages, filters and note history — lives one click away, and
 * rendering all of it here as well was the single biggest reason this page
 * needed scrolling through to find anything.
 */

import Link from "next/link";
import { LeadRow, type Lead } from "@/components/LeadRow";

export function HuntResults({
  leads,
  funnel,
  bookTotal,
}: {
  leads: Lead[];
  funnel: { requested: number; qualified: number; tried: number; status: string } | null;
  bookTotal: number;
}) {
  if (leads.length === 0) {
    // Nothing fresh to show, but the book still exists — say where it is
    // rather than leaving the page to end in silence.
    return bookTotal > 0 ? (
      <p className="mt-16 text-center text-[13px] text-muted">
        <Link href="/kniha" className="t text-lime-strong hover:text-lime">
          {bookTotal} leadov v knižnici →
        </Link>
      </p>
    ) : null;
  }

  return (
    <section className="mt-14 pb-8">
      <div className="mb-4 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 px-1">
        <h2 className="font-serif text-2xl text-ink">Z tohto prieskumu</h2>
        {funnel && (
          <p className="text-[12.5px] text-muted">
            preverených {funnel.tried} · kvalifikovaných {funnel.qualified} z{" "}
            {funnel.requested}
            {funnel.status === "exhausted" && " · fond vyčerpaný"}
          </p>
        )}
      </div>
      <ul className="space-y-3">
        {leads.map((lead) => (
          <LeadRow key={lead.id} lead={lead} />
        ))}
      </ul>
      <p className="mt-6 text-center text-[13px]">
        <Link href="/kniha" className="t text-lime-strong hover:text-lime">
          Všetkých {bookTotal} leadov v knižnici →
        </Link>
      </p>
    </section>
  );
}

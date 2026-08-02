"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { SCRAPER_LABELS, type ScrapeJobRow } from "@/lib/findings";

export type ResearchingLead = {
  id: string;
  companyName: string;
  jobs: ScrapeJobRow[];
};

export type HuntRow = {
  id: string;
  requested_count: number;
  status: string;
  tried_count: number;
  qualified: number;
};

/** The deep-search moment: while any lead still has jobs queued or running,
 * its card lives here, checks ticking off one by one, and only graduates to
 * the results list when everything settled and the score is final. A hunt is
 * a goal, not a batch: the engine keeps refilling from the pool until the
 * requested number of qualified leads exists, so the panel stays mounted (and
 * polling) while any hunt is still active, even between refill batches. */
export function ResearchPanel({
  leads,
  hunts,
}: {
  leads: ResearchingLead[];
  hunts: HuntRow[];
}) {
  const router = useRouter();
  const active = hunts.filter((h) => h.status === "active");
  const exhausted = hunts.filter((h) => h.status === "exhausted");
  const live = leads.length > 0 || active.length > 0;

  useEffect(() => {
    if (!live) return;
    const t = setInterval(() => router.refresh(), 3500);
    return () => clearInterval(t);
  }, [router, live]);

  if (!live) {
    return exhausted.length > 0 ? (
      <p className="mt-8 text-center text-[13px] text-faint">
        Registrový fond je pre zadané kritériá vyčerpaný (
        {exhausted[0].qualified} z {exhausted[0].requested_count} kvalitných
        leadov, preverených {exhausted[0].tried_count} firiem). Skúste širšie
        zadanie, databáza sa priebežne rozširuje.
      </p>
    ) : null;
  }

  const goal = active.reduce((n, h) => n + h.requested_count, 0);
  const qualified = active.reduce((n, h) => n + h.qualified, 0);

  return (
    <section className="mt-12">
      <div className="mb-4 flex items-center gap-3 px-1">
        <span className="relative flex h-2.5 w-2.5">
          <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-lime opacity-60" />
          <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-lime" />
        </span>
        <h2 className="font-serif text-2xl text-ink">Prebieha hĺbkový prieskum</h2>
        {goal > 0 && (
          <span className="text-[13px] text-faint">
            cieľ {goal} kvalitných leadov · zatiaľ {qualified}
          </span>
        )}
      </div>
      {leads.length === 0 && (
        <p className="mb-4 px-1 text-[13px] text-muted">
          Vyberám ďalšie firmy z registrového fondu…
        </p>
      )}

      <ul className="grid gap-3 sm:grid-cols-2">
        {leads.map((lead) => {
          const ordered = Object.keys(SCRAPER_LABELS)
            .map((key) => lead.jobs.filter((j) => j.scraper_key === key).at(-1))
            .filter((j): j is ScrapeJobRow => Boolean(j));
          return (
            <li
              key={lead.id}
              className="rounded-2xl border border-edge bg-surface px-5 py-4"
            >
              <p className="truncate text-[14px] font-semibold text-ink">
                {lead.companyName}
              </p>
              <ul className="mt-3 space-y-1.5">
                {ordered.map((job) => {
                  const running =
                    job.status === "queued" || job.status === "running";
                  return (
                    <li
                      key={job.scraper_key}
                      className="flex items-center gap-2.5 text-[12.5px]"
                    >
                      {running ? (
                        <span className="inline-block h-3 w-3 shrink-0 animate-spin rounded-full border border-edge-2 border-t-lime" />
                      ) : job.status === "succeeded" ? (
                        <span className="w-3 shrink-0 text-center text-verify">✓</span>
                      ) : (
                        <span className="w-3 shrink-0 text-center text-faint">·</span>
                      )}
                      <span className={running ? "text-muted" : "text-faint"}>
                        {SCRAPER_LABELS[job.scraper_key] ?? job.scraper_key}
                        {running && "…"}
                      </span>
                    </li>
                  );
                })}
              </ul>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

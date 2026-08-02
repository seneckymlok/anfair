"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { SCRAPER_LABELS, type ScrapeJobRow } from "@/lib/findings";

export type ResearchingLead = {
  id: string;
  companyName: string;
  jobs: ScrapeJobRow[];
};

/** The deep-search moment: while any lead still has jobs queued or running,
 * its card lives here, checks ticking off one by one, and only graduates to
 * the results list when everything settled and the score is final. Mounted
 * only while research is live; polls by refreshing the server component. */
export function ResearchPanel({ leads }: { leads: ResearchingLead[] }) {
  const router = useRouter();

  useEffect(() => {
    const t = setInterval(() => router.refresh(), 3500);
    return () => clearInterval(t);
  }, [router]);

  if (leads.length === 0) return null;

  return (
    <section className="mt-12">
      <div className="mb-4 flex items-center gap-3 px-1">
        <span className="relative flex h-2.5 w-2.5">
          <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-lime opacity-60" />
          <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-lime" />
        </span>
        <h2 className="font-serif text-2xl text-ink">Prebieha hĺbkový prieskum</h2>
        <span className="text-[13px] text-faint">
          {leads.length} {leads.length === 1 ? "firma" : leads.length < 5 ? "firmy" : "firiem"}
        </span>
      </div>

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

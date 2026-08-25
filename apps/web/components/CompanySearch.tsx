"use client";

/** Find one company by name or IČO.
 *
 * The prompt box answers "who should I be talking to" by describing a kind of
 * company. This answers "what do we have on Tatrabanka" -- naming one instead
 * -- which the prompt box cannot do at all. SearchToggle mounts this in place
 * of HuntFlow rather than beside it, so the page only ever shows one input
 * pill; styled to match that pill exactly is what makes swapping between them
 * read as a mode change rather than a different tool.
 *
 * Typing is debounced rather than searched on every keystroke: the query is
 * indexed and fast (1.2ms over 374 000 rows) but it is still a round trip, and
 * a request per character would queue them behind each other on a slow
 * connection and show answers to prefixes nobody finished typing.
 */

import { useEffect, useRef, useState } from "react";
import {
  companyDossier,
  searchCompanies,
  type CompanyHit,
} from "@/app/actions";
import { Dossier, type DossierData } from "@/components/call/Dossier";
import { naceLabel } from "@/lib/nace";

export function CompanySearch() {
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<CompanyHit[]>([]);
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState<DossierData | null>(null);
  const [searched, setSearched] = useState(false);
  // Answers can arrive out of order; only the newest query's may be shown.
  const latest = useRef(0);

  useEffect(() => {
    const q = query.trim();
    if (q.length < 3) {
      setHits([]);
      setSearched(false);
      return;
    }
    const ticket = ++latest.current;
    setBusy(true);
    const timer = setTimeout(async () => {
      try {
        const found = await searchCompanies(q);
        if (ticket === latest.current) {
          setHits(found);
          setSearched(true);
        }
      } finally {
        if (ticket === latest.current) setBusy(false);
      }
    }, 220);
    return () => clearTimeout(timer);
  }, [query]);

  return (
    <div className="mt-8 w-full max-w-2xl text-left">
      {/* Same pill HuntFlow uses -- border, radius, shadow, focus ring -- so
          the two modes occupy one visual slot rather than reading as separate
          tools stacked on the page. */}
      <div className="t flex items-center gap-2 rounded-[28px] border border-edge bg-surface pl-4 pr-2.5 py-2 shadow-[0_1px_0_0_rgba(255,255,255,0.03)_inset,0_8px_24px_-16px_rgba(0,0,0,0.6)] focus-within:border-edge-2">
        <input
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            setOpen(null);
          }}
          placeholder="Názov firmy alebo IČO"
          aria-label="Nájsť firmu podľa názvu alebo IČO"
          autoFocus
          className="min-w-0 flex-1 bg-transparent px-1 py-2 text-[15px] outline-none placeholder:text-muted"
        />
        <span
          aria-hidden
          className="flex h-9 w-9 shrink-0 items-center justify-center text-faint"
        >
          {busy ? "…" : "⌕"}
        </span>
      </div>

      {open && (
        <div className="mt-3 rounded-2xl border border-edge bg-surface p-5">
          <div className="flex items-baseline justify-between gap-3">
            <h3 className="font-serif text-[19px] tracking-tight">
              {open.company.name}
            </h3>
            <button
              onClick={() => setOpen(null)}
              className="t text-[12.5px] text-faint hover:text-ink"
            >
              zavrieť
            </button>
          </div>
          <div className="mt-3">
            <Dossier data={open} />
          </div>
        </div>
      )}

      {!open && hits.length > 0 && (
        <ul className="mt-3 divide-y divide-edge overflow-hidden rounded-xl border border-edge">
          {hits.map((h) => (
            <li key={h.id}>
              <button
                onClick={async () => {
                  setOpen((await companyDossier(h.id)) as DossierData);
                }}
                className="t w-full px-4 py-3 text-left hover:bg-surface"
              >
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <span className="text-[14px] text-ink">{h.name}</span>
                  <span className="text-[12px] text-faint">
                    {h.has_phone ? "má telefón" : "bez telefónu"}
                  </span>
                </div>
                <p className="mt-0.5 text-[12px] text-faint">
                  {[h.municipality, h.nace_code ? naceLabel(h.nace_code) : null]
                    .filter(Boolean)
                    .join(" · ")}
                </p>
              </button>
            </li>
          ))}
        </ul>
      )}

      {!open && searched && !busy && hits.length === 0 && (
        <p className="mt-3 text-[13px] text-faint">
          Nič sa nenašlo. Skús kratší názov alebo IČO.
        </p>
      )}
    </div>
  );
}

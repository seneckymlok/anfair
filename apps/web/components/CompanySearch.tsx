"use client";

/** Find one company by name or IČO.
 *
 * The prompt box above answers "who should I be talking to". This answers
 * "what do we have on Tatrabanka" -- the question somebody asks when a name
 * comes up in a meeting, which the prompt box cannot answer at all because it
 * is built to describe a kind of company rather than name one.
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
    <div>
      <input
        value={query}
        onChange={(e) => {
          setQuery(e.target.value);
          setOpen(null);
        }}
        placeholder="Nájsť firmu podľa názvu alebo IČO"
        className="t w-full rounded-xl border border-edge bg-surface px-4 py-3 text-[14px] outline-none placeholder:text-faint focus:border-edge-2"
      />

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

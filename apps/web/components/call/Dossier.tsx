"use client";

/** Everything already known about one company, laid out to be read in the
 * ten seconds before somebody answers the phone.
 *
 * Strictly what has been gathered -- register fields, the grading prequalify
 * recorded, contacts read off the company's own pages, tenders they won.
 * Nothing here fetches or charges anything, which is what lets it open
 * instantly and why it can be the default meaning of "analysis" on a call
 * card.
 *
 * Codes are never shown raw. `org_size` answers "06" and `legal_form` answers
 * "112"; putting either on screen asks the reader to know a classification,
 * so they are left out entirely rather than displayed as noise. NACE has
 * readable names, so it appears.
 */

import { naceLabel } from "@/lib/nace";

const EUR = new Intl.NumberFormat("sk-SK", { maximumFractionDigits: 0 });

export type DossierData = {
  company: {
    id: string;
    ico: string;
    name: string;
    municipality: string | null;
    street: string | null;
    postal_code: string | null;
    nace_code: string | null;
    established_on: string | null;
    website_url: string | null;
    website_verification: string | null;
    site_signals: Record<string, unknown> | null;
  };
  statements: number;
  financials: {
    revenue_current_year: number | null;
    revenue_previous_year: number | null;
    revenue_growth_pct: number | null;
    period: string | null;
  } | null;
  contacts: {
    kind: string;
    value: string;
    role: string | null;
    confidence: string;
    source_url: string | null;
  }[];
  awards: {
    title: string | null;
    buyer: string | null;
    amount: number | null;
    currency: string | null;
    published: string | null;
    url: string | null;
  }[];
};

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex justify-between gap-4 py-1">
      <span className="shrink-0 text-[12px] text-faint">{label}</span>
      <span className="text-right text-[13px] text-ink">{children}</span>
    </div>
  );
}

export function Dossier({ data }: { data: DossierData }) {
  const c = data.company;
  const s = (c.site_signals ?? {}) as Record<string, unknown>;
  const phones = data.contacts.filter((x) => x.kind === "phone");
  const emails = data.contacts.filter((x) => x.kind === "email");

  const address = [c.street, [c.postal_code, c.municipality].filter(Boolean).join(" ")]
    .filter(Boolean)
    .join(", ");

  return (
    <div className="space-y-5 text-left">
      <section>
        <p className="text-[11px] uppercase tracking-wide text-faint">Register</p>
        <div className="mt-1.5 divide-y divide-edge">
          <Row label="IČO">{c.ico}</Row>
          {address && <Row label="Adresa">{address}</Row>}
          {c.nace_code && <Row label="Odvetvie">{naceLabel(c.nace_code)}</Row>}
          {c.established_on && (
            <Row label="Založená">{c.established_on.slice(0, 4)}</Row>
          )}
          <Row label="Podaných závierok">
            {/* Filings are the cheapest proof a company is actually trading. */}
            {data.statements}
          </Row>
        </div>
      </section>

      {data.financials && (
        <section>
          <p className="text-[11px] uppercase tracking-wide text-faint">
            Tržby (RegisterUZ)
          </p>
          <div className="mt-1.5 divide-y divide-edge">
            {data.financials.revenue_previous_year != null &&
              data.financials.revenue_current_year != null && (
                <Row label="Tržby">
                  {EUR.format(data.financials.revenue_previous_year)} →{" "}
                  {EUR.format(data.financials.revenue_current_year)} EUR
                  {data.financials.period ? ` (${data.financials.period})` : ""}
                </Row>
              )}
            {data.financials.revenue_growth_pct != null && (
              <Row label="Medziročný rast">
                {data.financials.revenue_growth_pct > 0 ? "+" : ""}
                {data.financials.revenue_growth_pct} %
              </Row>
            )}
            {data.financials.revenue_current_year == null && (
              <Row label="Tržby">nenájdené v RegisterUZ</Row>
            )}
          </div>
        </section>
      )}

      <section>
        <p className="text-[11px] uppercase tracking-wide text-faint">Web</p>
        {c.website_url ? (
          <div className="mt-1.5 divide-y divide-edge">
            <Row label="Adresa">
              <a
                href={c.website_url}
                target="_blank"
                rel="noreferrer noopener"
                className="t underline hover:text-white"
              >
                {c.website_url.replace(/^https?:\/\//, "")}
              </a>
            </Row>
            {c.website_verification && (
              <Row label="Overený">
                {c.website_verification === "ico_match"
                  ? "áno, podľa IČO na stránke"
                  : "áno, podľa názvu firmy"}
              </Row>
            )}
            {typeof s.https === "boolean" && (
              <Row label="HTTPS">{s.https ? "áno" : "nie"}</Row>
            )}
            {s.footer_year != null && (
              <Row label="Rok v pätičke">{String(s.footer_year)}</Row>
            )}
            {typeof s.has_ads === "boolean" && (
              <Row label="Reklama">
                {s.has_ads
                  ? "áno"
                  : s.ads_uncertain
                    ? "nevieme povedať"
                    : "žiadnu sme nenašli"}
              </Row>
            )}
            {c.site_signals === null && (
              <Row label="Hodnotenie">zatiaľ neprebehlo</Row>
            )}
          </div>
        ) : (
          <p className="mt-1.5 text-[13px] text-muted">Web sme nenašli.</p>
        )}
      </section>

      {(phones.length > 0 || emails.length > 0) && (
        <section>
          <p className="text-[11px] uppercase tracking-wide text-faint">Kontakty</p>
          <div className="mt-1.5 space-y-1">
            {phones.map((p) => (
              <div key={p.value} className="flex items-baseline gap-2">
                <a
                  href={`tel:${p.value.replace(/\s/g, "")}`}
                  className="t text-[14px] text-ink hover:text-white"
                >
                  {p.value}
                </a>
                {p.role && <span className="text-[12px] text-faint">{p.role}</span>}
              </div>
            ))}
            {emails.map((e) => (
              <div key={e.value} className="flex items-baseline gap-2">
                <a
                  href={`mailto:${e.value}`}
                  className="t text-[13.5px] text-muted hover:text-ink"
                >
                  {e.value}
                </a>
                {e.role && <span className="text-[12px] text-faint">{e.role}</span>}
              </div>
            ))}
          </div>
        </section>
      )}

      {data.awards.length > 0 && (
        <section>
          <p className="text-[11px] uppercase tracking-wide text-faint">
            Vyhraté verejné zákazky
          </p>
          <div className="mt-1.5 space-y-2">
            {data.awards.slice(0, 4).map((a, i) => (
              <div key={i} className="text-[13px]">
                <p className="text-ink">{a.title ?? "—"}</p>
                <p className="text-[12px] text-faint">
                  {a.buyer}
                  {a.amount
                    ? ` · ${Math.round(a.amount).toLocaleString("sk-SK")} ${a.currency ?? ""}`
                    : ""}
                  {a.published ? ` · ${a.published}` : ""}
                </p>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}

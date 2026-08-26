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
 * "112"; putting either on screen asks the reader to know a classification.
 * `org_size` now goes through the register's own published codelist, so it
 * appears as "10-19 zamestnancov" -- the band was worth having and the only
 * reason it was hidden was that nothing translated it. `legal_form` still has
 * no such table here, so it stays out. NACE has readable names.
 *
 * EVERY SECTION ALWAYS RENDERS. A block that disappears when its data is
 * missing teaches the reader to distrust the panel: they cannot tell a company
 * with no filed accounts from a panel that decided not to mention them, and
 * mid-call that hesitation costs more than the fact would have. So a missing
 * value says so in words. It is the reading half of the rule the scoring
 * already runs on -- a missing value is never evidence, and never silence.
 */

import { naceLabel } from "@/lib/nace";
import { orgSizeLabel } from "@/lib/orgSize";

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
    org_size: string | null;
    established_on: string | null;
    website_url: string | null;
    website_verification: string | null;
    site_signals: Record<string, unknown> | null;
  };
  statements: number;
  /** Always present. `checked` is false when the register has not been read
   * for this company yet, which is a different thing from having read it and
   * found nothing, and the panel says which. */
  financials: {
    checked: boolean;
    revenue_current_year: number | null;
    revenue_previous_year: number | null;
    revenue_growth_pct: number | null;
    profit_current_year: number | null;
    profit_previous_year: number | null;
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

function Row({
  label,
  children,
  muted,
}: {
  label: string;
  children: React.ReactNode;
  /** For a row whose answer is "we do not know". Same row, dimmer, so the
   * absence is legible without being loud. */
  muted?: boolean;
}) {
  return (
    <div className="flex justify-between gap-4 py-1">
      <span className="shrink-0 text-[12px] text-faint">{label}</span>
      <span
        className={`text-right text-[13px] ${muted ? "text-faint" : "text-ink"}`}
      >
        {children}
      </span>
    </div>
  );
}

/** A number that has a sign worth seeing. A loss is the single most useful
 * thing on this panel and it must never read as just another figure. */
function Money({ value }: { value: number }) {
  const negative = value < 0;
  return (
    <span className={negative ? "text-danger" : "text-ink"}>
      {negative ? "−" : ""}
      {EUR.format(Math.abs(value))} EUR
    </span>
  );
}

export function Dossier({ data }: { data: DossierData }) {
  const c = data.company;
  const s = (c.site_signals ?? {}) as Record<string, unknown>;
  const phones = data.contacts.filter((x) => x.kind === "phone");
  const emails = data.contacts.filter((x) => x.kind === "email");

  const address = [
    c.street,
    [c.postal_code, c.municipality].filter(Boolean).join(" "),
  ]
    .filter(Boolean)
    .join(", ");
  const fin = data.financials;
  // Two different absences, said differently. "Not read yet" is our gap and
  // will fill itself; "read, nothing there" is a fact about the company.
  const unknownFinancials = fin?.checked
    ? "v RegisterUZ sme nenašli"
    : "zatiaľ sme nečítali";

  return (
    <div className="space-y-5 text-left">
      <section>
        <p className="text-[11px] uppercase tracking-wide text-faint">
          Register
        </p>
        <div className="mt-1.5 divide-y divide-edge">
          <Row label="IČO">{c.ico}</Row>
          {address && <Row label="Adresa">{address}</Row>}
          {c.nace_code ? (
            <Row label="Odvetvie">{naceLabel(c.nace_code)}</Row>
          ) : (
            <Row label="Odvetvie" muted>
              neuvedené
            </Row>
          )}
          <Row label="Veľkosť" muted={!orgSizeLabel(c.org_size)}>
            {orgSizeLabel(c.org_size) ?? "register neuvádza"}
          </Row>
          {c.established_on ? (
            <Row label="Založená">{c.established_on.slice(0, 4)}</Row>
          ) : (
            <Row label="Založená" muted>
              neuvedené
            </Row>
          )}
          <Row label="Podaných závierok" muted={data.statements === 0}>
            {/* Filings are the cheapest proof a company is actually trading. */}
            {data.statements === 0 ? "žiadna" : data.statements}
          </Row>
        </div>
      </section>

      {/* Always drawn, even when nothing is known. Money is the first thing
          anybody wants off this panel, and a section that quietly is not there
          is indistinguishable from a company that files nothing. */}
      <section>
        <p className="text-[11px] uppercase tracking-wide text-faint">
          Hospodárenie (RegisterUZ)
        </p>
        <div className="mt-1.5 divide-y divide-edge">
          <Row label="Tržby" muted={fin?.revenue_current_year == null}>
            {fin?.revenue_current_year != null ? (
              <>
                {fin.revenue_previous_year != null && (
                  <span className="text-faint">
                    {EUR.format(fin.revenue_previous_year)} →{" "}
                  </span>
                )}
                <Money value={fin.revenue_current_year} />
              </>
            ) : (
              unknownFinancials
            )}
          </Row>
          {fin?.revenue_growth_pct != null && (
            <Row label="Medziročný rast">
              <span
                className={
                  fin.revenue_growth_pct > 0
                    ? "text-lime-strong"
                    : "text-danger"
                }
              >
                {fin.revenue_growth_pct > 0 ? "+" : ""}
                {fin.revenue_growth_pct} %
              </span>
            </Row>
          )}
          {/* Profit, because turnover on its own is a trap: a company can bill
              two million and keep nothing, and congratulating them on growth
              in a year they lost money ends the call on the spot. */}
          <Row label="Zisk po zdanení" muted={fin?.profit_current_year == null}>
            {fin?.profit_current_year != null ? (
              <>
                {fin.profit_previous_year != null && (
                  <span className="text-faint">
                    {EUR.format(fin.profit_previous_year)} →{" "}
                  </span>
                )}
                <Money value={fin.profit_current_year} />
              </>
            ) : fin?.checked ? (
              "závierka ho neuvádza"
            ) : (
              unknownFinancials
            )}
          </Row>
          {fin?.period && (
            <Row label="Za obdobie" muted>
              {fin.period.replace("..", " až ")}
            </Row>
          )}
        </div>
      </section>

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

      <section>
        <p className="text-[11px] uppercase tracking-wide text-faint">
          Kontakty
        </p>
        {phones.length === 0 && emails.length === 0 ? (
          <p className="mt-1.5 text-[13px] text-muted">
            Okrem čísla vo fronte sme na ich stránke nič ďalšie nenašli.
          </p>
        ) : (
          <div className="mt-1.5 space-y-1">
            {phones.map((p) => (
              <div key={p.value} className="flex items-baseline gap-2">
                <a
                  href={`tel:${p.value.replace(/\s/g, "")}`}
                  className="t text-[14px] text-ink hover:text-white"
                >
                  {p.value}
                </a>
                {p.role && (
                  <span className="text-[12px] text-faint">{p.role}</span>
                )}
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
                {e.role && (
                  <span className="text-[12px] text-faint">{e.role}</span>
                )}
              </div>
            ))}
          </div>
        )}
      </section>

      <section>
        <p className="text-[11px] uppercase tracking-wide text-faint">
          Vyhraté verejné zákazky
        </p>
        {data.awards.length === 0 ? (
          <p className="mt-1.5 text-[13px] text-muted">
            Žiadne. Sledujeme nadlimitné zákazky z TED, menšie z vestníka ÚVO
            zatiaľ nemáme.
          </p>
        ) : (
          <div className="mt-1.5 space-y-2">
            {data.awards.slice(0, 4).map((a, i) => (
              <div key={i} className="text-[13px]">
                <p className="text-ink">{a.title ?? "bez názvu"}</p>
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
        )}
      </section>
    </div>
  );
}

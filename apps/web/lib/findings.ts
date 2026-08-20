/** The dossier: turns a lead's raw scrape results into the structured,
 * source-linked findings the user actually sees. Every finding traces to the
 * job that produced it; a "nothing found" is displayed as honestly as a hit —
 * the product's credibility rests on never dressing absence up as evidence.
 *
 * Source links are only ones verified to resolve: finstat.sk/{ico} (company
 * profile), pagespeed.web.dev/analysis?url= (Lighthouse report). RegisterUZ
 * and RPO get root links — their deep-link formats are not stable. */

export type ScrapeJobRow = {
  scraper_key: string;
  status: string;
  result: Record<string, unknown> | null;
  finished_at: string | null;
};

export type CompanyRow = {
  id: string;
  name: string;
  ico: string;
  country: string;
  website_url: string | null;
  website_verification: string | null;
};

/** A public contract this company won. The only fact in the system carrying a
 * date, which is what makes it the "why now" rather than one more attribute. */
export type AwardRow = {
  notice_number: string;
  buyer_name: string | null;
  title: string | null;
  amount: number | null;
  currency: string | null;
  publication_date: string;
  source_url: string;
  /** How many wins this company has inside the window. Shown because "won two
   * contracts this quarter" is a different prospect from "won one". */
  total?: number;
};

export type ContactRow = {
  kind: "email" | "phone" | "person";
  value: string;
  role: string | null;
  source_kind: string;
  source_url: string | null;
  confidence: string;
};

export type Finding = {
  label: string;
  value: string;
  /** hit = a signal worth acting on (highlighted), info = context, miss = checked, nothing there */
  tone: "hit" | "info" | "miss";
  source?: { label: string; href: string };
};

/** Slovak labels for the research progress panel, in pipeline order. */
export const SCRAPER_LABELS: Record<string, string> = {
  registry_lookup: "Štátny register (RPO)",
  contact_discovery: "Hľadanie kontaktov",
  financial_growth: "Finančné výkazy (RegisterUZ)",
  website_discovery: "Hľadanie a overenie webu",
  ad_pixel_detect: "Detekcia reklamných meraní",
  tech_failure_grade: "Technický audit webu",
};

const EUR = new Intl.NumberFormat("sk-SK", { maximumFractionDigits: 0 });

/** Slovak names for the specific Lighthouse audits ux_failure can cite —
 * short enough to sit in one findings line, concrete enough to survive
 * Step C's fact-check against extraction_facts. */
const UX_ISSUE_LABELS: Record<string, string> = {
  "color-contrast": "slabý farebný kontrast",
  "link-name": "odkazy bez popisu",
  "button-name": "tlačidlá bez popisu",
  "errors-in-console": "chyby v konzole",
};

export const SIGNAL_LABELS: Record<string, string> = {
  recent_award: "Čerstvá verejná zákazka",
  financial_growth: "Rast tržieb",
  ad_spend: "Aktívne reklamy",
  no_ad_spend: "Žiadne aktívne reklamy",
  tech_failure: "Technické nedostatky webu",
  ux_failure: "Slabá použiteľnosť webu",
  active_and_incorporated: "Aktívna a zapísaná firma",
};

/** "pred 3 dňami" reads as urgency; a raw date does not. */
export function daysAgoLabel(iso: string): string {
  const days = Math.max(
    0,
    Math.floor((Date.now() - +new Date(iso)) / 86_400_000),
  );
  if (days === 0) return "dnes";
  if (days === 1) return "včera";
  if (days < 5) return `pred ${days} dňami`;
  if (days < 60) return `pred ${days} dňami`;
  return `pred ${Math.round(days / 30)} mesiacmi`;
}

export function formatAward(award: AwardRow): string {
  const parts: string[] = [];
  if (award.title) parts.push(award.title);
  if (award.buyer_name) parts.push(`obstarávateľ ${award.buyer_name}`);
  if (award.amount != null) {
    parts.push(`${EUR.format(award.amount)} ${award.currency ?? "EUR"}`);
  }
  return parts.join(" · ");
}

export const STATUS_LABELS: Record<string, string> = {
  new: "nový",
  queued: "v poradí",
  contacted: "oslovený",
  replied: "odpovedal",
  interested: "má záujem",
  won: "získaný",
  lost: "stratený",
  do_not_contact: "nekontaktovať",
  needs_manual_review: "na ručnú kontrolu",
};

function latestPerScraper(jobs: ScrapeJobRow[]): Map<string, ScrapeJobRow> {
  const map = new Map<string, ScrapeJobRow>();
  for (const job of [...jobs].sort(
    (a, b) => +new Date(a.finished_at ?? 0) - +new Date(b.finished_at ?? 0),
  )) {
    if (job.status === "succeeded" || !map.has(job.scraper_key)) {
      map.set(job.scraper_key, job);
    }
  }
  return map;
}

export function deriveFindings(
  company: CompanyRow,
  jobs: ScrapeJobRow[],
  award?: AwardRow | null,
): Finding[] {
  const latest = latestPerScraper(jobs);
  const findings: Finding[] = [];
  const currentYear = new Date().getFullYear();

  // ── Public contract ──
  // First on purpose: it is the only dated fact, so it is the reason to write
  // today rather than one more attribute that was already true last month.
  if (award) {
    findings.push({
      label: "Verejná zákazka",
      value: `${formatAward(award)} · ${daysAgoLabel(award.publication_date)}`,
      tone: "hit",
      source: { label: "TED", href: award.source_url },
    });
  }

  // ── Registry ──
  const reg = latest.get("registry_lookup");
  if (reg?.status === "succeeded" && reg.result) {
    const r = reg.result;
    const bits: string[] = [];
    if (r.legal_form) bits.push(String(r.legal_form));
    if (r.established_on)
      bits.push(`založená ${String(r.established_on).slice(0, 4)}`);
    bits.push(r.active ? "aktívna" : "neaktívna");
    findings.push({
      label: "Spoločnosť",
      value: bits.join(", "),
      tone: r.active ? "info" : "miss",
      source: { label: "RPO", href: "https://rpo.statistics.sk" },
    });
    if (r.nace_code) {
      findings.push({
        label: "Odvetvie (NACE)",
        value: String(r.nace_code),
        tone: "info",
        source: { label: "RPO", href: "https://rpo.statistics.sk" },
      });
    }
  }

  // ── Financials ──
  const fin = latest.get("financial_growth");
  if (fin?.status === "succeeded" && fin.result) {
    const r = fin.result;
    if (r.revenue_previous_year != null && r.revenue_current_year != null) {
      findings.push({
        label: "Tržby",
        value: `${EUR.format(Number(r.revenue_previous_year))} → ${EUR.format(Number(r.revenue_current_year))} EUR${r.period ? ` (${r.period})` : ""}`,
        tone: "info",
        source: { label: "RegisterUZ", href: "https://www.registeruz.sk" },
      });
    }
    if (r.revenue_growth_pct != null) {
      const pct = Number(r.revenue_growth_pct);
      findings.push({
        label: "Medziročný rast",
        value: `${pct > 0 ? "+" : ""}${pct} %`,
        tone: pct >= 15 ? "hit" : "info",
        source: { label: "RegisterUZ", href: "https://www.registeruz.sk" },
      });
    }
  } else if (fin?.status === "failed") {
    findings.push({
      label: "Finančné výkazy",
      value: "nenájdené v RegisterUZ",
      tone: "miss",
    });
  }

  // ── Website ──
  const disco = latest.get("website_discovery");
  if (company.website_url) {
    const verification =
      company.website_verification === "ico_match"
        ? "overené podľa IČO na stránke"
        : company.website_verification === "name_match"
          ? "overené podľa názvu"
          : "zadané ručne";
    findings.push({
      label: "Web",
      value: `${company.website_url.replace(/^https?:\/\//, "")} · ${verification}`,
      tone: "info",
      source: { label: "otvoriť", href: company.website_url },
    });
  } else if (disco?.status === "succeeded" && disco.result) {
    const checked = (disco.result.candidates_checked as string[]) ?? [];
    findings.push({
      label: "Web",
      value: `overiteľný web sa nenašiel (skontrolovaných ${checked.length} domén)`,
      tone: "miss",
    });
  }

  // ── Ads ──
  const ads = latest.get("ad_pixel_detect");
  if (ads?.status === "succeeded" && ads.result) {
    const r = ads.result;
    const platforms = (r.ad_platforms_detected as string[]) ?? [];
    if (platforms.length > 0) {
      const names = platforms
        .map((p) => ({ google_ads: "Google Ads", meta: "Meta" })[p] ?? p)
        .join(", ");
      const ids = [r.google_ads_conversion_id, r.meta_pixel_id]
        .filter(Boolean)
        .join(", ");
      findings.push({
        label: "Reklamné meranie",
        value: `${names}${ids ? ` (${ids})` : ""}`,
        tone: "hit",
        source: company.website_url
          ? { label: "web", href: company.website_url }
          : undefined,
      });
    } else {
      findings.push({
        label: "Reklamné meranie",
        value: "žiadne aktívne meranie na webe",
        tone: "miss",
      });
    }
  }

  // ── Tech audit ──
  const tech = latest.get("tech_failure_grade");
  if (tech?.status === "succeeded" && tech.result) {
    const r = tech.result;
    if (r.mobile_lighthouse_score != null) {
      const score = Number(r.mobile_lighthouse_score);
      findings.push({
        label: "Rýchlosť na mobile",
        value: `Lighthouse ${score}/100`,
        tone: score < 50 ? "hit" : "info",
        source: company.website_url
          ? {
              label: "PageSpeed report",
              href: `https://pagespeed.web.dev/analysis?url=${encodeURIComponent(company.website_url)}`,
            }
          : undefined,
      });
    }
    if (r.https_enabled === false) {
      findings.push({ label: "HTTPS", value: "chýba", tone: "hit" });
    }
    if (r.footer_copyright_year != null) {
      const year = Number(r.footer_copyright_year);
      if (currentYear - year > 2) {
        findings.push({
          label: "Pätička webu",
          value: `stále uvádza rok ${year}`,
          tone: "hit",
        });
      }
    }
    const stack = (r.tech_stack as string[]) ?? [];
    if (stack.length > 0) {
      findings.push({
        label: "Technológie",
        value: stack.join(", "),
        tone: "info",
      });
    }

    // ── Použiteľnosť (UX) ──
    // Same PSI call as the speed score above, different Lighthouse category:
    // this is measured accessibility, not a visual opinion, and every issue
    // named here is one a prospect can reproduce in their own browser.
    if (r.accessibility_score != null) {
      const score = Number(r.accessibility_score);
      const issues = (r.ux_issues as { id: string; title: string }[]) ?? [];
      findings.push({
        label: "Použiteľnosť",
        value:
          issues.length > 0
            ? `Lighthouse ${score}/100 · ${issues.map((i) => UX_ISSUE_LABELS[i.id] ?? i.id).join(", ")}`
            : `Lighthouse ${score}/100`,
        tone: score < 70 ? "hit" : "info",
        source: company.website_url
          ? {
              label: "PageSpeed report",
              href: `https://pagespeed.web.dev/analysis?url=${encodeURIComponent(company.website_url)}`,
            }
          : undefined,
      });
    }
  }

  return findings;
}

/** A lead is "thin" when research settled and produced nothing to act on:
 * no verified website, no financials, score 0. */
export function isThin(
  company: CompanyRow,
  jobs: ScrapeJobRow[],
  score: number,
): boolean {
  // A won contract alone scores, so score > 0 already covers it; the check is
  // spelled out because "thin" must never hide a company the state just paid.
  if (score > 0 || company.website_url) return false;
  const fin = jobs.find(
    (j) => j.scraper_key === "financial_growth" && j.status === "succeeded",
  );
  return !fin;
}

export function pendingJobs(jobs: ScrapeJobRow[]): number {
  return jobs.filter((j) => j.status === "queued" || j.status === "running")
    .length;
}

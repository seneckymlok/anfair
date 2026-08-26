/** Organisation size, as employee bands.
 *
 * `companies.org_size\` stores the raw RPO code ("06"), which is unreadable on
 * screen: asking somebody mid-call to know a classification is the opposite of
 * making the screen useful. This is the official codelist, fetched from
 * registeruz.sk/cruz-public/api/velkosti-organizacie and written out verbatim
 * rather than typed from memory. Getting a band wrong would put a false fact
 * about a company in front of somebody who is about to ring it, which is the
 * one thing this product exists not to do.
 *
 * Generated 2026-08-26. Codes are stable; if the register ever adds one,
 * an unmapped code returns null and the caller shows nothing rather than a
 * guess.
 */
export const ORG_SIZE: Record<string, string> = {
  "00": "nezistený",
  "01": "0 zamestnancov",
  "02": "1 zamestnanec",
  "03": "2 zamestnanci",
  "04": "3-4 zamestnanci",
  "05": "5-9 zamestnancov",
  "06": "10-19 zamestnancov",
  "07": "20-24 zamestnancov",
  "11": "25-49 zamestnancov",
  "12": "50-99 zamestnancov",
  "21": "100-149 zamestnancov",
  "22": "150-199 zamestnancov",
  "23": "200-249 zamestnancov",
  "24": "250-499 zamestnancov",
  "25": "500-999 zamestnancov",
  "31": "1000-1999 zamestnancov",
  "32": "2000-2999 zamestnancov",
  "33": "3000-3999 zamestnancov",
  "34": "4000-4999 zamestnancov",
  "35": "5000-9999 zamestnancov",
  "36": "10000-19999 zamestnancov",
  "37": "20000-29999 zamestnancov",
  "38": "30000+ zamestnancov",
};

/** The readable band, or null when the register said "nezistený" (code 00) or
 * sent a code this table does not know. Both mean the same thing to a reader:
 * there is nothing to show. */
export function orgSizeLabel(code: string | null | undefined): string | null {
  if (!code || code === "00") return null;
  return ORG_SIZE[code] ?? null;
}

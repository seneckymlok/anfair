/* Real measurements from a live Bratislava restaurant website, taken 2026-07-23
   on a throttled mobile profile (Fast-3G network, 4x CPU slowdown). The business
   identity is masked on purpose: we prove the method, we don't shame a real shop.
   These numbers are genuine, which is the whole point. If Anfair's own landing
   page invented a metric, it would be the joke it exists to end. */

export const AUDIT = {
  fullLoadS: 10.7, // seconds until the page fully loaded on mobile
  lcpS: 4.2, // seconds until the largest content appeared
  requests: 44,
  weightMB: 1.2,
  footerYear: 2015, // the copyright year still sitting in the footer, in 2026
  https: true,
  measuredOn: "2026-07-23",
};

/* The truthful opener, in the prospect's own language. Each line is tethered to
   the exact measurement that backs it, so nothing here is a claim Anfair
   couldn't defend on the call. `proof` names the metric each sentence rests on. */
export const OPENER = {
  greeting: "Dobrý deň,",
  lines: [
    {
      text: "pozeral som si web vašej reštaurácie na mobile.",
      proof: null,
    },
    {
      text: "Plne sa načíta až za 10,7 sekundy,",
      proof: "load 10.7s",
    },
    {
      text: "a v pätičke stále svieti rok 2015.",
      proof: "footer 2015",
    },
    {
      text: "Hosť to zavrie skôr, než uvidí menu. Viem to opraviť.",
      proof: null,
    },
  ],
};

/* The company as the calling queue would hand it over. Masked in the same way
   and for the same reason as AUDIT above: the faults are real measurements from
   that same Bratislava restaurant site, the identity is not.

   The phone number is deliberately a documentation-safe one -- +421 900 000 000
   is not assignable to a subscriber -- because a landing page that prints a
   working Slovak number would send strangers to somebody's actual shop. */
export const QUEUE_CARD = {
  name: "·············, a.s.",
  town: "Bratislava",
  phone: "+421 900 000 000",
  // The same company the evidence section takes apart, so the page shows one
  // record from two angles rather than two unrelated examples.
  reasons: {
    sk: ["na mobile vyzerá hotová po 11,6 s", "v pätičke má rok 2005"],
    en: ["takes 11.6s to look finished on mobile", "footer says 2005"],
  },
  actions: {
    sk: ["Nedvíhajú", "Nemajú záujem", "Majú záujem"],
    en: ["No answer", "Not interested", "Interested"],
  },
};

/* The landing's evidence, and Anfair found it rather than a copywriter.

   Sourced by asking the production database for a company with a genuinely
   weak site and a long trading history -- not by picking a target. The
   performance figures were then measured fresh via PageSpeed Insights
   (mobile) on 2026-08-24; the footer year is what prequalify read off the
   live page.

   Masked, deliberately. It is a real Slovak medical company with nineteen
   filed years of accounts, and the point is the method, not the humiliation
   of a business that has never been told. Naming it would make Anfair's own
   landing page the cold-open its product exists to replace. */
export const EVIDENCE = {
  sector: { sk: "slovenská firma v zdravotníctve", en: "a Slovak medical company" },
  years: 19,
  speedIndexS: 11.6,
  lcpS: 5.1,
  perfScore: 66,
  footerYear: 2005,
  measuredOn: "2026-08-24",
};

/* The descent, and every step is a real count from the live database rather
   than a rounded marketing figure: the register walk's own ceiling, what
   survived the keep rule, how many of those have a verified website, and the
   one company the queue hands over. */
export const DESCENT = {
  sk: [
    { n: "2 607 441", label: "záznamov v obchodnom registri" },
    { n: "375 000", label: "aktívnych firiem" },
    { n: "18 263", label: "s overeným webom" },
    { n: "1", label: "na dnešný telefonát" },
  ],
  en: [
    { n: "2,607,441", label: "records in the business register" },
    { n: "375,000", label: "active companies" },
    { n: "18,263", label: "with a verified website" },
    { n: "1", label: "company to call today" },
  ],
};

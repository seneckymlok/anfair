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
  name: "Reštaurácia ·······",
  town: "Bratislava",
  phone: "+421 900 000 000",
  reasons: {
    sk: ["web sa na mobile načítava 10,7 s", "v pätičke majú rok 2015"],
    en: ["takes 10.7s to load on mobile", "footer still says 2015"],
  },
  actions: {
    sk: ["Nedvíhajú", "Nemajú záujem", "Majú záujem"],
    en: ["No answer", "Not interested", "Interested"],
  },
};

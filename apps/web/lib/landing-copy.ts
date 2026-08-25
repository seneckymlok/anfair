/** Every word on the landing page, both languages side by side.
 *
 * A dictionary rather than an i18n library: this is one page, the project
 * takes no new dependencies without a reason, and a library would buy
 * pluralisation and date formatting that a landing page does not use.
 *
 * The two languages sit in the same object on purpose. Split across files they
 * drift -- a line gets rewritten in Slovak and the English keeps saying the old
 * thing for a month, and nobody notices because nobody reads the page they do
 * not speak.
 *
 * Slovak is the original. The buyer is a Slovak web studio, the product speaks
 * Slovak to their prospects, and English is the translation -- not the other
 * way round.
 */

export type Lang = "sk" | "en";

export const LANDING = {
  sk: {
    htmlLang: "sk",
    other: { href: "/en", label: "EN" },
    nav: { signIn: "Prihlásiť sa", waitlist: "Chcem prístup" },

    hero: {
      eyebrow: "Pre webové štúdiá a agentúry",
      // The promise is the morning, not the technology: you open it and it
      // tells you who to ring. The old headline stopped at "we know who needs
      // you", which is a database. This ends at an action.
      title: "Ráno otvoríš Anfair.",
      titleAccent: "Povie ti, komu zavolať.",
      body:
        "Nie zoznam na prebranie. Jedna firma naraz — s číslom, s dôvodom, prečo práve oni, a s tým, čo im povedať. Bez jediného vymysleného slova.",
      cta: "Chcem prístup",
      note: "Pripravujeme. Napíš e-mail a ozveme sa, keď púšťame ďalších.",
    },


    problem: {
      kicker: "01 — problém",
      title: "Weby robíš dobre. Nájsť toho, kto ho potrebuje, je tá ťažká časť.",
      body_1: "Pipeline stíchne, odporúčania vyschnú a ",
      body_strike: "„dobrý deň, robíme weby, máte záujem?\u201c",
      body_2: " sa maže za pol sekundy. Tak hádaš, kto by mohol potrebovať, a dúfaš.",
      turn: "Dá sa to vedieť aj inak.",
    },

    honesty: {
      title_1: "Čo Anfair nevie zmerať,",
      title_2: "to netvrdí.",
      body:
        "Nikdy nepošleš vetu, za ktorou by si si na telefóne nevedel stáť. Keď sa stránka nedá načítať, dostaneš prázdno — nie odhad.",
    },
    scale: {
      kicker: "Čo už je pozbierané",
      title: "Celé Slovensko, nie vzorka.",
      body:
        "Anfair si nekupuje databázy. Prechádza verejné registre sám a to, čo nájde, si overuje na živých stránkach.",
      stats: [
        { n: "375 000", label: "firiem z obchodného registra" },
        { n: "486 706", label: "domén .sk v indexe" },
        { n: "0", label: "vymyslených údajov" },
      ],
    },

    steps: {
      kicker: "Ako to funguje",
      one: {
        kicker: "01 — Povedz to normálne",
        title: "Napíš, koho hľadáš. Tak, ako by si to povedal kamarátovi.",
        body: "Žiadne filtre, žiadne kupované zoznamy. Vety sú celé rozhranie.",
      },
      two: {
        kicker: "02 — Prejde register",
        title: "Anfair prejde register a potom sa pozrie na každý web.",
        body:
          "Vytiahne firmy, ktoré sedia, a nechá len tie, ktorým ich vlastná stránka reálne škodí.",
      },
      three: {
        kicker: "03 — Zmeria to",
        title: "Zmeria ich web. Naozaj.",
        body:
          "Rýchlosť na mobile, zabezpečenie, ako je starý. Čísla nižšie sú zo skutočného merania. Firma je zakrytá, chyby sú pravé.",
      },
      four: {
        kicker: "04 — Podá ti ju",
        title: "A potom ti dá číslo.",
        body:
          "Jedna firma, jedno číslo, jeden dôvod. Kým na nej pracuješ, nikto iný z tímu ju nedostane.",
      },
      five: {
        kicker: "05 — Alebo napíš",
        title: "Napíše prvú správu. Po slovensky.",
        body:
          "Každá veta sa opiera o niečo, čo Anfair nameral. Nič vymyslené a ide to poslať tak, ako je.",
      },
    },

    why: {
      title: "Prečo to nie je ďalší zoznam kontaktov",
      body:
        "Zoznam ti predá ktokoľvek. Anfair ti nedá zoznam — dá ti jednu firmu, dôvod a číslo, a ďalšiu až keď tú prvú vybavíš. To je rozdiel medzi dátami a prácou, ktorá sa dá odrobiť.",
      closing: "Čestné meno pre nečestnú výhodu.",
    },

    waitlist: {
      kicker: "Skorý prístup",
      title: "Púšťame prvé štúdiá.",
      body:
        "Zatiaľ to nie je verejné. Nechaj e-mail a ozveme sa, keď otvoríme ďalšie miesta.",
    },

    footer: { rights: "© 2026 Anfair" },
  },

  en: {
    htmlLang: "en",
    other: { href: "/", label: "SK" },
    nav: { signIn: "Sign in", waitlist: "Request access" },

    hero: {
      eyebrow: "For web studios and agencies",
      title: "Open Anfair in the morning.",
      titleAccent: "It tells you who to call.",
      body:
        "Not a list to pick through. One company at a time — with the number, the reason it is them, and what to say. Without a single invented word.",
      cta: "Request access",
      note: "In the works. Leave an email and we will write when we open more seats.",
    },


    problem: {
      kicker: "01 — the problem",
      title: "You build great sites. Finding who needs one is the hard part.",
      body_1: "The pipeline goes quiet, referrals dry up, and ",
      body_strike: "\u201chi, we build websites, interested?\u201d",
      body_2: " gets deleted in half a second. So you guess who might need you, and hope.",
      turn: "There is a better way to know.",
    },

    honesty: {
      title_1: "If Anfair can\u2019t measure it,",
      title_2: "Anfair won\u2019t claim it.",
      body:
        "You never send a word you can\u2019t stand behind on the call. When a site can\u2019t be reached, you get a gap, never a guess.",
    },
    scale: {
      kicker: "Already gathered",
      title: "The whole country, not a sample.",
      body:
        "Anfair buys no databases. It walks the public registers itself, then checks what it finds against the live websites.",
      stats: [
        { n: "375,000", label: "companies from the register" },
        { n: "486,706", label: ".sk domains indexed" },
        { n: "0", label: "invented figures" },
      ],
    },

    steps: {
      kicker: "How it works",
      one: {
        kicker: "01 — Say it plainly",
        title: "Say who you want. The way you'd say it to a friend.",
        body: "No filters to learn, no lists to buy. Plain words are the whole interface.",
      },
      two: {
        kicker: "02 — It sweeps",
        title: "Anfair sweeps the register, then looks at every site.",
        body:
          "It pulls every company that fits, and keeps only the ones whose live website is actually letting them down.",
      },
      three: {
        kicker: "03 — It measures",
        title: "It measures the site. For real.",
        body:
          "Mobile speed, security, how old it is. The numbers below are from an actual audit. The business is masked; the faults are real.",
      },
      four: {
        kicker: "04 — It hands it over",
        title: "And then it gives you the number.",
        body:
          "One company, one number, one reason. While it is yours, nobody else on the team can be given it.",
      },
      five: {
        kicker: "05 — Or write",
        title: "It writes the opener. In their language.",
        body:
          "Every sentence is tied to something it measured. Nothing invented, and it's ready to send.",
      },
    },

    why: {
      title: "Why this isn't another contact list",
      body:
        "Anyone will sell you a list. Anfair doesn't give you a list — it gives you one company, a reason and a number, and the next one only once you've dealt with it. That is the difference between data and work you can actually do.",
      closing: "An honest name for an unfair advantage.",
    },

    waitlist: {
      kicker: "Early access",
      title: "We're letting the first studios in.",
      body:
        "It isn't public yet. Leave an email and we'll write when the next seats open.",
    },

    footer: { rights: "© 2026 Anfair" },
  },
} as const;

export type Copy = (typeof LANDING)["sk"];

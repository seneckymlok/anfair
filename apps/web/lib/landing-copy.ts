/** Every word on the landing page, both languages in one object.
 *
 * A dictionary, not an i18n library: one page, no pluralisation, no dates, and
 * the project takes no dependency without a reason. Side by side rather than
 * in two files because split copies drift, and nobody proofs the language they
 * do not speak.
 *
 * Slovak is the original. English is the translation.
 *
 * ON THE VOICE, because the first two drafts failed on it.
 *
 * No em dashes. Slovak uses them rarely and they are a tell.
 *
 * No "not X, but Y". Every section of the previous draft was built on that
 * inversion (others give you a tool, we give you someone to call / it isn't
 * more features, it's fewer / no copywriter found this, Anfair did). One is a
 * flourish; five is a template, and it reads as written by a machine because
 * it is the shape a machine reaches for.
 *
 * Statements of fact, in the order somebody would say them out loud. A number
 * needs no frame. "Nikto im to nepovedal" survives from the last draft because
 * it is plain and true, not because it is clever.
 */

export type Lang = "sk" | "en";

export const LANDING = {
  sk: {
    other: { href: "/en", label: "EN" },
    nav: { signIn: "Prihlásiť sa", waitlist: "Chcem prístup" },

    hero: {
      eyebrow: "Pre webové štúdiá",
      title: "2 607 441 záznamov.",
      titleAccent: "Jedna karta.",
      body:
        "Prešli sme celý slovenský obchodný register a pozreli sa na weby firiem, ktoré v ňom sú. Dostanete jednu firmu naraz. Meno, telefónne číslo a to, čo má na webe zle.",
      note: "Zatiaľ púšťame prvé štúdiá. Nechajte e-mail.",
    },

    form: {
      placeholder: "vas@studio.sk",
      submit: "Chcem prístup",
      submitting: "Zapisujem…",
      aria: "E-mailová adresa",
      small:
        "Začíname na Slovensku a v Česku. Žiadny spam, jeden e-mail, keď príde rad na vás.",
    },

    contrast: {
      kicker: "Ako to funguje",
      title: "Celá práca je jedna karta a tri tlačidlá.",
      old: {
        label: "Bežný postup",
        steps: [
          "kúpiť databázu",
          "vytriediť v tabuľke",
          "prejsť weby jeden po druhom",
          "vymyslieť, čo napísať",
          "sledovať v CRM",
        ],
      },
      neu: { label: "V Anfaire", steps: ["otvoriť", "zavolať"] },
      body:
        "Nie je čo nastavovať a nie je sa čo učiť. Firma, ktorú máte na obrazovke, je rezervovaná pre vás, takže ju nikto iný z tímu medzitým nedostane. Keď ju vybavíte, príde ďalšia.",
    },

    evidence: {
      kicker: "Príklad z databázy",
      title: "Takto vyzerá jeden záznam.",
      lead: "Spýtali sme sa databázy na firmu so zaostávajúcim webom. Vrátila toto:",
      lines: [
        { k: "odvetvie", v: "zdravotníctvo" },
        { k: "účtovné závierky", v: "19 rokov po sebe" },
        { k: "kým stránka na mobile vyzerá hotová", v: "11,6 s" },
        { k: "rok v pätičke", v: "2005" },
      ],
      punch: "Nikto im to nepovedal.",
      body:
        "Merané 24. augusta 2026 nástrojom Lighthouse na mobilnom pripojení. Názov firmy neuvádzame, hoci ho v databáze máme.",
    },

    honest: {
      title: "Čo Anfair nenameria, to nenapíše.",
      body:
        "Ak sa stránka nedá načítať, pole ostane prázdne. Nedostanete odhad ani pravdepodobnosť. Na telefóne tak poviete len to, čo je overené.",
    },

    close: {
      kicker: "Skorý prístup",
      title: "Púšťame prvé štúdiá.",
      body:
        "Zatiaľ to nie je verejné. Nechajte e-mail a napíšeme, keď otvoríme ďalšie miesta.",
      closing: "Čestné meno pre nečestnú výhodu.",
    },

    footer: { rights: "© 2026 Anfair" },
  },

  en: {
    other: { href: "/", label: "SK" },
    nav: { signIn: "Sign in", waitlist: "Request access" },

    hero: {
      eyebrow: "For web studios",
      title: "2,607,441 records.",
      titleAccent: "One card.",
      body:
        "We went through the entire Slovak business register and looked at the websites of the companies in it. You get one company at a time. A name, a phone number, and what is wrong with their site.",
      note: "We are letting the first studios in. Leave an email.",
    },

    form: {
      placeholder: "you@studio.com",
      submit: "Request access",
      submitting: "Adding you…",
      aria: "Email address",
      small:
        "Starting with Slovakia and Czechia. No spam, one email when it is your turn.",
    },

    contrast: {
      kicker: "How it works",
      title: "The whole job is one card and three buttons.",
      old: {
        label: "The usual way",
        steps: [
          "buy a database",
          "sort it in a spreadsheet",
          "open every site by hand",
          "work out what to say",
          "track it in a CRM",
        ],
      },
      neu: { label: "In Anfair", steps: ["open it", "call"] },
      body:
        "There is nothing to set up and nothing to learn. The company on your screen is reserved for you, so nobody else on the team is given it in the meantime. When you are done, the next one arrives.",
    },

    evidence: {
      kicker: "An example from the database",
      title: "This is what one record looks like.",
      lead: "We asked the database for a company with a lagging website. It returned this:",
      lines: [
        { k: "sector", v: "healthcare" },
        { k: "years of filed accounts", v: "19 in a row" },
        { k: "until the page looks finished on mobile", v: "11.6s" },
        { k: "year in the footer", v: "2005" },
      ],
      punch: "Nobody has told them.",
      body:
        "Measured on 24 August 2026 with Lighthouse on a mobile connection. We are not naming the company, although we have the name in the database.",
    },

    honest: {
      title: "If Anfair did not measure it, it does not write it.",
      body:
        "If a page cannot be loaded, the field stays empty. You get no estimate and no probability. On the phone you then say only what has been checked.",
    },

    close: {
      kicker: "Early access",
      title: "We are letting the first studios in.",
      body:
        "It is not public yet. Leave an email and we will write when the next seats open.",
      closing: "An honest name for an unfair advantage.",
    },

    footer: { rights: "© 2026 Anfair" },
  },
} as const;

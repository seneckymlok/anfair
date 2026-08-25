/** Every word on the landing page, both languages in one object.
 *
 * A dictionary, not an i18n library: one page, no pluralisation, no dates, and
 * the project takes no dependency without a reason. Side by side rather than in
 * two files because split copies drift -- a line gets rewritten in Slovak and
 * the English keeps saying last month's thing, and nobody proofs the language
 * they do not speak.
 *
 * Slovak is the original. The buyer is a Slovak studio and the product speaks
 * Slovak to their prospects; English is the translation.
 *
 * On the voice: short sentences, no verbs borrowed from software marketing, and
 * every number on this page is one the database can be asked for. The page
 * argues by subtraction -- everyone sells a dashboard, this gives you a card --
 * so the writing subtracts too.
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
        "Anfair prečítal celý slovenský obchodný register. Vám z toho ukáže jednu firmu — meno, číslo a čo jej na webe chýba. Keď ju vybavíte, dá ďalšiu.",
      note: "Zatiaľ púšťame prvé štúdiá. Nechajte e-mail.",
    },

    contrast: {
      kicker: "Prečo je to iné",
      title: "Ostatní vám dajú nástroj. My vám dáme, komu zavolať.",
      old: {
        label: "Takto to vyzerá dnes",
        steps: [
          "kúpiť databázu",
          "vytriediť v tabuľke",
          "prejsť weby jeden po druhom",
          "vymyslieť, čo napísať",
          "sledovať v CRM",
        ],
      },
      neu: { label: "Takto v Anfaire", steps: ["otvoriť", "zavolať"] },
      body:
        "Nie je to o tom, že by sme mali viac funkcií. Máme ich menej. Celá práca je jedna karta a tri tlačidlá — naučiť sa to nedá, lebo tam nie je čo.",
    },

    evidence: {
      kicker: "Dôkaz",
      title: "Túto firmu nenašiel copywriter. Našiel ju Anfair.",
      lead:
        "Opýtali sme sa vlastnej databázy na firmu, ktorej web zaostáva. Toto vypadlo:",
      lines: [
        { k: "odvetvie", v: "slovenská firma v zdravotníctve" },
        { k: "účtovné závierky", v: "19 rokov po sebe" },
        { k: "kým stránka na mobile vyzerá hotová", v: "11,6 s" },
        { k: "rok v pätičke", v: "2005" },
      ],
      punch: "Nikto im to nepovedal.",
      body:
        "Toto nie je vymyslená ukážka. Je to meranie z 24. augusta 2026, cez Lighthouse, na mobile. Firmu zakrývame — dokazujeme metódu, nepranierujeme niekoho, kto o tom nevie.",
    },

    honest: {
      title: "Keď to Anfair nenameria, nepovie to.",
      body:
        "Žiadne odhady, žiadne „pravdepodobne“. Keď sa stránka nedá načítať, dostanete prázdno. Na telefóne tak nikdy nepoviete vetu, za ktorou si neviete stáť.",
    },

    close: {
      kicker: "Skorý prístup",
      title: "Púšťame prvé štúdiá.",
      body:
        "Zatiaľ to nie je verejné. Nechajte e-mail a ozveme sa, keď otvoríme ďalšie miesta.",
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
        "Anfair has read the entire Slovak business register. What you get is one company — a name, a number, and what its website is missing. Deal with it and the next one arrives.",
      note: "We're letting the first studios in. Leave an email.",
    },

    contrast: {
      kicker: "Why this is different",
      title: "Everyone else hands you a tool. This hands you someone to call.",
      old: {
        label: "How it goes today",
        steps: [
          "buy a database",
          "sort it in a spreadsheet",
          "open every site by hand",
          "work out what to say",
          "track it in a CRM",
        ],
      },
      neu: { label: "How it goes here", steps: ["open it", "call"] },
      body:
        "This isn't about having more features. It has fewer. The whole job is one card and three buttons — there is nothing to learn, because there is nothing there.",
    },

    evidence: {
      kicker: "Evidence",
      title: "No copywriter found this company. Anfair did.",
      lead:
        "We asked our own database for a company whose website is letting it down. This came back:",
      lines: [
        { k: "sector", v: "a Slovak medical company" },
        { k: "years of filed accounts", v: "19 in a row" },
        { k: "until the page looks finished on mobile", v: "11.6s" },
        { k: "year in the footer", v: "2005" },
      ],
      punch: "Nobody has told them.",
      body:
        "This is not a mock-up. It is a Lighthouse measurement taken on mobile, 24 August 2026. The company is masked — we're proving the method, not shaming a business that has never been told.",
    },

    honest: {
      title: "If Anfair didn't measure it, it doesn't say it.",
      body:
        "No estimates, no “likely”. When a site can't be read, you get a blank. So you never say a sentence on the phone you can't stand behind.",
    },

    close: {
      kicker: "Early access",
      title: "We're letting the first studios in.",
      body:
        "It isn't public yet. Leave an email and we'll write when the next seats open.",
      closing: "An honest name for an unfair advantage.",
    },

    footer: { rights: "© 2026 Anfair" },
  },
} as const;

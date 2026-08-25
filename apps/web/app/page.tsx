import type { Metadata } from "next";

import { Landing } from "@/components/marketing/Landing";

export const metadata: Metadata = {
  title: "Anfair. Povie vám, komu zavolať.",
  description:
    "Anfair prešiel celý slovenský obchodný register a pozrel sa na weby firiem, ktoré v ňom sú. Dostanete jednu firmu naraz: meno, telefónne číslo a to, čo má na webe zle. Pre webové štúdiá.",
  alternates: { canonical: "/", languages: { sk: "/", en: "/en" } },
};

/** Slovak is the original: the buyer is a Slovak web studio and the product
 *  speaks Slovak to their prospects. /en is the translation. */
export default function Home() {
  return <Landing lang="sk" />;
}

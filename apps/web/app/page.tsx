import type { Metadata } from "next";

import { Landing } from "@/components/marketing/Landing";

export const metadata: Metadata = {
  title: "Anfair — povie ti, komu zavolať",
  description:
    "Anfair nájde firmy, ktorým ich vlastný web škodí, a podá ti ich po jednej — s číslom, s dôvodom a s tým, čo povedať. Pre webové štúdiá.",
  alternates: { canonical: "/", languages: { sk: "/", en: "/en" } },
};

/** Slovak is the original: the buyer is a Slovak web studio and the product
 *  speaks Slovak to their prospects. /en is the translation. */
export default function Home() {
  return <Landing lang="sk" />;
}

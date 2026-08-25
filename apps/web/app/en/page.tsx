import type { Metadata } from "next";

import { Landing } from "@/components/marketing/Landing";

export const metadata: Metadata = {
  title: "Anfair — it tells you who to call",
  description:
    "Anfair finds businesses whose own website is failing them and hands them over one at a time, with the number, the reason and what to say. For web studios.",
  alternates: { canonical: "/en", languages: { sk: "/", en: "/en" } },
};

export default function HomeEnglish() {
  return <Landing lang="en" />;
}

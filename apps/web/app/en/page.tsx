import type { Metadata } from "next";

import { Landing } from "@/components/marketing/Landing";

export const metadata: Metadata = {
  title: "Anfair. It tells you who to call.",
  description:
    "Anfair went through the entire Slovak business register and looked at the websites of the companies in it. You get one company at a time: a name, a phone number, and what is wrong with their site. For web studios.",
  alternates: { canonical: "/en", languages: { sk: "/", en: "/en" } },
};

export default function HomeEnglish() {
  return <Landing lang="en" />;
}

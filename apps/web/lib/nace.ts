/** Readable names for the NACE divisions the pool actually carries.
 *
 * A mirror of taxonomy.NACE_DIVISIONS on the Python side, which is the
 * original. Duplicated rather than fetched because these are a closed set from
 * a published classification -- they change when the classification does, not
 * when the data does -- and a round trip to render a filter chip would be a
 * round trip for a constant.
 *
 * The duplication is guarded: tests/test_taxonomy.py reads this file and fails
 * if the two lists ever disagree, so the copy cannot drift silently.
 *
 * A division missing from here is not offered as a filter at all. An option
 * reading "NACE 82" asks somebody to know the classification, which is the
 * opposite of making the screen simple.
 */
export const NACE_DIVISIONS: Record<string, string> = {
  "41": "Výstavba budov",
  "42": "Inžinierske stavby",
  "43": "Špecializované stavebné práce",
  "45": "Predaj a opravy motorových vozidiel",
  "46": "Veľkoobchod",
  "47": "Maloobchod",
  "49": "Pozemná doprava",
  "52": "Skladovanie a podpora dopravy",
  "55": "Ubytovanie",
  "56": "Reštaurácie a pohostinstvá",
  "58": "Vydavateľské činnosti",
  "59": "Film, video a hudba",
  "62": "IT a programovanie",
  "63": "Informačné služby",
  "64": "Finančné služby",
  "66": "Pomocné finančné činnosti",
  "68": "Realitné činnosti",
  "69": "Právne a účtovnícke služby",
  "70": "Riadenie a poradenstvo",
  "71": "Architektúra a inženierstvo",
  "72": "Výskum a vývoj",
  "73": "Reklama a výskum trhu",
  "74": "Ostatné profesijné činnosti",
  "77": "Prenájom a lízing",
  "78": "Sprostredkovanie práce",
  "79": "Cestovné agentúry",
  "80": "Bezpečnostné služby",
  "81": "Správa a údržba budov",
  "82": "Administratívne a podporné služby",
  "85": "Vzdelávanie",
  "86": "Zdravotná starostlivosť",
  "90": "Umenie a kultúra",
  "93": "Sport a rekreácia",
  "95": "Opravy počítačov a spotrebičov",
  "96": "Ostatné osobné služby"
};

export function naceLabel(code: string | null | undefined): string {
  if (!code) return "Neuvedené";
  return NACE_DIVISIONS[code.slice(0, 2)] ?? `NACE ${code.slice(0, 2)}`;
}

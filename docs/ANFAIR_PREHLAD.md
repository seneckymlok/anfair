# Anfair — čo to je, ako to funguje a prečo to má zmysel

*Interný prehľad pre marketing. Stav k 3. augustu 2026.*

---

## 1. Jedna veta

**Anfair je stroj, ktorý sleduje slovenské a české verejné registre a povie agentúre, ktorá firma sa dnes oplatí osloviť, prečo práve dnes, a rovno na to napíše list, v ktorom má každé číslo overiteľný zdroj.**

Ak si z celého dokumentu zapamätáš len jednu vec, nech je to slovo **overiteľný**. Na ňom stojí celý produkt.

---

## 2. Problém, ktorý riešime

### 2.1 Cold maily prestali fungovať

Miera odpovedí na studené oslovenie klesla z 8,5 % v roku 2019 na **3,43 % v roku 2026**. Príčiny sú tri a všetky sa navzájom posilňujú:

1. **Preplnené schránky.** Každý dnes posiela.
2. **Prísnejšie filtre.** Gmail a Outlook sprísnili pravidlá doručovania.
3. **Záplava AI textov.** A tu je pointa: text napísaný umelou inteligenciou dnes filtrujú **aj spamové systémy, aj samotní ľudia**. Príjemcovia sa naučili rozpoznať generický AI text a mažú ho bez čítania.

### 2.2 Ale nie pre všetkých rovnako

Rovnaké dáta ukazujú aj druhú stranu. Oslovenie postavené na **konkrétnom signáli** má mieru odpovedí **5 až 18 %**. Kampane naviazané na **spúšťaciu udalosť** vykazujú približne **štvornásobnú konverziu**, pričom najviac záleží na **prvých 48 hodinách** po tej udalosti.

Rozdiel medzi 3 % a 18 % nie je v tom, kto lepšie píše. Je v tom, **kto vie, kedy napísať**.

### 2.3 Prečo to agentúry nerobia

Vedieť, kedy napísať, si vyžaduje sledovať verejné registre. To je nudná, technická, nepretržitá práca, na ktorú päťčlenná agentúra nemá kapacitu. Existujúce nástroje na to buď nie sú stavané, alebo sú príliš drahé a zložité:

- **Clay** stojí **4 200 až 9 600 dolárov ročne** a trvá **4 až 6 týždňov**, kým sa v ňom firma naučí robiť.
- **Apollo a podobné** majú v strednej Európe slabé dáta a vysokú chybovosť adries.

Takže agentúra buď oslovuje naslepo (3 % odpovedí), alebo neoslovuje vôbec.

---

## 3. Čo Anfair robí, krok za krokom

Používateľ napíše **jednu vetu v slovenčine**. Napríklad:

> *„Nájdi 5 slovenských IT firiem, ktoré vyhrali verejnú zákazku a majú slabý web."*

Potom sa deje toto:

### Krok 1 — Preklad zadania

Jazykový model preloží vetu na štruktúrované zadanie: persona (kto loví), región, odvetvové kódy NACE, požadované signály, počet firiem. Model **nič nevyhľadáva ani nevymýšľa**, len klasifikuje.

> Toto je prvý rozdiel oproti konkurencii. V BizMachine alebo Saleskite musí používateľ vedieť, ktoré filtre naklikať. U nás stačí obchodná intuícia.

### Krok 2 — Výber firiem

Systém vyberie firmy z vlastného fondu. Výber **nie je náhodný**, je zoradený podľa toho, čo už o firmách vieme:

1. Firmy s **čerstvo vyhratou verejnou zákazkou** (najsilnejší signál)
2. Firmy s **už objaveným webom**
3. Firmy s **dvomi a viac podanými účtovnými závierkami** (rast sa dá vôbec zmerať)
4. Zvyšok

Firmy, o ktorých už vieme, že nemajú web ani závierky, sa vylúčia úplne. Rovnako firmy v likvidácii a konkurze.

### Krok 3 — Hĺbkový prieskum

Pre každú firmu sa spustí šesť nezávislých zisťovaní:

| Zisťovanie | Zdroj | Čo zistí |
|---|---|---|
| **Registrový záznam** | RPO (Štatistický úrad SR) | právna forma, aktívnosť, NACE, dátum vzniku, **mená štatutárov** |
| **Finančné výkazy** | RegisterUZ | tržby za dva roky, medziročný rast |
| **Hľadanie webu** | vlastné | nájde a **overí** webstránku firmy |
| **Technický audit** | Google PageSpeed API + vlastné | mobilné Lighthouse skóre, HTTPS, CMS a verzia, rok v pätičke |
| **Detekcia reklamy** | vlastné | Google Ads, Meta Pixel, aj cez Google Tag Manager |
| **Hľadanie kontaktov** | web firmy | e-maily a telefóny s určením roly |

Používateľ pritom vidí **živý priebeh**, nie prázdnu obrazovku. Firmy sa objavia až vtedy, keď je o nich čo povedať.

### Krok 4 — Skórovanie

Firma dostane skóre od 0 do 100 zo štyroch signálov. Váhy sa líšia podľa toho, kto loví:

**Web Rescue** (pre webové agentúry, prah 65):
- technické nedostatky webu **35**
- čerstvá verejná zákazka **25**
- rast tržieb **25**
- aktívne reklamy **15**

**Performance & Growth** (pre výkonnostné agentúry, prah 70):
- rast tržieb **30**
- aktívne reklamy **25**
- čerstvá verejná zákazka **25**
- technické nedostatky webu **20**

> **Dôležité pre marketing:** chýbajúci údaj **nikdy nie je dôkaz**. Keď sa nepodarí zistiť tržby, signál jednoducho neplatí, nedopĺňa sa odhadom. Preto firma s výborným webom dostane nízke skóre, a to je správne, nie chyba.

### Krok 5 — Napísanie listu

Toto je jadro produktu a rozoberáme ho zvlášť v kapitole 5.

### Krok 6 — Kontakt a odoslanie

Používateľ dostane list spolu s kontaktnými údajmi a menami štatutárov. **List si posiela sám** zo svojej schránky. Anfair zámerne neodosiela (viď kapitolu 8).

---

## 4. Odkiaľ berieme dáta

Všetko sú **verejné, oficiálne zdroje**. Žiadne kúpené databázy, žiadne šedé zóny.

| Zdroj | Čo z neho máme | Poznámka |
|---|---|---|
| **RPO** (Štatistický úrad SR) | právne údaje, NACE, štatutári | oficiálne API |
| **RegisterUZ** | účtovné závierky, tržby | oficiálne API |
| **TED** (Tenders Electronic Daily, EÚ) | vyhraté verejné zákazky | oficiálne API, bez kľúča |
| **Google PageSpeed Insights** | reálne Lighthouse skóre | 25 000 dopytov denne zdarma |
| **Weby samotných firiem** | kontakty, technológie, reklamné merania | verejne dostupné stránky |

### 4.1 Verejné obstarávanie čítame obrátene

Toto stojí za samostatný odsek, lebo je to najzaujímavejší uhol pre marketing.

**Každá tender platforma na trhu slúži firmám, ktoré chcú zákazku vyhrať.** Anfair číta tie isté dáta opačne:

> **Kto zákazku práve vyhral, a má teda rozpočet, termín a dôvod vyzerať dobre.**

Firma, ktorá včera vyhrala štátnu zákazku za pol milióna, je pre webovú alebo marketingovú agentúru mimoriadne dobrý prospekt. Má peniaze, má viditeľnosť a má dôvod investovať do toho, ako pôsobí navonok.

**Čísla:** TED zverejní zhruba **400 slovenských oznámení o výsledku mesačne**. Približne **dve tretiny** z nich obsahujú IČO víťaza, ktoré vieme napojiť priamo na našu databázu firiem, bez dohadovania podľa názvu.

**Obmedzenie, ktoré treba poznať:** TED obsahuje len **nadlimitné** zákazky. Menšie sú vo vestníku ÚVO a zatiaľ ich nemáme.

---

## 5. Prečo listy z Anfairu nie sú AI slop

Toto je najdôležitejšia kapitola dokumentu a **hlavný predajný argument**.

### 5.1 Problém, ktorý riešime

Keď AI napíše obchodnému riaditeľovi list a vymyslí si v ňom fakt, obchodný vzťah okamžite končí. Nie „zhorší sa", **končí**. Presne preto väčšina serióznych agentúr odmieta hromadné AI oslovovanie: riziko trápnosti je vyššie než prínos.

### 5.2 Ako to riešime: tri vrstvy

**Vrstva A — Zber faktov bez AI**

Fakty sa zbierajú **čistým kódom**, bez jazykového modelu. Každý údaj pochádza z konkrétnej odpovede registra alebo z konkrétneho miesta na stránke. K faktom sa ukladajú **zdrojové URL**.

**Vrstva B — Písanie s obmedzením**

Model dostane fakty a inštrukciu, že smie napísať **iba to, čo je v nich**, alebo to, čo sa z nich dá priamo vypočítať. Prázdna hodnota je overený nález, nie medzera na vyplnenie: keď skenovanie nenašlo reklamu, model **nesmie** napísať, že firma inzeruje.

**Vrstva C — Trojitá kontrola**

1. **Kontrola čísel (čistý kód, bez AI).** Z listu sa vytiahne každé číslo a musí byť buď doslova vo faktoch, alebo z nich vypočítateľné. Toto nie je odhad, je to záruka.
2. **Druhý model ako kontrolór.** Nezávisle prejde list vetu po vete a označí každé tvrdenie, ktoré nemá oporu v dátach. Beží na teplote 0, teda deterministicky.
3. **Deterministická šablóna.** Ak list neprejde ani na druhý pokus, systém **zahodí AI text** a použije šablónu, ktorá len dosadí overené fakty. Číta sa strohšie, ale klamať nevie.

### 5.3 A vieme to zmerať

Toto je vec, ktorú marketing môže použiť, lebo je podložená:

> Máme **evaluačnú sadu 20 prípadov**, kde sú do listov zámerne podstrčené klamstvá: vymyslené ocenenie, nesprávne číslo, počet zamestnancov, ktorý nikde nie je, vymyslený referenčný klient, tvrdenie, ktoré protirečí nameranej hodnote.
>
> **Aktuálny výsledok: 100 % zachytených klamstiev, 0 % falošných poplachov.**

Sada beží automaticky pri každej zmene. Nie je to marketingové tvrdenie, je to test.

### 5.4 Reálny príklad z ostrej prevádzky

Systém raz vygeneroval vetu *„priemerná rýchlosť načítania 6,3 sekundy"* pre firmu, ktorej web nikdy nemeral. Kontrola čísel to zachytila **skôr, než sa na to pozrel jazykový model**, a list sa zahodil.

Inokedy model napísal sumu v mene „SK" namiesto EUR. Kontrolór to označil, list neprešiel, a my sme doplnili menu do faktov.

**Toto je ten produkt.** Nie „píšeme lepšie maily", ale **„nemusíš ich po nás kontrolovať"**.

### 5.5 Slovenčina, nie preložená angličtina

Listy sa píšu **priamo po slovensky**, s vykaním. Systém deterministicky vynucuje:

- žiadne pomlčky typu „—" (v slovenčine pôsobia cudzo)
- žiadne výkričníky
- žiadne prázdne úvody typu *„Dúfam, že sa máte dobre"*
- žiadne frázy typu *„inovatívne riešenia"*, *„synergia"*, *„posunúť na ďalšiu úroveň"*
- žiadne všeobecné vaty typu *„mnohé firmy"* alebo *„firmám ako je tá vaša"*
- správne slovenské čísla: `60 537 345 EUR`, nie `60,537,345`
- 4 až 8 viet, rozdelené do odsekov, nie jeden blok textu

Tieto pravidlá **nie sú prosbou v prompte**, sú to kontroly v kóde.

### 5.6 Podpis sa nevymýšľa

Meno odosielateľa, agentúra, telefón a web sa **dopĺňajú kódom z nastavení**, nie generujú modelom. Model má výslovne zakázané napísať čokoľvek pod „S pozdravom". Dôvod je jednoduchý: vymyslené telefónne číslo v podpise by bola horšia chyba než celý zvyšok listu.

---

## 6. Stráž: z nástroja sa stáva systém

### 6.1 Čo to je

Používateľ si uloží pravidlo, napríklad:

> *„Sleduj slovenské IT firmy, ktoré vyhrajú verejnú zákazku a majú slabý web."*

Odvtedy Anfair **pracuje sám**. Každých 30 minút prejde nové zákazky, každý deň sťahuje nové z TED a rozširuje databázu firiem. Keď sa objaví firma, ktorá pravidlu vyhovuje, sama sa preskúma a pribudne medzi leady.

### 6.2 Prečo je to podstatné

**Toto je rozdiel medzi nástrojom a systémom.** Nástroj si musíš pamätať otvoriť. Systém pracuje, kým spíš.

Zároveň je to obchodný argument: databáza je komodita, ktorú má konkurencia väčšiu. **Tok udalostí sa ale nabaľuje** a keď ho vypneš, o niečo prídeš.

### 6.3 Ako je zabezpečená

Stráž míňa kredity bez toho, aby pri tom niekto bol. Preto má tri brzdy:

1. **Denný strop** leadov na jednu stráž
2. **Zoznam nekontaktovať** je absolútny
3. **Peňaženka**: keď dôjdu kredity, dispečer zastane

A dôležitý detail v návrhu: **stráž sa spúšťa na udalosti, nie na databáze**. Pýta sa „ktorá firma vyhrala zákazku za posledný týždeň", nie „ktorá firma vyhovuje kritériám". Preto v pokojný deň mlčí, a to mlčanie je správne.

---

## 7. Konkurencia a naša pozícia

### 7.1 Kto je na trhu

| Hráč | Čo robí | Kde končí |
|---|---|---|
| **BizMachine** (CZ/SK/HU/PL/DE) | 11 mil. firiem, 55+ signálov vrátane tendrov, AI skórovanie 0–100 | *„Connect the data to your CRM"* — dáta, nie exekúcia |
| **Merk / Saleskit** (Imper) | špičkové lokálne dáta, denný monitoring registrov | databáza a API, AI končí pri zhrnutí pre obchodníka |
| **FinStat** (SK) | finančné a rizikové dáta | sami uvádzajú, že nie sú nástroj na akvizíciu |
| **Clay** (globálne) | najflexibilnejší nástroj na svete | 4 200–9 600 USD ročne, 4–6 týždňov zaúčania |
| **Apollo, Instantly, lemlist** | objem a odosielanie | slabé dáta v strednej Európe, generický AI text |

### 7.2 Buďme úprimní: nie sme dátová firma

**BizMachine má 11 miliónov firiem, my rádovo tisíce.** Túto bitku by sme prehrali a nemá zmysel ju viesť. Aj tendre už sledujú.

### 7.3 Kde je diera

Všetky dátové firmy sa **zámerne zastavia pred exekúciou**. Dajú ti zoznam a ty si už poraď, čo napíšeš.

> **Anfair je posledný kilometer: zo signálu na odoslateľný list, ktorý nemusíš kontrolovať.**

To je obhájiteľnejšie než „máme lepšie dáta", pretože to nie je o dátach, ale o architektúre. Keby BizMachine zajtra pridal generátor textov, dostane rovnaký AI slop ako všetci ostatní, lebo **kontrola faktov proti zdrojom nie je funkcia, ktorú prilepíš — je to spôsob, akým je celý reťazec postavený.**

### 7.4 Prečo nás hneď nezkopírujú

1. **Sú horizontálni.** BizMachine slúži automotive, logistike aj financiám. Stavať Lighthouse audit špeciálne pre webové agentúry je pre nich mimo stratégie.
2. **Sú enterprise.** Päťčlenná slovenská agentúra si to nekúpi a nenaučí sa to.
3. **Overovanie je filozofické rozhodnutie**, nie položka v roadmape. Dátová firma optimalizuje na objem, nie na to, aby model radšej mlčal.

---

## 8. Čo Anfair zámerne nerobí

Toto je pre marketing rovnako dôležité ako to, čo robí.

**Neodosiela maily automaticky.** Používateľ si ich kopíruje a posiela sám. Je to vedomé rozhodnutie: hromadné automatické odosielanie je presne to miesto, kde umiera doručiteľnosť a kde sa koncentruje GDPR riziko. Celá naša pozícia stojí na tom, že za listy sa nemusíš hanbiť.

**Nerozlúskava skryté adresy.** Keď má firma na webe `meno (at) firma.sk`, necháme to tak. Je to majiteľ stránky, ktorý si výslovne neželá byť zozbieraný.

**Neukladá domáce adresy štatutárov.** RPO ich vracia, my ich zahadzujeme. Nemáme na ne účel.

**Nevypĺňa medzery odhadmi.** Keď údaj chýba, chýba.

---

## 9. Ako je to postavené (technicky, pre kontext)

```
Prehliadač
    ↓
Vercel — Next.js aplikácia (prihlásenie, rozhranie, leady, listy)
    ↓
Fly.io (Londýn) — dva procesy:
    • API + worker: prijíma požiadavky, vykonáva prieskumy, píše listy
    • Plánovač: každých 30 min stráže, denne TED a rast databázy
    ↓
Supabase (Írsko) — PostgreSQL so všetkými dátami
    ↓
Externé: RPO · RegisterUZ · TED · PageSpeed · Gemini
```

**Kľúčová vlastnosť:** API kľúč k jazykovému modelu **nikdy neopustí server**. Prehliadač o AI nevie. Znamená to aj, že celý overovací reťazec beží na serveri, kde ho nikto nemôže obísť.

**Poskytovateľ AI je vymeniteľný.** Dnes beží na Gemini, prepnutie na Claude je zmena jednej premennej. Nie sme uviazaní na jedného dodávateľa.

**Kvalita kódu:** 101 automatických testov, evaluačná sada na kontrolu faktov, telemetria každého volania modelu (cena, rýchlosť, chybovosť).

---

## 10. Aktuálny stav

### Hotové a beží v ostrej prevádzke
- Celý reťazec od vety po podpísaný list
- Šesť zisťovaní vrátane reálneho Lighthouse merania
- Signál z verejného obstarávania napojený na TED
- Trojvrstvová kontrola faktov (100 % / 0 % na testovacej sade)
- Stráž a plánovač bežia na serveri
- Hľadanie kontaktov a mien štatutárov
- Kreditný systém s presným účtovaním a vratkami

### Chýba
- Tlačidlo na vytvorenie stráže v rozhraní (endpoint hotový)
- Menšie zákazky z vestníka ÚVO (máme len nadlimitné z TED)
- Register úpadcov ako ochrana pred oslovením firmy v konkurze
- Stripe a reálne platby (schéma pripravená, platby zastavené)
- **Zatiaľ na žiadny vygenerovaný list nikto neodpovedal.** Systém nebol otestovaný na skutočných príjemcoch.

---

## 11. Biznis model

Účtuje sa v **kredite za úkon**, nie paušálom za používateľa:

| Úkon | Kredity |
|---|---|
| Preklad zadania | 1 |
| Registrový záznam | 1 |
| Kontrola verejných zákaziek | 1 |
| Hľadanie webu | 2 |
| Detekcia reklamy | 2 |
| Hľadanie kontaktov | 2 |
| Finančné výkazy | 3 |
| Technický audit | 5 |
| Napísanie listu | 15 |
| Kontrola faktov | 3 |

**Jeden kompletne preskúmaný a napísaný lead stojí zhruba 30 kreditov.**

Pripravené plány: **Starter 149 EUR / 2 000 kreditov** mesačne, **Pro 299 EUR / 5 000 kreditov**.

Dôležitý detail: **za neúspešný úkon sa neplatí.** Keď zisťovanie zlyhá, kredity sa vrátia automaticky. A keď model napíše list zle a musí ho prepísať, **prepis platí Anfair, nie zákazník**.

---

## 12. Podklady pre marketing

### 12.1 Uhly, ktoré fungujú

**„Nemusíš to po nás kontrolovať."** Najsilnejší argument. Nepredávame generátor textov, predávame istotu, že sa nezosmiešniš.

**„Povieme ti, kedy, nie len komu."** Konkurencia predáva zoznamy. My predávame načasovanie.

**„Kto práve vyhral zákazku, má peniaze."** Zrozumiteľné na prvé počutie a nikto iný to takto nepodáva.

**„Každé číslo má zdroj."** Dá sa ukázať naživo, čo je pri predaji nesmierne silné.

**„Píše po slovensky, nie preložene."** Zahraničné nástroje toto nedajú.

### 12.2 Uhly, ktorým sa vyhnúť

**Neporovnávaj sa objemom dát.** Prehráme.

**Nesľubuj konkrétnu mieru odpovedí.** Zatiaľ ju nemáme odmeranú na vlastných listoch.

**Nehovor „nikdy neklame".** Máme 100 % na dvadsiatich prípadoch, čo je silné, ale nie je to „nikdy". Správna formulácia: *„každé číslo v liste má zdroj a druhý model ho overil"*.

**Nesľubuj automatické odosielanie.** Zámerne to nerobíme, viď kapitolu 8.

### 12.3 Cieľová skupina

**Primárne:** webové a marketingové agentúry v SK a CZ, veľkosť 3 až 20 ľudí. Majú obchodný tlak, nemajú kapacitu na systematické vyhľadávanie a sú extrémne citlivé na reputáciu.

**Sekundárne, neskôr:** IT firmy predávajúce služby B2B, personálne agentúry (dátová vrstva to unesie, treba doplniť šošovku).

### 12.4 Jednovetová definícia na použitie

> **Anfair sleduje verejné registre a povie vám v deň, keď sa firmu oplatí osloviť. Aj s listom, v ktorom má každé číslo zdroj.**

---

## 13. Zhrnutie pre netrpezlivých

- **Problém:** cold maily majú 3 % odpovedí, signálové 18 %. Rozdiel je v načasovaní.
- **Riešenie:** sledujeme verejné registre a upozorníme, keď sa firma stane relevantnou.
- **Unikát:** verejné obstarávanie čítame obrátene — kto vyhral, ten má peniaze.
- **Moat:** trojvrstvová kontrola faktov s meraným výsledkom 100 % / 0 %.
- **Pozícia:** nie sme dátová firma, sme posledný kilometer od signálu k odoslateľnému listu.
- **Stav:** beží v produkcii, chýba overenie na skutočných príjemcoch.

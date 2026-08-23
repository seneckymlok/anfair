# Prečo `dub1`

Databáza (Supabase) beží v `aws-0-eu-west-1` — Írsko. Bez `vercel.json` Vercel
púšťa serverové funkcie v `iad1` (Washington), takže **každý dopyt do databázy
prekročil Atlantik**: zhruba 170 ms na jednu obrátku.

Stránky sú serverové a dáta si ťahajú v niekoľkých vlnách za sebou — jedna vlna
nemôže začať, kým predošlá neskončí. Šesť vĺn krát 170 ms je vyše sekundy čistého
čakania na sieť, ešte než databáza čokoľvek spočíta.

`dub1` je Dublin, teda **rovnaký región ako databáza**. Tá istá obrátka klesne
na jednotky milisekúnd.

Ak sa databáza niekedy presunie, treba presunúť aj toto — inak sa problém vráti
a nebude vidno prečo.

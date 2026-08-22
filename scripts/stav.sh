#!/bin/zsh
# Anfair — kde to stojí. Bez argumentov vypíše stav raz.
#   ./scripts/stav.sh          jeden výpis
#   ./scripts/stav.sh -w       obnovuje každých 30 sekúnd (Ctrl+C ukončí)
#
# Číta iba databázu a bežiace procesy. Nič nemení.

DB=supabase_db_anfair

q() { docker exec "$DB" psql -U postgres -t -A -F'|' -c "$1" 2>/dev/null }

stav() {
  if ! docker info >/dev/null 2>&1; then
    print -P "%F{red}Docker nebeží.%f Zapni Docker Desktop a skús znova."
    return 1
  fi
  if ! docker ps --format '{{.Names}}' | grep -q "^${DB}$"; then
    print -P "%F{red}Databáza nebeží.%f Spusti: supabase start"
    return 1
  fi

  read -r firmy kurzor web kand uzavrete dom < <(q "
    select (select count(*) from companies where source='registeruz_ingest'),
           coalesce((select last_id from sourcing_state where key='registeruz_backfill'),0),
           (select count(*) from companies where website_url is not null),
           (select count(*) from companies where website_candidate is not null),
           (select count(*) from companies where website_checked_at is not null),
           (select count(*) from domain_index)" | tr '|' ' ')

  strop=2607441
  pct_sweep=$(( 100 * kurzor / strop ))
  # Fronta overovania: hotové = uzavreté, zostáva = čakajúci kandidáti.
  spolu=$(( uzavrete + kand ))
  if [ "$spolu" -gt 0 ]; then pct_ver=$(( 100 * uzavrete / spolu )); else pct_ver=0; fi

  bar() {  # bar <percento>
    local p=$1 n=$(( $1 / 5 )) i out=""
    for i in {1..20}; do [ $i -le $n ] && out="${out}█" || out="${out}░"; done
    print -n "$out"
  }

  print -P "\n%B── ANFAIR ── $(date '+%H:%M:%S') ──%b"

  print -P "\n%BSťahovanie firiem z registra%b"
  print "  $(bar $pct_sweep) ${pct_sweep}%   ${kurzor} / ${strop}"
  printf "  firiem v databáze: %'d\n" "$firmy" 2>/dev/null || print "  firiem v databáze: $firmy"

  print -P "\n%BHľadanie webov%b"
  print "  $(bar $pct_ver) ${pct_ver}%   overených ${uzavrete} / ${spolu}"
  print "  firiem s overeným webom: ${web}       (pôvodne 14 343)"
  print "  čaká v rade: ${kand}"

  print -P "\n%BDoménový index%b"
  print "  .sk domén: ${dom}"

  print -P "\n%BBeží na pozadí%b"
  # "nebeží" a "hotové" sú dva rôzne stavy a nesmú vyzerať rovnako:
  # dokončený sweep by inak vyzeral ako spadnutý.
  if [ "$kurzor" -ge "$strop" ]; then
    print "  ✅ sťahovanie firiem — HOTOVÉ"
  elif pgrep -f sweep.sh >/dev/null; then
    print "  ⏳ sťahovanie firiem — beží"
  else
    print "  ⚠️  sťahovanie firiem — NEBEŽÍ a nie je hotové"
  fi

  if [ "$kand" -eq 0 ]; then
    print "  ✅ overovanie webov — HOTOVÉ"
  elif pgrep -f verify.sh >/dev/null; then
    print "  ⏳ overovanie webov — beží"
  else
    print "  ⚠️  overovanie webov — NEBEŽÍ a v rade ešte čaká ${kand}"
  fi
  print ""
}

if [ "$1" = "-w" ]; then
  while true; do clear; stav; sleep 30; done
else
  stav
fi

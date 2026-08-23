#!/bin/zsh
# Anfair — vytvor prihlasovací účet pre člena tímu.
#
#   ./scripts/pridaj-clena.sh janka Heslo123 [owner|member]
#
# Prihlasujú sa menom, nie e-mailom: appka si doménu doplní sama, takže
# "janka" -> janka@stproject.eu. E-mail je len technická identita, ktorú
# Supabase Auth vyžaduje; nikto ho nikdy nezadáva ani nevidí.
#
# Bezpečné spustiť viackrát: existujúci účet sa nezaloží druhý raz, len sa
# doplní členstvo, ak chýba.

set -e
# Pozor na názvy premenných: USERNAME aj UID sú v zsh vyhradené a
# priradenie do nich zlyhá -- skript potom bežal s menom prihláseného
# používateľa systému a založil účet pre neho.
MENO="$1"; HESLO="$2"; ROLE="${3:-member}"
DOMAIN="stproject.eu"

if [ -z "$MENO" ] || [ -z "$HESLO" ]; then
  echo "použitie: $0 <meno> <heslo> [owner|member]"; exit 1
fi

API=$(supabase status -o env 2>/dev/null | grep '^API_URL=' | cut -d= -f2- | tr -d '"')
KEY=$(supabase status -o env 2>/dev/null | grep '^SERVICE_ROLE_KEY=' | cut -d= -f2- | tr -d '"')
[ -z "$API" ] && { echo "Supabase nebeží. Spusti: supabase start"; exit 1; }

EMAIL="${MENO}@${DOMAIN}"

# email_confirm: nechceme, aby čakali na potvrdzovací e-mail, ktorý na
# stproject.eu aj tak nikto nečíta.
RESP=$(curl -s -X POST "$API/auth/v1/admin/users" \
  -H "apikey: $KEY" -H "Authorization: Bearer $KEY" \
  -H "Content-Type: application/json" \
  -d "{\"email\":\"$EMAIL\",\"password\":\"$HESLO\",\"email_confirm\":true,
       \"user_metadata\":{\"username\":\"$MENO\"}}")

USER_ID=$(printf '%s' "$RESP" | sed -n 's/.*"id":"\([^"]*\)".*/\1/p' | head -1)

if [ -z "$USER_ID" ]; then
  # Už existuje — dohľadaj ho, nech je skript spustiteľný opakovane.
  USER_ID=$(docker exec supabase_db_anfair psql -U postgres -t -A \
        -c "select id from auth.users where email='$EMAIL'" | tr -d ' ')
  [ -z "$USER_ID" ] && { echo "nepodarilo sa: $RESP"; exit 1; }
  echo "účet $MENO už existoval"
else
  echo "účet $MENO vytvorený"
fi

ORG=$(docker exec supabase_db_anfair psql -U postgres -t -A \
      -c "select id from organizations order by created_at limit 1" | tr -d ' ')

docker exec supabase_db_anfair psql -U postgres -q -c \
  "insert into organization_members (org_id, user_id, role)
   values ('$ORG','$USER_ID','$ROLE')
   on conflict (org_id, user_id) do update set role = excluded.role"

echo "  prihlasovacie meno: $MENO"
echo "  rola:               $ROLE"

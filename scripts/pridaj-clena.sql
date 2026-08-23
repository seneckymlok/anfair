-- Anfair · založ prihlasovací účet pre člena tímu.
--
--   psql "$URL" -v meno=janka -v heslo='...' -v rola=member -f scripts/pridaj-clena.sql
--
-- Prihlasujú sa menom; appka si doménu doplní sama, takže "janka" ->
-- janka@stproject.eu. E-mail je len technická identita, ktorú Supabase Auth
-- vyžaduje, a nikto ho nezadáva ani nevidí.
--
-- Štyri veci, na ktorých sa toto ticho pokazí. Prvé tri sú zdokumentované v
-- seed.sql, štvrtú som našiel až tu:
--   * prázdne reťazce v token stĺpcoch -- bez nich vráti každé prihlásenie
--     "Database error querying schema", čo vyzerá ako rozbitý auth server
--   * riadok v auth.identities -- bez neho sa heslo nemá voči čomu overiť
--   * email_confirmed_at -- inak účet čaká na potvrdenie e-mailom, ktorý na
--     tejto doméne nikto nečíta
--   * auth.users NEMÁ unikátne obmedzenie na email (len na phone a id), takže
--     `on conflict (email)` neprejde a opakované spustenie treba riešiť
--     podmienkou, nie konfliktom
--
-- Spustiteľné opakovane: existujúci účet sa nezaloží druhý raz, heslo sa
-- prepíše na zadané a členstvo sa doplní.
\set email :meno '@stproject.eu'

insert into auth.users (
  instance_id, id, aud, role, email, encrypted_password,
  email_confirmed_at, created_at, updated_at,
  raw_app_meta_data, raw_user_meta_data,
  confirmation_token, recovery_token,
  email_change, email_change_token_new, email_change_token_current,
  phone_change, phone_change_token, reauthentication_token
)
select '00000000-0000-0000-0000-000000000000', gen_random_uuid(),
       'authenticated', 'authenticated', :'email',
       crypt(:'heslo', gen_salt('bf')), now(), now(), now(),
       '{"provider":"email","providers":["email"]}',
       jsonb_build_object('username', :'meno'),
       '', '', '', '', '', '', '', ''
where not exists (select 1 from auth.users where email = :'email');

-- Heslo sa nastaví aj pri opakovanom spustení, nech je skript použiteľný na
-- zmenu hesla bez ďalšieho nástroja.
update auth.users
   set encrypted_password = crypt(:'heslo', gen_salt('bf')),
       raw_user_meta_data = jsonb_build_object('username', :'meno'),
       updated_at = now()
 where email = :'email';

insert into auth.identities (
  id, provider_id, user_id, identity_data, provider, last_sign_in_at,
  created_at, updated_at
)
select gen_random_uuid(), u.id::text, u.id,
       jsonb_build_object('sub', u.id::text, 'email', :'email',
                          'email_verified', true),
       'email', now(), now(), now()
  from auth.users u
 where u.email = :'email'
on conflict (provider_id, provider) do nothing;

insert into organization_members (org_id, user_id, role)
select (select id from organizations order by created_at limit 1), u.id, :'rola'
  from auth.users u
 where u.email = :'email'
on conflict (org_id, user_id) do update set role = excluded.role;

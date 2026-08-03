-- Anfair · register the contact gear
-- contact_discovery reads the company's own pages for an address and a number.
-- registry_lookup gains statutory_bodies, which costs nothing: the RPO entity
-- was already being fetched, and the representatives were sitting in the same
-- response the whole time.

insert into scraper_registry (key, name, description, applicable_personas, credit_cost, output_schema) values
  (
    'contact_discovery', 'Hľadanie kontaktov',
    'Prehľadá kontaktnú stránku, domovskú stránku a stránku o firme a vytiahne e-mailové adresy a telefónne čísla. Adresa z kontaktnej stránky má vyššiu dôveryhodnosť než nájdená inde. Obfuskované adresy ("meno (at) firma.sk") sa zámerne neriešia: je to výslovné prianie majiteľa stránky.',
    array['web_agency','performance_marketer','headhunter','b2b_real_estate','saas_sales','custom']::persona[],
    2,
    '{"type":"object","required":["emails","phones"],"properties":{
        "emails":{"type":"array","items":{"type":"object","required":["value"],"properties":{
          "value":{"type":"string"},"label":{"type":["string","null"]},
          "confidence":{"type":"string"},"page":{"type":"string"}}}},
        "phones":{"type":"array","items":{"type":"object","required":["value"],"properties":{
          "value":{"type":"string"},"confidence":{"type":"string"},"page":{"type":"string"}}}},
        "pages_checked":{"type":"array","items":{"type":"string"}}}}'::jsonb
  )
on conflict (key) do nothing;

-- Document the new field. The schema never forbade extra properties, so this
-- is description rather than permission.
update scraper_registry
  set output_schema = '{"type":"object","required":["legal_form","active"],"properties":{
        "legal_form":{"type":"string"},"active":{"type":"boolean"},
        "nace_code":{"type":"string"},"established_on":{"type":"string"},
        "statutory_bodies":{"type":"array","items":{"type":"object","properties":{
          "name":{"type":"string"},"role":{"type":["string","null"]}}}}}}'::jsonb,
      description = 'ARES (CZ) / RPO (SK) lookup: legal form, status, NACE code, address, and the current statutory representatives by name.'
  where key = 'registry_lookup';

update lenses
  set scraper_keys = array[
    'registry_lookup', 'financial_growth', 'website_discovery',
    'ad_pixel_detect', 'tech_failure_grade', 'contact_discovery'
  ]
  where org_id is null and name in ('Performance & Growth', 'Web Rescue');

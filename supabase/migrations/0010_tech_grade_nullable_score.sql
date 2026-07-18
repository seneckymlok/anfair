-- Anfair · tech_failure_grade: mobile_lighthouse_score becomes nullable
-- The keyless PageSpeed Insights quota is permanently exhausted (verified live: 429 with
-- "Quota exceeded ... for consumer project_number:583797351490" on the shared anonymous
-- project), so a real Lighthouse score requires a (free) Google API key. The scraper's other
-- signals — HTTPS validity, tech-stack fingerprint, footer copyright year — are still real,
-- independently scraped facts worth paying for, so the job must be able to succeed with a
-- null score rather than fail and refund whenever no PSI key is configured.

update scraper_registry
set output_schema = '{"type":"object","required":["mobile_lighthouse_score","https_enabled"],"properties":{
      "mobile_lighthouse_score":{"type":["number","null"]},"https_enabled":{"type":"boolean"},
      "footer_copyright_year":{"type":["number","null"]},"tech_stack":{"type":"array","items":{"type":"string"}}}}'::jsonb
where key = 'tech_failure_grade';

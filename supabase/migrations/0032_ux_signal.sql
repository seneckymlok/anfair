-- Anfair · UX as its own, honest signal
--
-- tech_failure_grade's PSI call asked for one Lighthouse category
-- (performance) and discarded the rest of the same run. Measured live: the
-- same call that returns the performance score also returns accessibility
-- and best-practices for free -- same request, same latency, same quota --
-- and the individual audits inside them are concrete, checkable defects
-- (missing accessible names on buttons and links, insufficient color
-- contrast, browser console errors), not a vague "looks dated" opinion.
--
-- Given its own weight rather than folded into tech_failure, because that
-- evaluator already carries the strongest weight in every lens and a UX
-- reading shares its literal source (the same PSI call): letting it add to
-- tech_failure's own weight would let one Lighthouse run count as two
-- pieces of independent evidence, which is the exact one-signal-doubling
-- shape 0030 exists to prevent. At weight 10 -- supporting, like ad_spend in
-- Web Rescue -- it sharpens ranking and appears as its own citable finding,
-- but can never by itself, or paired with tech_failure alone, push a lead
-- over the 60-point bar.
update lenses set
  signal_weights = signal_weights || '{"ux_failure": 10}'::jsonb
where org_id is null;

comment on column public.leads.priority_score is
  'Sum of the lens signal weights this lead passed. Qualifying (priority_flag '
  'set) at >= lens.priority_threshold. Max possible score is the sum of a '
  'lens''s own signal_weights, not a fixed 100 -- read it from the lens row, '
  'never assume a denominator. Recompute with python -m app.rescore after '
  'changing weights.';

-- Document the new optional output fields (not required: PSI can still fail
-- and leave them null, exactly like mobile_lighthouse_score already could).
update scraper_registry set output_schema = output_schema || jsonb_build_object(
  'properties', (output_schema->'properties') || '{
    "accessibility_score": {"type": ["number", "null"]},
    "best_practices_score": {"type": ["number", "null"]},
    "ux_issues": {"type": "array", "items": {"type": "object"}}
  }'::jsonb
) where key = 'tech_failure_grade';

-- Anfair · pricing the call-prep bullets
--
-- One "fast"-role call producing two to four short sentences, comparable in
-- weight to ai.validate_step_c (also a Haiku-class call) rather than to
-- ai.draft_step_b's Opus-class chain. Priced the same as validation: 3
-- credits. A refinement round (extra_context supplied) is charged again at
-- the same rate -- it is a second real model call, not a cache hit.
insert into credit_costs (action_key, credits, description) values
  ('ai.call_prep', 3, 'Fast-model call preparing 2-4 grounded talking points for one company')
on conflict (action_key) do nothing;

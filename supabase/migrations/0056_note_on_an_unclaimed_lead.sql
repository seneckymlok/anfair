-- Anfair · poznámka k nezaradenej firme
--
-- 0040 said its update rule allowed a member "exactly two moves: work a lead
-- already theirs, or claim an unclaimed one". The policy it actually wrote
-- allows the first and only half of the second.
--
-- `using` lets a member touch an unclaimed lead. `with check` then requires
-- the resulting row to be owned by them or by nobody in particular -- except
-- it omitted the "or by nobody" half, so the row had to come out assigned to
-- the member. The effect: a member may touch an unclaimed lead only if the
-- touch also claims it. Writing a note on one, which changes no ownership at
-- all, was rejected -- and rejected as "new row violates row-level security
-- policy for table leads", which tells the person nothing about what they did
-- wrong, because they did nothing wrong.
--
-- Adding `assigned_to is null` to the check restores the sentence 0040 wrote
-- down. What it was actually protecting is untouched: the check still refuses
-- any row whose assigned_to is somebody else, so a member still cannot hand
-- their work to the other, and only an owner can reassign. It now also lets a
-- member put a lead back in the shared pool, which is the same act as
-- claiming, run backwards, and was never the thing being prevented.
--
-- Everything else in 0040 stays as it was; only this one clause moves.

drop policy if exists leads_update on public.leads;

create policy leads_update on public.leads for update
  using (
    org_id in (select auth_org_ids())
    and (
      public.auth_is_org_owner(org_id)
      or assigned_to = auth.uid()
      or assigned_to is null
    )
  )
  with check (
    org_id in (select auth_org_ids())
    and (
      public.auth_is_org_owner(org_id)
      or assigned_to = auth.uid()
      or assigned_to is null
    )
  );

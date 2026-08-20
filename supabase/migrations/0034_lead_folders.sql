-- Anfair · priečinky: the user's own grouping, alongside the engine's
--
-- Every axis the library could already sort or filter on belongs to the engine:
-- the score it computed, the stage the pipeline is in, the signals it found.
-- None of them express "these are the eight I'm calling on Thursday", and that
-- is the grouping a person actually works from. Folders are that, and nothing
-- else: no rules, no automation, no meaning the user did not put there.
--
-- Many-to-many on purpose, even though the word "folder" suggests containment.
-- A company can plausibly belong in both "Bratislava" and "Q3 outreach", and
-- with a single parent, filing it in the second silently removes it from the
-- first — a data loss the interface cannot warn about because it looks like a
-- move. A join table makes adding additive and removal explicit.

create table public.lead_folders (
  id         uuid primary key default gen_random_uuid(),
  org_id     uuid not null references public.organizations(id) on delete cascade,
  name       text not null check (length(btrim(name)) between 1 and 60),
  -- Manual order. Folders are a person's own filing, so alphabetical is not
  -- necessarily their order of importance.
  position   int  not null default 0,
  created_at timestamptz not null default now()
);

-- Case-insensitive: "Bratislava" and "bratislava" are the same folder to a
-- person, and two of them side by side is a bug they cannot fix.
create unique index lead_folders_org_name_key
  on public.lead_folders (org_id, lower(btrim(name)));
create index lead_folders_org_idx on public.lead_folders (org_id, position);

create table public.lead_folder_items (
  folder_id uuid not null references public.lead_folders(id) on delete cascade,
  lead_id   uuid not null references public.leads(id) on delete cascade,
  added_at  timestamptz not null default now(),
  primary key (folder_id, lead_id)
);
-- The library counts folders per lead and lists leads per folder; both
-- directions are hot enough to index. The primary key covers folder -> leads.
create index lead_folder_items_lead_idx on public.lead_folder_items (lead_id);

alter table public.lead_folders      enable row level security;
alter table public.lead_folder_items enable row level security;

create policy lead_folders_all on public.lead_folders for all
  using (org_id in (select public.auth_org_ids()))
  with check (org_id in (select public.auth_org_ids()));

-- Membership is derived from the folder rather than stored again on the item:
-- a second org_id column here could disagree with the folder's, and there is
-- no correct answer when it does.
create policy lead_folder_items_all on public.lead_folder_items for all
  using (
    folder_id in (
      select id from public.lead_folders
      where org_id in (select public.auth_org_ids())
    )
  )
  with check (
    folder_id in (
      select id from public.lead_folders
      where org_id in (select public.auth_org_ids())
    )
  );

grant select, insert, update, delete on public.lead_folders      to authenticated;
grant select, insert, update, delete on public.lead_folder_items to authenticated;

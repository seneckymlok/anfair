-- Anfair · who the letter is from
-- Drafts ended at "S pozdravom" with nobody underneath, because the drafting
-- prompt forbids inventing a sender: an LLM-authored name or agency would be
-- exactly the kind of invented fact the whole chain exists to prevent. The
-- sender is therefore configuration, not generation. The model may reference
-- the agency's identity as context for its own offer (never as a claim about
-- the recipient), and the signature block itself is appended by code so it is
-- byte-for-byte what the organization typed.
--
-- These live on organizations rather than a separate table: one identity per
-- organization is the whole model today, and org_update already restricts
-- writes to owner/admin.

alter table public.organizations
  add column sender_name         text,
  -- "konateľ", "account manager"; printed under the name when present.
  add column sender_role         text,
  -- Trading name when it differs from the registered organization name.
  add column agency_name         text,
  -- One sentence on what the agency does, given to the drafting model so the
  -- offer is concrete instead of "radi vám pomôžeme".
  add column services_description text,
  add column sender_email        text,
  add column sender_phone        text,
  add column sender_website      text;

comment on column public.organizations.sender_name is
  'Required before a draft can carry a signature; the UI treats its absence as an incomplete profile.';

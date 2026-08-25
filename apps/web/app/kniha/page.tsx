import { redirect } from "next/navigation";
import { supabaseServer } from "@/lib/supabase/server";
import { signOut } from "@/app/actions";
import { AppShell } from "@/components/AppShell";
import { Library, type LibraryLead } from "@/components/library/Library";
import { LibraryTabs } from "@/components/library/LibraryTabs";
import type { WatchCard } from "@/components/WatchPanel";

export const dynamic = "force-dynamic";

/** The library: every company this org has ever labelled, and the surface the
 * work actually happens on.
 *
 * Deliberately a light query. The list needs a name, a stage, a score and
 * enough to compute what a lead owes you; the full dossier — scrape results,
 * drafts, contacts, the note history — is fetched per lead by the detail panel
 * when one is selected. Loading all of it for a few hundred leads up front is
 * what made the old single-page book slow, and none of it is readable until
 * something is selected anyway.
 */
export default async function LibraryPage() {
  const supabase = await supabaseServer();
  const {
    data: { user },
  } = await supabase.auth.getUser();
  if (!user) redirect("/login");

  const { data: membership } = await supabase
    .from("organization_members")
    .select("org_id, role, organizations(name)")
    .eq("user_id", user.id)
    .limit(1)
    .maybeSingle();
  if (!membership) redirect("/onboarding");

  const orgName =
    (membership.organizations as unknown as { name: string } | null)?.name ?? "";
  // Four stages, not six sequential awaits. Everything that only needs org_id
  // — the wallet, the leads, the folders and their membership — has no reason
  // to queue behind the others, and at ~35ms per round trip to eu-west-1 that
  // ordering was pure latency. Contacts still follow the leads because they are
  // keyed on company, and PostgREST has no subquery to get those ids without
  // the first result.
  const [
    { data: wallet },
    { data: leadRows },
    { data: folderRows },
    { data: itemRows },
    { data: watchRows },
  ] = await Promise.all([
    supabase
      .from("internal_wallets")
      .select("balance_credits")
      .eq("org_id", membership.org_id)
      .maybeSingle(),
    supabase
      .from("leads")
      .select(
        `id, status, priority_score, priority_flag, signals, notes, created_at, updated_at, assigned_to,
         companies(id, name, ico, country, website_url, website_verification),
         lenses(priority_threshold, signal_weights),
         drafts(id)`,
      )
      .eq("org_id", membership.org_id)
      .order("updated_at", { ascending: false })
      .limit(2000),
    supabase
      .from("lead_folders")
      .select("id, name")
      .eq("org_id", membership.org_id)
      .order("position"),
    supabase
      .from("lead_folder_items")
      .select("folder_id, lead_id, lead_folders!inner(org_id)")
      .eq("lead_folders.org_id", membership.org_id),
    // Stráže moved here from Prieskum: a recurring watch is set up once and
    // checked on rarely, closer kin to what this page manages than to what
    // starting a single search does. The lens name comes back nested rather
    // than through a second map -- the id -> name lookup Prieskum needed for
    // several things at once has no other caller here.
    supabase
      .from("watches")
      .select(
        "id, prompt, status, max_leads_per_day, leads_created, last_run_at, created_at, lenses(name)",
      )
      .eq("org_id", membership.org_id)
      .order("created_at", { ascending: false }),
  ]);

  // Contacts hang off the company, not the lead, so they cannot be nested in
  // the query above without embedding companies twice. One extra round trip
  // for the whole page. Only the *presence* of a reachable contact matters
  // here — it decides whether a lead can be acted on today; the addresses
  // themselves belong to the detail panel.
  const companyIds = [
    ...new Set(
      (leadRows ?? [])
        .map((r) => (r.companies as unknown as { id: string } | null)?.id)
        .filter((id): id is string => Boolean(id)),
    ),
  ];
  const { data: contactRows } = companyIds.length
    ? await supabase
        .from("contacts")
        .select("company_id, kind")
        .in("company_id", companyIds)
        .in("kind", ["email", "phone"])
    : { data: [] };
  const reachable = new Set(
    (contactRows ?? []).map((c) => c.company_id as string),
  );

  const leads: LibraryLead[] = (leadRows ?? []).map((row) => {
    const company = row.companies as unknown as {
      id: string; name: string; ico: string; country: string;
      website_url: string | null; website_verification: string | null;
    } | null;
    return {
      id: row.id,
      status: row.status,
      priority_score: row.priority_score,
      priority_flag: row.priority_flag,
      signals: row.signals,
      notes: row.notes,
      created_at: row.created_at,
      updated_at: row.updated_at,
      company,
      lens: row.lenses as unknown as {
        priority_threshold: number;
        signal_weights: Record<string, number>;
      } | null,
      assigned_to: (row.assigned_to as string | null) ?? null,
      hasDraft: ((row.drafts as unknown as { id: string }[]) ?? []).length > 0,
      hasContact: company ? reachable.has(company.id) : false,
    };
  });

  const folderMembership: Record<string, string[]> = {};
  const counts: Record<string, number> = {};
  for (const row of itemRows ?? []) {
    const leadId = row.lead_id as string;
    const folderId = row.folder_id as string;
    (folderMembership[leadId] ??= []).push(folderId);
    counts[folderId] = (counts[folderId] ?? 0) + 1;
  }
  const folders = (folderRows ?? []).map((f) => ({
    id: f.id as string,
    name: f.name as string,
    count: counts[f.id as string] ?? 0,
  }));

  const watches: WatchCard[] = (watchRows ?? []).map((w) => ({
    id: w.id as string,
    prompt: w.prompt as string,
    status: w.status as string,
    max_leads_per_day: w.max_leads_per_day as number,
    leads_created: w.leads_created as number,
    last_run_at: w.last_run_at as string | null,
    created_at: w.created_at as string,
    lens_name:
      (w.lenses as unknown as { name: string } | null)?.name ?? null,
  }));

  return (
    <AppShell
      orgName={orgName}
      balance={wallet?.balance_credits ?? 0}
      userEmail={user.email ?? ""}
      isOwner={membership.role === "owner"}
      signOut={signOut}
    >
      <LibraryTabs
        leads={leads}
        folders={folders}
        folderMembership={folderMembership}
        currentUserId={user.id}
        watches={watches}
      />
    </AppShell>
  );
}

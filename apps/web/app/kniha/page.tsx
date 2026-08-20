import { redirect } from "next/navigation";
import { supabaseServer } from "@/lib/supabase/server";
import { signOut } from "@/app/actions";
import { AppShell } from "@/components/AppShell";
import { Library, type LibraryLead } from "@/components/library/Library";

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
    .select("org_id, organizations(name)")
    .eq("user_id", user.id)
    .limit(1)
    .maybeSingle();
  if (!membership) redirect("/onboarding");

  const orgName =
    (membership.organizations as unknown as { name: string } | null)?.name ?? "";
  const { data: wallet } = await supabase
    .from("internal_wallets")
    .select("balance_credits")
    .eq("org_id", membership.org_id)
    .maybeSingle();

  const { data: leadRows } = await supabase
    .from("leads")
    .select(
      `id, status, priority_score, priority_flag, signals, notes, created_at, updated_at,
       companies(id, name, ico, country, website_url, website_verification),
       lenses(priority_threshold, signal_weights),
       drafts(id)`,
    )
    .eq("org_id", membership.org_id)
    .order("updated_at", { ascending: false })
    .limit(2000);

  // Contacts hang off the company, not the lead, so they cannot be nested in
  // the query above without embedding companies twice. One extra round trip
  // for the whole page, exactly as /app does for awards. Only the *presence*
  // of a reachable contact matters here — it decides whether a lead can be
  // acted on today; the addresses themselves belong to the detail panel.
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
      hasDraft: ((row.drafts as unknown as { id: string }[]) ?? []).length > 0,
      hasContact: company ? reachable.has(company.id) : false,
    };
  });

  // Folders and their membership, fetched flat and shaped here: the client
  // needs counts per folder and folders per lead, and deriving both from one
  // list of pairs keeps them from disagreeing.
  const [{ data: folderRows }, { data: itemRows }] = await Promise.all([
    supabase
      .from("lead_folders")
      .select("id, name")
      .eq("org_id", membership.org_id)
      .order("position"),
    supabase
      .from("lead_folder_items")
      .select("folder_id, lead_id, lead_folders!inner(org_id)")
      .eq("lead_folders.org_id", membership.org_id),
  ]);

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

  return (
    <AppShell
      orgName={orgName}
      balance={wallet?.balance_credits ?? 0}
      userEmail={user.email ?? ""}
      signOut={signOut}
    >
      <Library
        leads={leads}
        folders={folders}
        folderMembership={folderMembership}
      />
    </AppShell>
  );
}

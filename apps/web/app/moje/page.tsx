import { redirect } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { MyLeads, type MyLead } from "@/components/call/MyLeads";
import { scoreboard, signOut } from "@/app/actions";
import { Leaderboard } from "@/components/call/Leaderboard";
import { StatLink } from "@/components/StatLink";
import { ScoreStrip } from "@/components/call/ScoreStrip";
import { supabaseServer } from "@/lib/supabase/server";

export const dynamic = "force-dynamic";

export default async function MyPage() {
  const supabase = await supabaseServer();
  const [
    {
      data: { user },
    },
    { data: membership },
  ] = await Promise.all([
    supabase.auth.getUser(),
    supabase
      .from("organization_members")
      .select("org_id, role, organizations(name, weekly_client_target)")
      .limit(1)
      .maybeSingle(),
  ]);
  if (!user) redirect("/login");
  if (!membership) redirect("/onboarding");

  const org = membership.organizations as unknown as {
    name: string | null;
    weekly_client_target: number | null;
  } | null;

  // Same shape Knižnica fetches for its own leads, plus municipality (which
  // the calling card wants and the library's own list does not). Fetching it
  // is what lets a lead opened from Moje use the exact same detail panel as
  // one opened from Knižnica -- richer notes here cost this query, not a
  // second note-taking component.
  const [{ data: leadRows }, { data: wallet }, scores] = await Promise.all([
    supabase
      .from("leads")
      .select(
        `id, status, priority_score, priority_flag, signals, notes, created_at, updated_at, assigned_to,
         companies(id, name, ico, country, municipality, website_url, website_verification),
         lenses(priority_threshold, signal_weights),
         drafts(id)`,
      )
      .eq("assigned_to", user.id)
      .order("updated_at", { ascending: false })
      .limit(200),
    supabase
      .from("internal_wallets")
      .select("balance_credits")
      .eq("org_id", membership.org_id)
      .maybeSingle(),
    scoreboard(),
  ]);

  // Phones for the companies on the page, in one query rather than one per
  // card: the number is why somebody opens this screen, and it should not
  // cost a round trip each.
  const companyIds = (leadRows ?? [])
    .map((r) => (r.companies as unknown as { id?: string } | null)?.id)
    .filter((id): id is string => Boolean(id));
  const { data: contactRows } = companyIds.length
    ? await supabase
        .from("contacts")
        .select("company_id, kind, value, confidence")
        .in("company_id", companyIds)
    : { data: [] };
  const phoneByCompany = new Map<string, string>();
  const contactedCompanies = new Set<string>();
  for (const c of contactRows ?? []) {
    contactedCompanies.add(c.company_id as string);
    if (c.kind === "phone" && !phoneByCompany.has(c.company_id as string))
      phoneByCompany.set(c.company_id as string, c.value as string);
  }

  // My own pipeline, not the org's: this used to be a whole-book tile row on
  // Prieskum, which stopped making sense once that page's job narrowed to
  // starting a new search. "Získaných" is dropped here rather than repeated
  // -- MyLeads already states it inline, and ScoreStrip states it again as
  // clients_total, so a third copy would be noise rather than a number.
  const REPLIED = new Set(["replied", "interested", "won"]);
  const TOUCHED = new Set(["contacted", "replied", "interested", "won", "lost"]);
  const statusCounts: Record<string, number> = {};
  for (const row of leadRows ?? []) {
    const st = row.status as string;
    statusCounts[st] = (statusCounts[st] ?? 0) + 1;
  }
  const touched = [...TOUCHED].reduce((n, s) => n + (statusCounts[s] ?? 0), 0);
  const replies = [...REPLIED].reduce((n, s) => n + (statusCounts[s] ?? 0), 0);

  const leads: MyLead[] = (leadRows ?? []).map((row) => {
    const company = row.companies as unknown as {
      id: string;
      name: string;
      ico: string;
      country: string;
      municipality: string | null;
      website_url: string | null;
      website_verification: string | null;
    } | null;
    return {
      id: row.id as string,
      status: row.status as string,
      priority_score: row.priority_score as number,
      priority_flag: row.priority_flag as string | null,
      signals: row.signals as Record<string, boolean> | null,
      notes: row.notes as string | null,
      created_at: row.created_at as string,
      updated_at: row.updated_at as string,
      assigned_to: row.assigned_to as string | null,
      lens: row.lenses as unknown as {
        priority_threshold: number;
        signal_weights: Record<string, number>;
      } | null,
      hasDraft: ((row.drafts as unknown as { id: string }[]) ?? []).length > 0,
      company: company
        ? {
            id: company.id,
            name: company.name,
            ico: company.ico,
            country: company.country,
            municipality: company.municipality,
            website_url: company.website_url,
            website_verification: company.website_verification,
          }
        : null,
      hasContact: company ? contactedCompanies.has(company.id) : false,
      phone: company ? (phoneByCompany.get(company.id) ?? null) : null,
    };
  });

  return (
    <AppShell
      orgName={org?.name ?? "Vaša organizácia"}
      balance={wallet?.balance_credits ?? 0}
      userEmail={user.email ?? ""}
      isOwner={membership.role === "owner"}
      signOut={signOut}
    >
      {/* AppShell's <main> is overflow-hidden so master-detail pages can
          scroll their panes independently; an ordinary flowing page has to
          bring its own scroll container or it is simply clipped at the fold.
          Same wrapper /app and /stav use. */}
      <div className="scroll-y h-full">
        <div className="mx-auto max-w-lg px-6 py-10">
        <h1 className="text-center font-serif text-[30px] tracking-tight">
          Moje
        </h1>
        <p className="mx-auto mt-2 max-w-xs text-center text-[13.5px] leading-relaxed text-muted">
          Firmy, ktoré si si zobrala. Klikni na jednu a zapíš si k nej, čo
          treba.
        </p>
        <div className="mt-8">
          <ScoreStrip
            me={scores.find((s) => s.user_id === user.id) ?? null}
            target={org?.weekly_client_target ?? 3}
            orgId={membership.org_id}
          />

          {leads.length > 0 && (
            // Three, not four: a fourth "waiting to be contacted" tile would
            // have linked to a filtered /kniha view that mixes in unclaimed
            // leads too, since the library has no "assigned to me" filter --
            // showing more companies than the number promised. Better three
            // honest tiles than four where one overstates its own link.
            <section
              aria-label="Prehľad"
              className="mb-8 grid grid-cols-3 gap-2"
            >
              <StatLink href="/kniha" value={leads.length} label="mojich leadov" />
              <StatLink
                href="/kniha?stav=contacted"
                value={touched}
                label="oslovených"
              />
              <StatLink
                href="/kniha?stav=replied"
                value={`${touched ? Math.round((replies / touched) * 100) : 0}%`}
                label="miera odpovedí"
                tone="text-lime-strong"
              />
            </section>
          )}

          <MyLeads leads={leads} currentUserId={user.id} />
          <Leaderboard scores={scores} meId={user.id} />
        </div>
        </div>
      </div>
    </AppShell>
  );
}

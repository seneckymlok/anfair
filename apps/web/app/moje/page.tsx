import { redirect } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { MyLeads, type MyLead } from "@/components/call/MyLeads";
import { signOut } from "@/app/actions";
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
      .select("org_id, organizations(name)")
      .limit(1)
      .maybeSingle(),
  ]);
  if (!user) redirect("/login");
  if (!membership) redirect("/onboarding");

  const org = membership.organizations as unknown as { name: string | null } | null;

  const [{ data: leadRows }, { data: wallet }] = await Promise.all([
    supabase
      .from("leads")
      .select("id, status, updated_at, companies(id, name, municipality)")
      .eq("assigned_to", user.id)
      .order("updated_at", { ascending: false })
      .limit(100),
    supabase
      .from("internal_wallets")
      .select("balance_credits")
      .eq("org_id", membership.org_id)
      .maybeSingle(),
  ]);

  // Phones for the companies on the page, in one query rather than one per
  // card: the number is why somebody opens this screen, and it should not
  // cost a round trip each.
  const companyIds = (leadRows ?? [])
    .map((r) => (r.companies as unknown as { id?: string } | null)?.id)
    .filter((id): id is string => Boolean(id));
  const { data: phoneRows } = companyIds.length
    ? await supabase
        .from("contacts")
        .select("company_id, value, confidence")
        .eq("kind", "phone")
        .in("company_id", companyIds)
    : { data: [] };
  const phoneByCompany = new Map<string, string>();
  for (const c of phoneRows ?? []) {
    if (!phoneByCompany.has(c.company_id as string))
      phoneByCompany.set(c.company_id as string, c.value as string);
  }

  const leads: MyLead[] = (leadRows ?? []).map((row) => {
    const company = row.companies as unknown as {
      id: string;
      name: string;
      municipality: string | null;
    } | null;
    return {
      id: row.id as string,
      status: row.status as string,
      updated_at: row.updated_at as string,
      company: company
        ? { name: company.name, municipality: company.municipality }
        : null,
      phone: company ? (phoneByCompany.get(company.id) ?? null) : null,
    };
  });

  return (
    <AppShell
      orgName={org?.name ?? "Vaša organizácia"}
      balance={wallet?.balance_credits ?? 0}
      userEmail={user.email ?? ""}
      signOut={signOut}
    >
      <div className="mx-auto max-w-lg px-6 py-10">
        <h1 className="text-center font-serif text-[30px] tracking-tight">
          Moje
        </h1>
        <p className="mx-auto mt-2 max-w-xs text-center text-[13.5px] leading-relaxed text-muted">
          Firmy, ktoré si si zobrala. Keď z niektorej bude klient, klikni.
        </p>
        <div className="mt-8">
          <MyLeads leads={leads} />
        </div>
      </div>
    </AppShell>
  );
}

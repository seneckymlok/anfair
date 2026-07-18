import { redirect } from "next/navigation";
import { supabaseServer } from "@/lib/supabase/server";
import { signOut } from "@/app/actions";
import { HuntForm } from "@/components/HuntForm";
import { LeadRow, type Lead } from "@/components/LeadRow";

export const dynamic = "force-dynamic";

export default async function Dashboard() {
  const supabase = await supabaseServer();

  const { data: membership } = await supabase
    .from("organization_members")
    .select("org_id, organizations(name)")
    .limit(1)
    .maybeSingle();
  if (!membership) redirect("/onboarding");

  const orgName =
    (membership.organizations as unknown as { name: string } | null)?.name ??
    "Your organization";

  const [{ data: wallet }, { data: leads }, { data: plans }] =
    await Promise.all([
      supabase
        .from("internal_wallets")
        .select("balance_credits")
        .eq("org_id", membership.org_id)
        .maybeSingle(),
      supabase
        .from("leads")
        .select(
          `id, status, priority_score, priority_flag, created_at,
           companies(name, ico, country),
           drafts(id, draft_text, model, attempt_number, created_at)`,
        )
        .eq("org_id", membership.org_id)
        .order("priority_score", { ascending: false })
        .order("created_at", { ascending: false })
        .limit(50),
      supabase
        .from("subscription_plans")
        .select("name, monthly_credits, price_eur_month")
        .order("price_eur_month"),
    ]);

  const balance = wallet?.balance_credits ?? 0;

  return (
    <div className="mx-auto w-full max-w-6xl px-6 pb-24">
      <header className="flex items-baseline justify-between border-b border-line py-5">
        <div className="flex items-baseline gap-4">
          <span className="font-mono text-sm font-semibold uppercase tracking-[0.3em] text-acid">
            Anfair
          </span>
          <span className="text-sm text-muted">{orgName}</span>
        </div>
        <div className="flex items-center gap-6">
          <span className="font-mono text-sm">
            <span className="text-muted">credits </span>
            <span className={balance === 0 ? "text-danger" : "text-acid"}>
              {balance}
            </span>
          </span>
          <form action={signOut}>
            <button className="font-mono text-xs text-muted hover:text-ink">
              sign out
            </button>
          </form>
        </div>
      </header>

      <section className="mt-10 grid gap-10 lg:grid-cols-[1fr_260px]">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight">
            Run a hunt.
          </h1>
          <p className="mt-1 text-sm text-muted">
            Describe what you&apos;re after; paste targets one per line as{" "}
            <code className="font-mono text-xs text-ink">
              COUNTRY;IČO;URL;NAME
            </code>
            . The engine runs only the scrapers your Lens needs.
          </p>
          <HuntForm />
        </div>

        <aside className="border border-line bg-panel p-5">
          <p className="font-mono text-xs uppercase tracking-widest text-muted">
            Plans
          </p>
          <ul className="mt-4 space-y-4">
            {(plans ?? []).map((p) => (
              <li key={p.name} className="flex items-baseline justify-between">
                <div>
                  <p className="text-sm font-bold">{p.name}</p>
                  <p className="font-mono text-xs text-muted">
                    {p.monthly_credits.toLocaleString()} cr / mo
                  </p>
                </div>
                <p className="font-mono text-sm text-acid">
                  €{p.price_eur_month}
                </p>
              </li>
            ))}
          </ul>
          <p className="mt-5 border-t border-line pt-4 font-mono text-[11px] leading-relaxed text-muted">
            Billing goes live with Stripe. Month 1 runs on concierge onboarding
            — ask us for a free sample list.
          </p>
        </aside>
      </section>

      <section className="mt-14">
        <div className="flex items-baseline justify-between">
          <h2 className="text-lg font-extrabold tracking-tight">Leads</h2>
          <p className="font-mono text-xs text-muted">
            sorted by priority score
          </p>
        </div>

        {(leads ?? []).length === 0 ? (
          <p className="mt-6 border border-dashed border-line p-10 text-center font-mono text-sm text-muted">
            No leads yet — run your first hunt above.
          </p>
        ) : (
          <ul className="mt-4 divide-y divide-line border border-line">
            {(leads as unknown as Lead[]).map((lead) => (
              <LeadRow key={lead.id} lead={lead} />
            ))}
          </ul>
        )}
      </section>

      <footer className="mt-24 border-t border-line pt-6 pb-2 text-center">
        <p className="font-mono text-xs text-muted">
          Made by{" "}
          <a
            href="https://nexystech.com"
            className="font-serif text-sm text-ink transition-colors hover:text-[#7C3AED]"
          >
            NexysTech
          </a>
        </p>
      </footer>
    </div>
  );
}

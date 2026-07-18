import { redirect } from "next/navigation";
import { supabaseServer } from "@/lib/supabase/server";
import { signOut } from "@/app/actions";
import { HuntForm } from "@/components/HuntForm";
import { LeadRow, type Lead } from "@/components/LeadRow";
import { Logo } from "@/components/Logo";

export const dynamic = "force-dynamic";

export default async function Home() {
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
  const hasLeads = (leads ?? []).length > 0;

  return (
    <div className="flex min-h-screen flex-col">
      {/* ── recessive top bar ── */}
      <header className="mx-auto flex w-full max-w-4xl items-center justify-between px-6 py-5">
        <span className="flex items-center gap-2.5">
          <Logo size={20} />
          <span className="text-[15px] font-semibold tracking-tight">
            Anfair
          </span>
        </span>
        <div className="flex items-center gap-5 text-sm">
          <span className="hidden text-faint sm:inline">{orgName}</span>
          <span className="t flex items-center gap-2 rounded-full border border-edge px-3 py-1.5 text-[13px] text-muted">
            <span
              className={`inline-block h-1.5 w-1.5 rounded-full ${balance === 0 ? "bg-danger" : "bg-ember"}`}
            />
            {balance.toLocaleString()} credits
          </span>
          <form action={signOut}>
            <button className="t text-[13px] text-faint hover:text-ink">
              Sign out
            </button>
          </form>
        </div>
      </header>

      <main className="mx-auto w-full max-w-4xl flex-1 px-6">
        {/* ── the question ── */}
        <section
          className={`hero-glow flex flex-col items-center text-center ${hasLeads ? "pt-14" : "pt-[15vh]"}`}
        >
          <h1 className="flex items-center gap-4 font-serif text-4xl leading-tight tracking-tight text-ink">
            <Logo size={34} />
            Who are we hunting today?
          </h1>
          <p className="mt-4 max-w-md text-[15px] leading-relaxed text-muted">
            Every fact pulled from official registries and live websites.
            Nothing invented.
          </p>
          <HuntForm />
        </section>

        {/* ── results ── */}
        {hasLeads && (
          <section className="mt-20 pb-8">
            <div className="mb-4 flex items-baseline justify-between px-1">
              <h2 className="font-serif text-2xl text-ink">Your leads</h2>
              <span className="text-[13px] text-faint">
                ranked by priority
              </span>
            </div>
            <ul className="space-y-3">
              {(leads as unknown as Lead[]).map((lead) => (
                <LeadRow key={lead.id} lead={lead} />
              ))}
            </ul>
          </section>
        )}

        {!hasLeads && (
          <p className="mt-24 text-center text-sm text-faint">
            No leads yet — your first hunt starts above.
          </p>
        )}
      </main>

      {/* ── quiet footer ── */}
      <footer className="mx-auto w-full max-w-4xl px-6 pb-8 pt-16">
        <div className="flex flex-col items-center gap-3 border-t border-edge pt-6 text-[13px] text-faint sm:flex-row sm:justify-between">
          <span>
            {(plans ?? [])
              .map(
                (p) =>
                  `${p.name} €${p.price_eur_month} · ${p.monthly_credits.toLocaleString()} cr`,
              )
              .join("  —  ")}
          </span>
          <span>
            Made by{" "}
            <a
              href="https://nexystech.com"
              className="t font-credit text-[15px] text-muted hover:text-[#7C3AED]"
            >
              NexysTech
            </a>
          </span>
        </div>
      </footer>
    </div>
  );
}

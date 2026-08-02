import { redirect } from "next/navigation";
import { supabaseServer } from "@/lib/supabase/server";
import { signOut } from "@/app/actions";
import { HuntForm } from "@/components/HuntForm";
import { LeadRow, type Lead } from "@/components/LeadRow";
import { Logo, Wordmark } from "@/components/Logo";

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
          `id, status, priority_score, priority_flag, created_at, updated_at,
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

  // Outcome analytics: computed over the whole org book (statuses + the
  // signals that were true at scoring time), not just the visible page.
  const { data: book } = await supabase
    .from("leads")
    .select("status, signals")
    .eq("org_id", membership.org_id)
    .limit(1000);
  const counts: Record<string, number> = {};
  const signalStats: Record<string, { contacted: number; replied: number }> = {};
  const REPLIED = new Set(["replied", "interested", "won"]);
  const TOUCHED = new Set(["contacted", "replied", "interested", "won", "lost"]);
  for (const l of book ?? []) {
    counts[l.status] = (counts[l.status] ?? 0) + 1;
    if (TOUCHED.has(l.status)) {
      for (const [sig, passed] of Object.entries(
        (l.signals ?? {}) as Record<string, boolean>,
      )) {
        if (!passed) continue;
        signalStats[sig] ??= { contacted: 0, replied: 0 };
        signalStats[sig].contacted += 1;
        if (REPLIED.has(l.status)) signalStats[sig].replied += 1;
      }
    }
  }
  const touched = [...TOUCHED].reduce((n, s) => n + (counts[s] ?? 0), 0);
  const replies = [...REPLIED].reduce((n, s) => n + (counts[s] ?? 0), 0);
  const showAnalytics = touched > 0;

  return (
    <div className="flex min-h-screen flex-col">
      {/* ── recessive top bar ── */}
      <header className="mx-auto flex w-full max-w-4xl items-center justify-between px-6 py-5">
        <Wordmark height={19} />
        <div className="flex items-center gap-5 text-sm">
          <span className="hidden text-faint sm:inline">{orgName}</span>
          <span className="t flex items-center gap-2 rounded-full border border-edge px-3 py-1.5 text-[13px] text-muted">
            <span
              className={`inline-block h-1.5 w-1.5 rounded-full ${balance === 0 ? "bg-danger" : "bg-lime"}`}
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
          className={`flex flex-col items-center text-center ${hasLeads ? "pt-16" : "pt-[18vh]"}`}
        >
          <h1 className="flex items-center gap-3 font-serif text-4xl leading-tight tracking-tight text-ink">
            <Logo size={40} />
            Who are we hunting today?
          </h1>
          <p className="mt-4 text-[15px] text-muted">
            Verified facts from official registries. Nothing invented.
          </p>
          <HuntForm />
        </section>

        {/* ── the loop's scoreboard ── */}
        {showAnalytics && (
          <section className="mx-auto mt-16 flex max-w-2xl flex-wrap items-baseline justify-center gap-x-8 gap-y-2 text-[13px] text-muted">
            <span>
              <span className="text-[17px] font-semibold text-ink">
                {(book ?? []).length}
              </span>{" "}
              leads
            </span>
            <span>
              <span className="text-[17px] font-semibold text-ink">
                {touched}
              </span>{" "}
              contacted
            </span>
            <span>
              <span className="text-[17px] font-semibold text-lime-strong">
                {touched ? Math.round((replies / touched) * 100) : 0}%
              </span>{" "}
              reply rate
            </span>
            <span>
              <span className="text-[17px] font-semibold text-verify">
                {counts["won"] ?? 0}
              </span>{" "}
              won
            </span>
            {Object.entries(signalStats)
              .filter(([, s]) => s.contacted >= 3)
              .map(([sig, s]) => (
                <span key={sig} className="text-faint">
                  {sig.replaceAll("_", " ")}:{" "}
                  {Math.round((s.replied / s.contacted) * 100)}% reply
                </span>
              ))}
          </section>
        )}

        {/* ── results ── */}
        {hasLeads && (
          <section className="mt-14 pb-8">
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
      </main>

      {/* ── quiet footer ── */}
      <footer className="mx-auto w-full max-w-4xl px-6 pb-10 pt-16 text-center">
        <p className="text-[12.5px] text-faint">
          {(plans ?? [])
            .map(
              (p) =>
                `${p.name} €${p.price_eur_month} · ${p.monthly_credits.toLocaleString()} cr`,
            )
            .join("   —   ")}
        </p>
      </footer>
    </div>
  );
}

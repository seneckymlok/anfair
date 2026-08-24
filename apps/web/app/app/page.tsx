import Link from "next/link";
import { redirect } from "next/navigation";
import { supabaseServer } from "@/lib/supabase/server";
import { signOut } from "@/app/actions";
import { AutoRefresh } from "@/components/AutoRefresh";
import { CompanySearch } from "@/components/CompanySearch";
import { HuntForm } from "@/components/HuntForm";
import { type Lead } from "@/components/LeadRow";
import { HuntResults } from "@/components/HuntResults";
import type { AwardRow, ContactRow } from "@/lib/findings";
import {
  ResearchPanel,
  type HuntRow,
  type ResearchingLead,
} from "@/components/ResearchPanel";
import { Logo } from "@/components/Logo";
import { AppShell } from "@/components/AppShell";
import { WatchPanel, type WatchCard } from "@/components/WatchPanel";
import { isThin, pendingJobs } from "@/lib/findings";

export const dynamic = "force-dynamic";

/** Every lead fetch on this page must return the same shape, because rows from
 * the ranked window and rows pulled in by identity below are merged into one
 * list before rendering. */
const LEAD_SELECT = `id, status, priority_score, priority_flag, signals, lens_id, hunt_id, watch_id, created_at, updated_at,
   companies(id, name, ico, country, website_url, website_verification),
   scrape_jobs(scraper_key, status, result, finished_at),
   draft_jobs(status, error, created_at),
   drafts(id, draft_text, model, attempt_number, created_at)`;

export default async function Home() {
  const supabase = await supabaseServer();
  // Both at once. The membership query does not need the getUser() result --
  // it authenticates from the same cookie -- so awaiting them in sequence
  // spent a whole round trip waiting for nothing. The database is in Ireland
  // and the functions run there too (see vercel.json), but a round trip is
  // still a round trip and this page had six of them stacked.
  //
  // Order of the redirects is unchanged: an unauthenticated caller reads no
  // membership under RLS anyway, and is sent to /login before that matters.
  const [
    {
      data: { user },
    },
    { data: membership },
  ] = await Promise.all([
    supabase.auth.getUser(),
    // The organisation's own columns come back with the membership row that
    // already joins to it.
    supabase
      .from("organization_members")
      .select("org_id, organizations(name, sender_name)")
      .limit(1)
      .maybeSingle(),
  ]);
  if (!user) redirect("/login");
  if (!membership) redirect("/onboarding");

  const org = membership.organizations as unknown as {
    name: string | null;
    sender_name: string | null;
  } | null;
  const orgName = org?.name ?? "Vaša organizácia";
  // No configured sender means every letter ends unsigned; worth one quiet
  // prompt rather than letting it be discovered at send time.
  const senderMissing = !org?.sender_name;

  const recentIso = new Date(Date.now() - 15 * 60_000).toISOString();
  const AWARD_WINDOW_DAYS = 180;
  const [
    { data: wallet },
    { data: rankedLeads },
    { data: lenses },
    { data: hunts },
    { data: watchRows },
    { data: pendingScrapeRows },
    { data: pendingDraftRows },
    { data: book },
  ] = await Promise.all([
    supabase
      .from("internal_wallets")
      .select("balance_credits")
      .eq("org_id", membership.org_id)
      .maybeSingle(),
    supabase
      .from("leads")
      .select(LEAD_SELECT)
      .eq("org_id", membership.org_id)
      .order("priority_score", { ascending: false })
      .order("created_at", { ascending: false })
      .limit(50),
    supabase.from("lenses").select("id, name, signal_weights, priority_threshold"),
    supabase
      .from("hunts")
      .select("id, requested_count, status, tried_count, updated_at")
      .eq("org_id", membership.org_id)
      .or(`status.eq.active,updated_at.gte.${recentIso}`)
      .order("created_at", { ascending: false })
      .limit(5),
    supabase
      .from("watches")
      .select(
        "id, prompt, status, max_leads_per_day, leads_created, last_run_at, created_at, lens_id",
      )
      .eq("org_id", membership.org_id)
      .order("created_at", { ascending: false }),
    // Which leads are still moving. Asked of the job tables rather than of the
    // leads themselves: a lead's own row carries nothing that says "busy".
    supabase
      .from("scrape_jobs")
      .select("lead_id")
      .eq("org_id", membership.org_id)
      .in("status", ["queued", "running"])
      .limit(1000),
    supabase
      .from("draft_jobs")
      .select("lead_id")
      .eq("org_id", membership.org_id)
      .in("status", ["queued", "running"])
      .limit(1000),
    // The status tally for the overview. Depends on nothing, so it belongs
    // here rather than queued behind the rest — and only status is read, which
    // is why the signals jsonb is not selected for a thousand rows on a page
    // that re-runs every few seconds while research is live.
    supabase
      .from("leads")
      .select("status")
      .eq("org_id", membership.org_id)
      .limit(1000),
  ]);

  // ── Rank hides the present ──
  // The query above is ordered by priority_score, and a lead under research
  // has no score yet: scoring only runs once its jobs settle. So the moment an
  // org has ~50 scored leads, every brand-new lead sorts below the cut and is
  // absent from the page while it is the only thing actually happening — the
  // live research panel renders empty and the company seems to appear out of
  // nowhere, already finished, whenever its score lifts it into the window.
  // Fixed by fetching the rows that matter *now* by identity rather than by
  // rank: anything with a job in flight, plus everything belonging to the
  // hunts this page is already reporting on.
  // Capped: these ids travel in the query string, and a backed-up queue (a
  // worker that died holding hundreds of jobs) would otherwise build a URL
  // long enough to be rejected outright. The live panel cannot usefully show
  // more than a screenful anyway.
  const IN_FLIGHT_CAP = 60;
  const inFlightIds = [
    ...new Set(
      [...(pendingScrapeRows ?? []), ...(pendingDraftRows ?? [])].map(
        (r) => r.lead_id as string,
      ),
    ),
  ].slice(0, IN_FLIGHT_CAP);
  const shownHuntIds = (hunts ?? []).map((h) => h.id as string);
  const [{ data: inFlightLeads }, { data: huntLeads }] = await Promise.all([
    inFlightIds.length
      ? supabase.from("leads").select(LEAD_SELECT).in("id", inFlightIds)
      : { data: [] },
    shownHuntIds.length
      ? supabase
          .from("leads")
          .select(LEAD_SELECT)
          .eq("org_id", membership.org_id)
          .in("hunt_id", shownHuntIds)
          .order("created_at", { ascending: false })
          .limit(100)
      : { data: [] },
  ]);

  const leads = [...(rankedLeads ?? [])];
  const seenLeadIds = new Set(leads.map((l) => l.id as string));
  for (const extra of [...(inFlightLeads ?? []), ...(huntLeads ?? [])]) {
    if (!seenLeadIds.has(extra.id as string)) {
      seenLeadIds.add(extra.id as string);
      leads.push(extra);
    }
  }

  const balance = wallet?.balance_credits ?? 0;
  // Awards are keyed on (country, ico) rather than lead_id, so they cannot be
  // nested in the leads query. One extra round trip for the whole page.
  const icos = [
    ...new Set(
      (leads ?? [])
        .map((l) => (l.companies as unknown as { ico?: string } | null)?.ico)
        .filter((ico): ico is string => Boolean(ico)),
    ),
  ];
  const sinceAward = new Date(
    Date.now() - AWARD_WINDOW_DAYS * 86_400_000,
  )
    .toISOString()
    .slice(0, 10);
  // Contacts hang off the company; awards hang off its ICO. Neither needs the
  // other, and they used to be awaited one after the other -- a whole round
  // trip spent waiting on an unrelated query. Both derive from `leads`, which
  // is already in hand, so they go together.
  const companyIds = [
    ...new Set(
      (leads ?? [])
        .map((l) => (l.companies as unknown as { id?: string } | null)?.id)
        .filter((id): id is string => Boolean(id)),
    ),
  ];
  const [{ data: awards }, { data: contactRows }] = await Promise.all([
    icos.length
      ? supabase
          .from("procurement_awards")
          .select(
            "notice_number, winner_ico, buyer_name, title, amount, currency, publication_date, source_url",
          )
          .in("winner_ico", icos)
          .gte("publication_date", sinceAward)
          .order("publication_date", { ascending: false })
      : Promise.resolve({ data: [] }),
    companyIds.length
      ? supabase
          .from("contacts")
          .select(
            "company_id, kind, value, role, source_kind, source_url, confidence",
          )
          .in("company_id", companyIds)
      : Promise.resolve({ data: [] }),
  ]);
  // Newest first above, so the first row per company wins.
  const awardByIco = new Map<string, AwardRow>();
  for (const a of awards ?? []) {
    const ico = a.winner_ico as string;
    const seen = awardByIco.get(ico);
    if (seen) {
      seen.total = (seen.total ?? 1) + 1;
    } else {
      awardByIco.set(ico, { ...(a as unknown as AwardRow), total: 1 });
    }
  }

  const contactsByCompany = new Map<string, ContactRow[]>();
  for (const c of contactRows ?? []) {
    const list = contactsByCompany.get(c.company_id as string) ?? [];
    list.push(c as unknown as ContactRow);
    contactsByCompany.set(c.company_id as string, list);
  }

  const watchPromptById = new Map(
    (watchRows ?? []).map((w) => [w.id as string, w.prompt as string]),
  );
  const lensNameById = new Map(
    (lenses ?? []).map((l) => [l.id as string, l.name as string]),
  );
  const lensById = new Map(
    (lenses ?? []).map((l) => [
      l.id,
      {
        signal_weights: l.signal_weights as Record<string, number>,
        priority_threshold: l.priority_threshold as number,
      },
    ]),
  );

  // ── Progressive reveal: rozdeľ leady podľa stavu prieskumu ──
  // prebieha prieskum -> živý panel; hotové so zisteniami -> výsledky;
  // hotové bez zistení -> tichá sekcia dole.
  const researching: ResearchingLead[] = [];
  const results: Lead[] = [];
  const thin: Lead[] = [];
  const qualifiedByHunt = new Map<string, number>();
  const leadsByHunt = new Map<string, Lead[]>();

  for (const raw of (leads ?? []) as unknown as (Lead & {
    lens_id: string | null;
    hunt_id: string | null;
    watch_id: string | null;
  })[]) {
    const lead: Lead = {
      ...raw,
      lens: raw.lens_id ? (lensById.get(raw.lens_id) ?? null) : null,
      award: raw.companies?.ico
        ? (awardByIco.get(raw.companies.ico) ?? null)
        : null,
      contacts: raw.companies?.id
        ? (contactsByCompany.get(raw.companies.id) ?? [])
        : [],
      // A lead the user never asked for needs to say where it came from.
      from_watch: raw.watch_id ? (watchPromptById.get(raw.watch_id) ?? "stráž") : null,
    };
    const jobs = lead.scrape_jobs ?? [];
    if (pendingJobs(jobs) > 0) {
      researching.push({
        id: lead.id,
        companyName: lead.companies?.name ?? "…",
        jobs,
      });
    } else if (
      lead.companies &&
      isThin(lead.companies, jobs, lead.priority_score) &&
      ["new", "queued"].includes(lead.status)
    ) {
      thin.push(lead);
    } else {
      results.push(lead);
      if (raw.hunt_id) {
        const forHunt = leadsByHunt.get(raw.hunt_id) ?? [];
        forHunt.push(lead);
        leadsByHunt.set(raw.hunt_id, forHunt);
        // Counted the way hunts.check_and_refill counts it: priority_flag,
        // set by scoring exactly when the lens threshold is met. Counting
        // every settled lead here (as this once did) made the progress line
        // claim a goal the engine did not consider met.
        if (lead.priority_flag != null) {
          qualifiedByHunt.set(
            raw.hunt_id,
            (qualifiedByHunt.get(raw.hunt_id) ?? 0) + 1,
          );
        }
      }
    }
  }

  // The merged list arrived from two differently-ordered queries, so the order
  // the UI promises ("zoradené podľa priority") has to be restored here rather
  // than inherited from the ranked query alone.
  const byPriority = (a: Lead, b: Lead) =>
    b.priority_score - a.priority_score ||
    +new Date(b.created_at) - +new Date(a.created_at);
  results.sort(byPriority);
  thin.sort(byPriority);

  // Anything still moving in the worker keeps the page polling: research in
  // flight, a hunt still refilling, or a letter being written.
  const drafting = ((leads ?? []) as unknown as Lead[]).some((l) =>
    (l.draft_jobs ?? []).some(
      (j) => j.status === "queued" || j.status === "running",
    ),
  );

  const huntRows: HuntRow[] = (hunts ?? []).map((h) => ({
    id: h.id as string,
    requested_count: h.requested_count as number,
    status: h.status as string,
    tried_count: h.tried_count as number,
    qualified: qualifiedByHunt.get(h.id as string) ?? 0,
  }));

  const watchCards: WatchCard[] = (watchRows ?? []).map((w) => ({
    id: w.id as string,
    prompt: w.prompt as string,
    status: w.status as string,
    max_leads_per_day: w.max_leads_per_day as number,
    leads_created: w.leads_created as number,
    last_run_at: w.last_run_at as string | null,
    created_at: w.created_at as string,
    lens_name: lensNameById.get(w.lens_id as string) ?? null,
  }));

  // The hunt that just finished. The hunts query above already limits itself
  // to active or recently-updated rows, so anything here in a settled state
  // finished inside that window — which is exactly when "where did the
  // companies I just asked for go?" is the question being asked.
  const finishedHunt = huntRows.find(
    (h) => h.status === "fulfilled" || h.status === "exhausted",
  );
  const freshLeadIds = finishedHunt
    ? (leadsByHunt.get(finishedHunt.id) ?? []).map((l) => l.id)
    : [];
  const freshHunt = finishedHunt
    ? {
        requested: finishedHunt.requested_count,
        qualified: finishedHunt.qualified,
        tried: finishedHunt.tried_count,
        status: finishedHunt.status,
      }
    : null;

  // Tiering happens in the book now, so the old results/thin split collapses:
  // both are settled leads, and lib/tiers draws the line the Lens defines.
  const bookLeads = [...results, ...thin];
  const hasLeads = bookLeads.length > 0;

  // ── Výsledková analytika cez celú knihu leadov ──
  const counts: Record<string, number> = {};
  const REPLIED = new Set(["replied", "interested", "won"]);
  const TOUCHED = new Set(["contacted", "replied", "interested", "won", "lost"]);
  for (const l of book ?? []) {
    counts[l.status] = (counts[l.status] ?? 0) + 1;
  }
  const touched = [...TOUCHED].reduce((n, s) => n + (counts[s] ?? 0), 0);
  const replies = [...REPLIED].reduce((n, s) => n + (counts[s] ?? 0), 0);

  return (
    <AppShell
      orgName={orgName}
      balance={balance}
      userEmail={user.email ?? ""}
      signOut={signOut}
    >
      <div className="scroll-y h-full">
        <div className="mx-auto w-full max-w-4xl px-6 pb-16">
        {/* ── otázka ── */}
        <section
          className={`flex flex-col items-center text-center ${
            hasLeads || researching.length > 0 ? "pt-16" : "pt-[18vh]"
          }`}
        >
          <h1 className="flex items-center gap-3 font-serif text-4xl leading-tight tracking-tight text-ink">
            <Logo size={40} />
            Koho dnes hľadáme?
          </h1>
          <HuntForm />

          {/* Two different questions, so two inputs rather than one that tries
              to guess which was meant. The prompt describes a kind of company;
              this names one. Second because describing is the everyday use and
              naming is the occasional one. */}
          <div className="mt-8 border-t border-edge pt-6">
            <p className="mb-2.5 text-[12px] uppercase tracking-wide text-faint">
              Alebo hľadaj konkrétnu firmu
            </p>
            <CompanySearch />
          </div>
        </section>

        {/* The badge that used to carry this lived in the top bar, which no
            longer exists. Kept because an unconfigured signature means every
            letter goes out unsigned — worth one quiet line, once, where the
            letters are actually started. */}
        {senderMissing && (
          <p className="mx-auto mt-6 max-w-2xl text-center text-[13px] text-muted">
            Listy zatiaľ nemajú podpis.{" "}
            <Link href="/nastavenia" className="t text-lime-strong hover:text-lime">
              Doplniť v nastaveniach →
            </Link>
          </p>
        )}

        <AutoRefresh
          active={
            researching.length > 0 ||
            drafting ||
            huntRows.some((h) => h.status === "active")
          }
        />

        {/* ── živý prieskum ── */}
        <ResearchPanel leads={researching} hunts={huntRows} />

        {/* ── výsledková tabuľa ── */}
        {/* Every number here is a way into the library, not a readout: a count
            you cannot act on is decoration, and the whole point of the rail on
            /kniha is that clicking a stage shows you exactly those companies. */}
        {(book ?? []).length > 0 && (
          <section
            aria-label="Prehľad"
            className="mx-auto mt-16 grid max-w-2xl grid-cols-2 gap-2 sm:grid-cols-4"
          >
            <StatLink href="/kniha" value={(book ?? []).length} label="leadov" />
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
            <StatLink
              href="/kniha?stav=won"
              value={counts["won"] ?? 0}
              label="získaných"
              tone="text-verify"
            />
          </section>
        )}

        {/* ── čo prieskum našiel ── */}
        <HuntResults
          leads={bookLeads.filter((l) => freshLeadIds.includes(l.id))}
          funnel={freshHunt}
          bookTotal={(book ?? []).length}
        />

        <WatchPanel watches={watchCards} />
        </div>
      </div>
    </AppShell>
  );
}

/** A number worth clicking. Each one lands in the library already filtered to
 * the companies it counted, so the overview and the work share one vocabulary
 * instead of the overview being a dead end. */
function StatLink({
  href,
  value,
  label,
  tone,
}: {
  href: string;
  value: number | string;
  label: string;
  tone?: string;
}) {
  return (
    <Link
      href={href}
      className="t rounded-xl border border-edge bg-surface px-4 py-3 text-center hover:border-edge-2 hover:bg-surface-2"
    >
      <span className={`block text-[19px] font-semibold tabular-nums ${tone ?? "text-ink"}`}>
        {value}
      </span>
      <span className="mt-0.5 block text-[12px] text-muted">{label}</span>
    </Link>
  );
}

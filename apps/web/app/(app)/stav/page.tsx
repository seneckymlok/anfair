import { redirect } from "next/navigation";
import { supabaseServer } from "@/lib/supabase/server";
import { orchestratorFetch } from "@/lib/orchestrator";
import { AutoRefresh } from "@/components/AutoRefresh";
import { requireOrg } from "@/lib/org";

export const dynamic = "force-dynamic";

const JOB_LABELS: Record<string, string> = {
  ted_ingest_sk: "Verejné zákazky (TED)",
  pool_growth: "Rozširovanie fondu firiem",
  watch_sweep: "Obchôdzka stráží",
  website_prefetch: "Dohľadávanie webov",
};

const NUM = new Intl.NumberFormat("sk-SK");

function ago(seconds: number | null): string {
  if (seconds === null) return "ešte nebežalo";
  if (seconds < 90) return "pred chvíľou";
  if (seconds < 3600) return `pred ${Math.floor(seconds / 60)} min`;
  if (seconds < 86400) return `pred ${Math.floor(seconds / 3600)} h`;
  return `pred ${Math.floor(seconds / 86400)} dňami`;
}

function until(seconds: number | null): string {
  if (seconds === null) return "hneď";
  if (seconds <= 0) return "hneď";
  if (seconds < 3600) return `o ${Math.ceil(seconds / 60)} min`;
  return `o ${Math.floor(seconds / 3600)} h`;
}

function Stat({
  label,
  value,
  hint,
  tone,
}: {
  label: string;
  value: string | number;
  hint?: string;
  tone?: string;
}) {
  return (
    <div className="rounded-2xl border border-edge bg-surface px-5 py-4">
      <p className="text-[12px] uppercase tracking-wide text-faint">{label}</p>
      <p className={`mt-1.5 font-serif text-3xl ${tone ?? "text-ink"}`}>
        {typeof value === "number" ? NUM.format(value) : value}
      </p>
      {hint && <p className="mt-1 text-[12.5px] text-faint">{hint}</p>}
    </div>
  );
}

export default async function StatusPage() {
  const supabase = await supabaseServer();
  // The rail hides Stav from members, but hiding a link is not a permission:
  // the URL was reachable by typing it, and this page is the pool's own
  // operating data. The check the nav implied now actually happens.
  //
  // The orchestrator call needs nothing from the session, so it goes at the
  // same time rather than after -- it is the slowest thing on the page and it
  // was queued behind three round trips that had no bearing on it.
  const [{ role }, stats] = await Promise.all([
    requireOrg(supabase),
    orchestratorFetch("/stats"),
  ]);
  if (role !== "owner") redirect("/volat");

  const { status, body } = stats;
  const ok = status === 200;
  const pool = body?.pool ?? {};
  const awards = body?.awards ?? {};
  const contacts = body?.contacts ?? {};
  const org = body?.org ?? {};
  const jobs: Record<string, number | string | null>[] = body?.scheduler ?? [];

  // A stalled clock is the failure this page exists to make visible, so it is
  // judged against the job's own interval rather than a fixed number.
  const stalled = jobs.filter(
    (j) =>
      j.seconds_ago !== null &&
      Number(j.seconds_ago) > Number(j.interval_seconds) * 3,
  );

  return (
    <>
      {/* Always polling: this page exists to show a clock that may have
          stopped, and a stale number would defeat it. */}
      <AutoRefresh active intervalMs={20000} />
      <div className="scroll-y h-full">
        <div className="mx-auto w-full max-w-3xl px-6 py-8">
          <h1 className="font-serif text-3xl tracking-tight text-ink">
            Stav systému
          </h1>
          <p className="mt-2 text-[14px] text-muted">
            Čo Anfair vie a či hodiny stále tikajú. Obnovuje sa samo.
          </p>

          {!ok && (
            <p className="mt-6 rounded-xl border border-danger/40 bg-danger/10 px-4 py-3 text-[13.5px] text-danger">
              Motor neodpovedá ({status}). Dáta nižšie chýbajú, nie sú nulové.
            </p>
          )}

          {/* ── fond ── */}
          <h2 className="mt-10 text-[12px] font-medium uppercase tracking-wide text-faint">
            Fond firiem
          </h2>
          <div className="mt-3 grid gap-3 sm:grid-cols-3">
            <Stat
              label="Firiem celkom"
              value={pool.total ?? 0}
              hint={`${NUM.format(pool.touched_today ?? 0)} pribudlo za 24 h`}
            />
            <Stat
              label="S overeným webom"
              value={pool.with_website ?? 0}
              hint="dohľadáva sa na pozadí, víťazi tendrov prví"
            />
            <Stat
              label="S odvetvím"
              value={pool.with_nace ?? 0}
              hint="bez neho ich filter podľa odvetvia nenájde"
            />
          </div>
          <div className="mt-3 grid gap-3 sm:grid-cols-3">
            <Stat
              label="S dvomi a viac závierkami"
              value={pool.with_statements ?? 0}
              hint="pri týchto sa dá rast vôbec zmerať"
            />
            <Stat
              label="S mestom"
              value={pool.with_city ?? 0}
              hint="dopĺňa sa spätne, register ho posielal vždy"
            />
            <Stat
              label="Z výhier zákaziek"
              value={pool.from_awards ?? 0}
              hint="firmy, ktoré do fondu priniesol tender, nie register"
            />
          </div>

          {/* ── zákazky ── */}
          <h2 className="mt-10 text-[12px] font-medium uppercase tracking-wide text-faint">
            Verejné zákazky
          </h2>
          <div className="mt-3 grid gap-3 sm:grid-cols-3">
            <Stat
              label="Zákaziek celkom"
              value={awards.total ?? 0}
              hint={
                awards.newest ? `najnovšia ${awards.newest}` : "zatiaľ žiadna"
              }
            />
            <Stat
              label="Za posledný týždeň"
              value={awards.last_week ?? 0}
              tone="text-lime-strong"
              hint="toto je okno, na ktoré reagujú stráže"
            />
            <Stat
              label="Rôznych víťazov"
              value={awards.winners ?? 0}
              hint={`${NUM.format(awards.last_month ?? 0)} zákaziek za 30 dní`}
            />
          </div>

          {/* ── kontakty ── */}
          <h2 className="mt-10 text-[12px] font-medium uppercase tracking-wide text-faint">
            Kontakty
          </h2>
          <div className="mt-3 grid gap-3 sm:grid-cols-3">
            <Stat label="E-mailov" value={contacts.emails ?? 0} />
            <Stat label="Telefónov" value={contacts.phones ?? 0} />
            <Stat
              label="Mien štatutárov"
              value={contacts.people ?? 0}
              hint="z obchodného registra"
            />
          </div>

          {/* ── hodiny ── */}
          <h2 className="mt-10 text-[12px] font-medium uppercase tracking-wide text-faint">
            Automatické úlohy
          </h2>
          {stalled.length > 0 && (
            <p className="mt-3 rounded-xl border border-danger/40 bg-danger/10 px-4 py-3 text-[13.5px] text-danger">
              {stalled.length === 1
                ? "Jedna úloha nebežala"
                : "Niektoré úlohy nebežali"}{" "}
              výrazne dlhšie, než majú. Plánovač je pravdepodobne zastavený.
            </p>
          )}
          <ul className="mt-3 divide-y divide-edge/60 rounded-2xl border border-edge bg-surface">
            {jobs.map((j) => {
              const failed = j.last_status === "error";
              return (
                <li key={String(j.key)} className="px-5 py-3.5">
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <span className="flex items-center gap-2 text-[14px] text-ink">
                      <span
                        className={`inline-block h-1.5 w-1.5 rounded-full ${
                          failed
                            ? "bg-danger"
                            : j.last_status === "ok"
                              ? "bg-lime"
                              : "bg-faint"
                        }`}
                      />
                      {JOB_LABELS[String(j.key)] ?? String(j.key)}
                    </span>
                    <span className="text-[12.5px] text-faint">
                      {ago(
                        j.seconds_ago === null ? null : Number(j.seconds_ago),
                      )}
                      {" · ďalší beh "}
                      {until(
                        j.seconds_until_due === null
                          ? null
                          : Number(j.seconds_until_due),
                      )}
                    </span>
                  </div>
                  <p className="mt-1 text-[12.5px] text-faint">
                    {NUM.format(Number(j.runs ?? 0))} behov · každých{" "}
                    {Math.round(Number(j.interval_seconds) / 3600)} h
                    {j.last_duration_ms
                      ? ` · posledný trval ${Math.round(Number(j.last_duration_ms) / 1000)} s`
                      : ""}
                  </p>
                  {failed && j.last_error && (
                    <p className="mt-1 truncate text-[12px] text-danger">
                      {String(j.last_error)}
                    </p>
                  )}
                </li>
              );
            })}
          </ul>

          {/* ── vaša organizácia ── */}
          <h2 className="mt-10 text-[12px] font-medium uppercase tracking-wide text-faint">
            Vaša organizácia
          </h2>
          <div className="mt-3 grid gap-3 sm:grid-cols-4">
            <Stat label="Leadov" value={org.leads ?? 0} />
            <Stat
              label="So skóre"
              value={org.scored_leads ?? 0}
              hint="aspoň jeden signál"
            />
            <Stat label="Napísaných listov" value={org.drafts ?? 0} />
            <Stat
              label="Kreditov"
              value={org.credits ?? 0}
              tone={Number(org.credits ?? 0) < 100 ? "text-danger" : undefined}
              hint={`${NUM.format(org.active_watches ?? 0)} aktívnych stráží`}
            />
          </div>
        </div>
      </div>
    </>
  );
}

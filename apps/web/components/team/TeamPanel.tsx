import Link from "next/link";
import type { Member } from "@/lib/team";

/** The panel for the person paying for the week.
 *
 * No "use client" anywhere in here on purpose. The only interaction is the
 * window switcher, which is three links, and a server component can read a
 * clock without lying to hydration -- which matters, because half of what this
 * panel says is about time ("today", "two hours ago", "Saturday").
 *
 * Three questions, in the order they get asked: is anybody working right now,
 * what did the last fortnight look like, and did any of it turn into money.
 */

const DAY_NUM = new Intl.DateTimeFormat("sk-SK", {
  day: "numeric",
  timeZone: "Europe/Bratislava",
});
const WEEKDAY = new Intl.DateTimeFormat("sk-SK", {
  weekday: "narrow",
  timeZone: "Europe/Bratislava",
});
const CLOCK = new Intl.DateTimeFormat("sk-SK", {
  hour: "2-digit",
  minute: "2-digit",
  timeZone: "Europe/Bratislava",
});
const DATE = new Intl.DateTimeFormat("sk-SK", {
  day: "numeric",
  month: "numeric",
  timeZone: "Europe/Bratislava",
});

const pct = (part: number, whole: number) =>
  whole > 0 ? Math.round((part / whole) * 100) : 0;

/** Slovak counts in three, not two. Getting this wrong is the fastest way to
 * make a screen read as translated. */
function plural(n: number, one: string, few: string, many: string) {
  if (n === 1) return one;
  if (n >= 2 && n <= 4) return few;
  return many;
}

function isWeekend(iso: string) {
  const d = new Date(`${iso}T12:00:00Z`).getUTCDay();
  return d === 0 || d === 6;
}

/** How long ago somebody last settled a call, said the way a person would. */
function lastSeen(iso: string | null, today: string): string {
  if (!iso) return "zatiaľ nevolala";
  const then = new Date(iso);
  const mins = Math.floor((Date.now() - then.getTime()) / 60000);
  if (mins < 2) return "práve teraz";
  if (mins < 60) return `pred ${mins} min`;
  const day = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Europe/Bratislava",
  }).format(then);
  if (day === today) return `dnes ${CLOCK.format(then)}`;
  const days = Math.floor((Date.now() - then.getTime()) / 86_400_000);
  if (days <= 1) return `včera ${CLOCK.format(then)}`;
  return `${DATE.format(then)}`;
}

export function TeamPanel({
  members,
  days,
  windows,
}: {
  members: Member[];
  days: number;
  windows: number[];
}) {
  const today = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Europe/Bratislava",
  }).format(new Date());

  // The column headers come from the data rather than being generated again
  // here, so the grid can never drift out of step with the rows under it.
  const dates = members[0]?.days.map((d) => d.day) ?? [];

  const team = members.reduce(
    (acc, m) => ({
      calls: acc.calls + m.calls,
      interested: acc.interested + m.interested,
      won: acc.won + m.won,
      today: acc.today + (m.days.at(-1)?.calls ?? 0),
    }),
    { calls: 0, interested: 0, won: 0, today: 0 },
  );
  // Shading is scaled to the busiest single day anybody had, not to a made-up
  // ceiling: a full cell should mean "this is as good as it gets around here".
  const peak = Math.max(1, ...members.map((m) => m.best));

  return (
    <div className="scroll-y h-full">
      <div className="mx-auto w-full max-w-4xl px-6 py-8">
        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <h1 className="font-serif text-3xl tracking-tight text-ink">Tím</h1>
          <nav className="flex items-center gap-1" aria-label="Obdobie">
            {windows.map((w) => (
              <Link
                key={w}
                href={`/tim?dni=${w}`}
                aria-current={w === days ? "true" : undefined}
                className={`t rounded-full px-2.5 py-1 text-[12.5px] ${
                  w === days
                    ? "bg-ink font-medium text-bg"
                    : "text-muted hover:text-ink"
                }`}
              >
                {w} dní
              </Link>
            ))}
          </nav>
        </div>

        {members.length === 0 || team.calls === 0 ? (
          <Empty days={days} today={team.today} />
        ) : (
          <>
            {/* ── čo z toho vyšlo, za celý tím ── */}
            <section className="mt-6 grid grid-cols-3 gap-2" aria-label="Súhrn">
              <Tile
                value={team.calls}
                label={plural(team.calls, "hovor", "hovory", "hovorov")}
                sub={`${team.today} dnes`}
              />
              <Tile
                value={team.interested}
                label="so záujmom"
                sub={`${pct(team.interested, team.calls)} % z hovorov`}
                tone="text-lime-strong"
              />
              <Tile
                value={team.won}
                label={plural(team.won, "klient", "klienti", "klientov")}
                sub={
                  team.interested > 0
                    ? `${pct(team.won, team.interested)} % zo záujmu`
                    : "zatiaľ nič"
                }
                tone="text-lime-strong"
              />
            </section>

            {/* ── kalendár ── */}
            <section className="mt-8" aria-label="Denná aktivita">
              <h2 className="text-[11px] font-medium uppercase tracking-wide text-muted">
                Po dňoch
              </h2>
              <div className="mt-3 overflow-x-auto">
                <table className="w-full border-separate border-spacing-0">
                  <thead>
                    <tr>
                      <th className="sticky left-0 z-10 bg-bg pb-1.5 pr-3 text-left text-[11px] font-normal text-faint">
                        <span className="sr-only">Členka tímu</span>
                      </th>
                      {dates.map((d) => (
                        <th
                          key={d}
                          scope="col"
                          className={`pb-1.5 text-center text-[9.5px] font-normal leading-tight ${
                            d === today ? "text-ink" : "text-faint"
                          }`}
                        >
                          <span className="block">
                            {WEEKDAY.format(new Date(`${d}T12:00:00Z`))}
                          </span>
                          <span className="block tabular-nums">
                            {DAY_NUM.format(new Date(`${d}T12:00:00Z`))}
                          </span>
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {members.map((m) => (
                      <tr key={m.userId}>
                        <th
                          scope="row"
                          className="sticky left-0 z-10 bg-bg py-0.5 pr-3 text-left text-[12.5px] font-normal text-ink"
                        >
                          {m.username}
                        </th>
                        {m.days.map((d) => (
                          <td key={d.day} className="px-[1px] py-0.5">
                            <Cell
                              calls={d.calls}
                              won={d.won}
                              peak={peak}
                              weekend={isWeekend(d.day)}
                              isToday={d.day === today}
                              label={`${m.username}, ${DATE.format(new Date(`${d.day}T12:00:00Z`))}: ${d.calls} ${plural(d.calls, "hovor", "hovory", "hovorov")}${d.won > 0 ? `, ${d.won} klient` : ""}`}
                            />
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="mt-2.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-faint">
                <span className="flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-[3px] bg-surface-2" />{" "}
                  nič
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-[3px] bg-lime/30" />
                  <span className="h-2.5 w-2.5 rounded-[3px] bg-lime/60" />
                  <span className="h-2.5 w-2.5 rounded-[3px] bg-lime" /> viac
                  hovorov
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-[3px] bg-lime ring-1 ring-ink" />{" "}
                  klient
                </span>
                <span>tmavšie stĺpce sú víkendy</span>
              </p>
            </section>

            {/* ── po ľuďoch ── */}
            <section className="mt-9" aria-label="Podľa členky">
              <h2 className="text-[11px] font-medium uppercase tracking-wide text-muted">
                Kto koľko
              </h2>
              <div className="mt-3 divide-y divide-edge overflow-hidden rounded-2xl border border-edge">
                {members.map((m) => (
                  <Person key={m.userId} m={m} today={today} days={days} />
                ))}
              </div>
            </section>
          </>
        )}
      </div>
    </div>
  );
}

function Tile({
  value,
  label,
  sub,
  tone,
}: {
  value: number;
  label: string;
  sub: string;
  tone?: string;
}) {
  return (
    <div className="rounded-2xl border border-edge bg-surface/40 px-4 py-3">
      <p
        className={`text-[26px] leading-none tabular-nums ${tone ?? "text-ink"}`}
      >
        {value}
      </p>
      <p className="mt-1.5 text-[12.5px] text-muted">{label}</p>
      <p className="text-[11.5px] text-faint">{sub}</p>
    </div>
  );
}

/** One day for one person.
 *
 * Volume is the fill; a client is a ring around it. Two channels, because
 * they are two different pieces of news and a single colour scale would make
 * the day somebody rang forty times look better than the day somebody signed
 * one -- which is exactly backwards.
 */
function Cell({
  calls,
  won,
  peak,
  weekend,
  isToday,
  label,
}: {
  calls: number;
  won: number;
  peak: number;
  weekend: boolean;
  isToday: boolean;
  label: string;
}) {
  const share = calls / peak;
  const fill =
    calls === 0
      ? weekend
        ? "bg-surface/50"
        : "bg-surface-2"
      : share > 0.66
        ? "bg-lime"
        : share > 0.33
          ? "bg-lime/60"
          : "bg-lime/30";
  return (
    <span
      title={label}
      className={`block h-6 w-full min-w-[14px] rounded-[3px] ${fill} ${
        won > 0 ? "ring-1 ring-inset ring-ink" : ""
      } ${isToday ? "outline outline-1 outline-offset-1 outline-edge-2" : ""}`}
    >
      <span className="sr-only">{label}</span>
    </span>
  );
}

function Person({
  m,
  today,
  days,
}: {
  m: Member;
  today: string;
  days: number;
}) {
  const callsToday = m.days.at(-1)?.calls ?? 0;
  const worked = m.days.filter((d) => d.calls > 0).length;
  return (
    <div className="px-4 py-3.5">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <p className="text-[14px] text-ink">
          {m.username}
          {callsToday > 0 ? (
            <span className="ml-2 text-[11.5px] text-lime-strong">
              dnes {callsToday}
            </span>
          ) : (
            <span className="ml-2 text-[11.5px] text-faint">
              dnes zatiaľ nič
            </span>
          )}
        </p>
        <p className="text-[11.5px] text-faint">
          {lastSeen(m.lastCallAt, today)}
        </p>
      </div>

      {/* The funnel, spelled out. Percentages both times, because the raw
          counts alone cannot tell apart somebody who rings little and lands
          often from somebody who rings constantly and lands nothing. */}
      <p className="mt-1.5 text-[12.5px] text-muted">
        <span className="tabular-nums text-ink">{m.calls}</span>{" "}
        {plural(m.calls, "hovor", "hovory", "hovorov")}
        <span className="mx-1.5 text-faint" aria-hidden>
          →
        </span>
        <span className="tabular-nums text-ink">{m.interested}</span> so záujmom
        <span className="ml-1 text-faint">
          ({pct(m.interested, m.calls)} %)
        </span>
        <span className="mx-1.5 text-faint" aria-hidden>
          →
        </span>
        <span className="tabular-nums text-lime-strong">{m.won}</span>{" "}
        {plural(m.won, "klient", "klienti", "klientov")}
        {m.interested > 0 && (
          <span className="ml-1 text-faint">
            ({pct(m.won, m.interested)} %)
          </span>
        )}
      </p>

      <p className="mt-1 text-[11.5px] text-faint">
        odrobených {worked} z {days} {plural(days, "dňa", "dní", "dní")}
        {m.calls > 0 && (
          <>
            {" "}
            · priemer {(m.calls / Math.max(1, worked)).toFixed(1)} hovoru na deň
          </>
        )}
        {m.noAnswer > 0 && <> · {m.noAnswer} nezdvihlo</>}
      </p>
    </div>
  );
}

/** Nothing has been called yet.
 *
 * Says so plainly rather than drawing an empty grid. A calendar of grey
 * squares reads as a broken query, not as a quiet fortnight.
 */
function Empty({ days, today }: { days: number; today: number }) {
  return (
    <div className="mt-10 rounded-2xl border border-dashed border-edge px-6 py-12 text-center">
      <p className="text-[14px] text-ink">
        {today > 0
          ? "Dnes sa už volalo, ale za zvolené obdobie tu ešte nič nie je."
          : "Za posledných " + days + " dní nikto nevolal."}
      </p>
      <p className="mx-auto mt-2 max-w-sm text-[13px] leading-relaxed text-muted">
        Panel sa naplní sám, ako tím prechádza front na obrazovke Volať. Každý
        vybavený hovor sem pridá jeden štvorček.
      </p>
    </div>
  );
}

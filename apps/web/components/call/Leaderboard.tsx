"use client";

/** Who is where, this week.
 *
 * Ranked on clients, because that is what is being sold. Calls and interest
 * are shown but do not rank: a score you can raise by dialling faster measures
 * the wrong thing, and the person who rings sixty and lands none should not be
 * above the person who rings twelve and lands two.
 *
 * The weekly count leads and the all-time total is a quiet number beside it.
 * A lifetime ranking is one somebody falls behind in permanently, and Monday
 * should be a fresh start for both of them.
 */

import type { Score } from "@/app/actions";

const PLACE = ["🥇", "🥈", "🥉"];

export function Leaderboard({ scores, meId }: { scores: Score[]; meId: string }) {
  if (scores.length < 2) return null;

  return (
    <section className="mt-10">
      <p className="text-[11px] uppercase tracking-wide text-faint">
        Tento týždeň
      </p>
      <div className="mt-2 divide-y divide-edge overflow-hidden rounded-2xl border border-edge">
        {scores.map((s, i) => {
          const mine = s.user_id === meId;
          return (
            <div
              key={s.user_id}
              className={`flex items-center gap-3 px-4 py-3 ${
                mine ? "bg-surface" : ""
              }`}
            >
              <span className="w-6 shrink-0 text-center text-[14px]">
                {s.clients_week > 0 ? (PLACE[i] ?? i + 1) : "·"}
              </span>
              <span
                className={`min-w-0 flex-1 truncate text-[14px] ${
                  mine ? "font-semibold text-ink" : "text-muted"
                }`}
              >
                {s.username}
                {mine && <span className="ml-1.5 text-[11px] text-faint">ty</span>}
              </span>
              <span className="shrink-0 text-right">
                <span className="text-[16px] text-ink">{s.clients_week}</span>
                <span className="ml-1 text-[11px] text-faint">
                  {s.clients_week === 1 ? "klient" : "klientov"}
                </span>
              </span>
            </div>
          );
        })}
      </div>
      <p className="mt-2 px-1 text-[11.5px] text-faint">
        {scores
          .filter((s) => s.calls_week > 0 || s.streak > 0)
          .map(
            (s) =>
              `${s.username}: ${s.calls_week} hovorov${
                s.streak > 0 ? `, séria ${s.streak}` : ""
              }`,
          )
          .join(" · ") || "tento týždeň zatiaľ žiadne hovory"}
      </p>
    </section>
  );
}

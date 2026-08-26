/** Reading the team's calling activity, for the person paying for the week.
 *
 * A plain module rather than a server action, for the same reason lib/calls.ts
 * is one: everything exported from app/actions.ts carries "use server" and is
 * therefore an endpoint whose arguments are whatever the caller sends, so an
 * org id parameter is an org id the browser chooses. The RPC re-checks
 * ownership itself, but that is its guarantee to keep, not a reason to open a
 * second door to it.
 */

import type { supabaseServer } from "@/lib/supabase/server";

type Client = Awaited<ReturnType<typeof supabaseServer>>;

/** One member on one day. Zero-call days are present, because a day nobody
 * worked is the most informative cell in the grid. */
export type ActivityRow = {
  user_id: string;
  username: string;
  day: string;
  calls: number;
  no_answer: number;
  not_interested: number;
  interested: number;
  won: number;
  last_call_at: string | null;
};

/** What the panel actually draws: one entry per member, days in order. */
export type Member = {
  userId: string;
  username: string;
  days: { day: string; calls: number; interested: number; won: number }[];
  lastCallAt: string | null;
  calls: number;
  noAnswer: number;
  notInterested: number;
  interested: number;
  won: number;
  /** The busiest single day in the window, so the grid has something to scale
   * its shading against that is real rather than a guessed ceiling. */
  best: number;
};

export async function fetchTeamActivity(
  supabase: Client,
  orgId: string,
  days: number,
): Promise<Member[]> {
  const { data, error } = await supabase.rpc("team_activity", {
    p_org: orgId,
    p_days: days,
  });
  if (error) throw new Error(error.message);

  const byUser = new Map<string, Member>();
  for (const row of (data as ActivityRow[] | null) ?? []) {
    let m = byUser.get(row.user_id);
    if (!m) {
      m = {
        userId: row.user_id,
        username: row.username,
        days: [],
        lastCallAt: row.last_call_at,
        calls: 0,
        noAnswer: 0,
        notInterested: 0,
        interested: 0,
        won: 0,
        best: 0,
      };
      byUser.set(row.user_id, m);
    }
    m.days.push({
      day: row.day,
      calls: row.calls,
      interested: row.interested,
      won: row.won,
    });
    m.calls += row.calls;
    m.noAnswer += row.no_answer;
    m.notInterested += row.not_interested;
    m.interested += row.interested;
    m.won += row.won;
    if (row.calls > m.best) m.best = row.calls;
  }

  // Busiest first. Ranking the panel by calls is the opposite of what the
  // team's own leaderboard does on purpose, and it is right here: this view
  // exists to show effort and what came of it, and sorting by clients would
  // bury the person who worked hardest for nothing -- which is exactly the
  // person the manager needs to see.
  return [...byUser.values()].sort(
    (a, b) => b.calls - a.calls || a.username.localeCompare(b.username, "sk"),
  );
}

/** Reading the call queue, without the server-action wrapper.
 *
 * These are plain functions, not actions, and that distinction is the point.
 * Everything exported from app/actions.ts carries "use server", which makes it
 * an endpoint the browser can call with arguments of its choosing -- so an
 * action must resolve the caller's organisation itself and can never accept
 * one as a parameter. A server component has already read the membership row
 * and re-resolving it costs a round trip to Ireland per call; /volat paid that
 * three times over on a single load.
 *
 * So the queries live here, taking an org id that only server-side code can
 * supply, and the actions in app/actions.ts stay thin wrappers that resolve
 * the org from the session before calling in.
 */

import type { supabaseServer } from "@/lib/supabase/server";

type Client = Awaited<ReturnType<typeof supabaseServer>>;

export type CallCard = {
  company_id: string;
  name: string;
  municipality: string | null;
  website_url: string | null;
  phone: string | null;
  tech_weak: boolean | null;
  footer_year: string | null;
  https: boolean | null;
  nace_code: string | null;
  attempt_id: string;
};

export type CallCategory = { division: string; n: number };

export type Score = {
  user_id: string;
  username: string;
  clients_week: number;
  clients_total: number;
  calls_week: number;
  interested_week: number;
  streak: number;
};

/** The next company to ring, reserved for the caller.
 *
 * The picking and the reserving happen inside one SQL function on purpose:
 * between a select and an insert, two people can be handed the same company,
 * and a shared pool where both ring the same business on the same morning is
 * the specific embarrassment this design exists to avoid. See migration 0042.
 *
 * Because it reserves, it must never run anywhere speculative -- a prefetched
 * or preloaded render would take a company out of the pool for a visit that
 * never happened.
 */
export async function fetchNextCall(
  supabase: Client,
  orgId: string,
  division?: string | null,
): Promise<CallCard | null> {
  const { data, error } = await supabase.rpc("next_call", {
    p_org: orgId,
    p_division: division || null,
  });
  if (error) throw new Error(error.message);
  return (data as CallCard[] | null)?.[0] ?? null;
}

/** Divisions worth offering as a filter.
 *
 * Counted over the callable pool rather than the whole one, so a chip never
 * advertises a number that vanishes when pressed, and never offers a trade
 * with nobody left to ring.
 */
export async function fetchCallCategories(
  supabase: Client,
  orgId: string,
): Promise<CallCategory[]> {
  const { data, error } = await supabase.rpc("call_categories", {
    p_org: orgId,
  });
  if (error) throw new Error(error.message);
  return (data as CallCategory[] | null) ?? [];
}

/** Per-person counts for the whole team.
 *
 * Aggregates only. 0040 hides members' leads from each other and this must not
 * become the hole in it, so every field here is a count or a name -- seeing
 * that somebody won three this week says nothing about which companies.
 */
export async function fetchScoreboard(
  supabase: Client,
  orgId: string,
): Promise<Score[]> {
  const { data, error } = await supabase.rpc("scoreboard", { p_org: orgId });
  if (error) throw new Error(error.message);
  return (data as Score[] | null) ?? [];
}

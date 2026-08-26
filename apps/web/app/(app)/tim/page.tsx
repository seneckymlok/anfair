import { redirect } from "next/navigation";
import { requireOrg } from "@/lib/org";
import { supabaseServer } from "@/lib/supabase/server";
import { fetchTeamActivity } from "@/lib/team";
import { TeamPanel } from "@/components/team/TeamPanel";

export const dynamic = "force-dynamic";

const WINDOWS = [7, 14, 30];

/** Tím: how the week actually went, per person and per day.
 *
 * Owner only, and enforced twice -- here and inside team_activity itself. The
 * rail already hides the link, but hiding a link is not a permission.
 */
export default async function TeamPage({
  searchParams,
}: {
  searchParams: Promise<{ dni?: string }>;
}) {
  const supabase = await supabaseServer();
  const [{ orgId, role }, params] = await Promise.all([
    requireOrg(supabase),
    searchParams,
  ]);
  if (role !== "owner") redirect("/volat");

  const asked = Number(params.dni);
  const days = WINDOWS.includes(asked) ? asked : 14;
  const members = await fetchTeamActivity(supabase, orgId, days);

  return <TeamPanel members={members} days={days} windows={WINDOWS} />;
}

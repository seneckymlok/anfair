import { redirect } from "next/navigation";
import type { supabaseServer } from "@/lib/supabase/server";

type Client = Awaited<ReturnType<typeof supabaseServer>>;

/** Who is asking, and on behalf of which organisation.
 *
 * Every signed-in page needs this and every one of them wrote it out again --
 * the same getUser/organization_members pair, the same two redirects, six
 * times over. The shape is identical each time; only the extra organisation
 * columns differ, so those are a parameter.
 *
 * The two queries go together rather than in sequence: the membership row
 * authenticates from the same cookie as getUser() and does not need its
 * result. The redirect order is unchanged -- an unauthenticated caller reads
 * no membership under RLS anyway, and is sent to /login before that matters.
 */
export async function requireOrg<T = Record<string, never>>(
  supabase: Client,
  orgColumns?: string,
): Promise<{
  user: { id: string; email: string | null };
  orgId: string;
  role: string;
  org: T | null;
}> {
  const select = orgColumns
    ? `org_id, role, organizations(${orgColumns})`
    : "org_id, role";
  const [
    {
      data: { user },
    },
    { data: membership },
  ] = await Promise.all([
    supabase.auth.getUser(),
    supabase.from("organization_members").select(select).limit(1).maybeSingle(),
  ]);
  if (!user) redirect("/login");
  if (!membership) redirect("/onboarding");

  const row = membership as unknown as {
    org_id: string;
    role: string;
    organizations?: T | null;
  };
  return {
    user: { id: user.id, email: user.email ?? null },
    orgId: row.org_id,
    role: row.role,
    org: row.organizations ?? null,
  };
}

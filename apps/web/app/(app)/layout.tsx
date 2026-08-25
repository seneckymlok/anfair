import { redirect } from "next/navigation";
import { AppShell } from "@/components/AppShell";
import { signOut } from "@/app/actions";
import { supabaseServer } from "@/lib/supabase/server";

/** The frame every signed-in page shares.
 *
 * It used to be drawn by each page individually, which meant every navigation
 * re-asked the same three questions -- who is signed in, which organisation,
 * what is the balance -- before it could draw a rail that had not changed. Six
 * pages, six copies, and on a force-dynamic route none of it was cached.
 *
 * As a layout it is fetched once. Next keeps a shared layout mounted across
 * navigations between the routes under it, so moving from Volať to Knižnica no
 * longer re-renders the rail at all: only the segment that actually changed is
 * fetched, and loading.tsx fills it while that happens. The rail stays put and
 * the page stops going blank.
 *
 * The balance is the one thing here that changes during a session, and a
 * mounted layout would happily show yesterday's number. The actions that spend
 * credits revalidate this layout by path so the pill follows the wallet.
 */
export default async function AppLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const supabase = await supabaseServer();
  // The membership row authenticates from the same cookie as getUser(), so
  // neither waits on the other.
  const [
    {
      data: { user },
    },
    { data: membership },
  ] = await Promise.all([
    supabase.auth.getUser(),
    supabase
      .from("organization_members")
      .select("org_id, role, organizations(name)")
      .limit(1)
      .maybeSingle(),
  ]);
  if (!user) redirect("/login");
  if (!membership) redirect("/onboarding");

  const { data: wallet } = await supabase
    .from("internal_wallets")
    .select("balance_credits")
    .eq("org_id", membership.org_id)
    .maybeSingle();

  const org = membership.organizations as unknown as {
    name: string | null;
  } | null;

  return (
    <AppShell
      orgName={org?.name ?? "Vaša organizácia"}
      balance={wallet?.balance_credits ?? 0}
      userEmail={user.email ?? ""}
      isOwner={membership.role === "owner"}
      signOut={signOut}
    >
      {children}
    </AppShell>
  );
}

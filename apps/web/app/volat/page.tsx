import { redirect } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { CallQueue } from "@/components/call/CallQueue";
import { callCategories, scoreboard, signOut } from "@/app/actions";
import { ScoreStrip } from "@/components/call/ScoreStrip";
import { supabaseServer } from "@/lib/supabase/server";

export const dynamic = "force-dynamic";

export default async function CallPage() {
  const supabase = await supabaseServer();
  const [
    {
      data: { user },
    },
    { data: membership },
  ] = await Promise.all([
    supabase.auth.getUser(),
    supabase
      .from("organization_members")
      .select("org_id, role, organizations(name, weekly_client_target)")
      .limit(1)
      .maybeSingle(),
  ]);
  if (!user) redirect("/login");
  if (!membership) redirect("/onboarding");

  const org = membership.organizations as unknown as {
    name: string | null;
    weekly_client_target: number | null;
  } | null;

  // Calls this person settled today: the only number on this screen, because
  // a queue is easier to work when you can see it moving.
  const since = new Date();
  since.setHours(0, 0, 0, 0);
  const [{ count: doneToday }, { data: wallet }, categories, scores] =
    await Promise.all([
    supabase
      .from("call_attempts")
      .select("id", { count: "exact", head: true })
      .eq("actor_user_id", user.id)
      .gte("settled_at", since.toISOString()),
    supabase
      .from("internal_wallets")
      .select("balance_credits")
      .eq("org_id", membership.org_id)
      .maybeSingle(),
    // Alongside the rest: the chips are part of the first paint, and fetching
    // them after would make the filter appear a beat late on every load.
    callCategories(),
    scoreboard(),
  ]);

  return (
    <AppShell
      orgName={org?.name ?? "Vaša organizácia"}
      balance={wallet?.balance_credits ?? 0}
      userEmail={user.email ?? ""}
      isOwner={membership.role === "owner"}
      signOut={signOut}
    >
      {/* AppShell's <main> is overflow-hidden so master-detail pages can
          scroll their panes independently; an ordinary flowing page has to
          bring its own scroll container or it is simply clipped at the fold.
          Same wrapper /app and /stav use. */}
      <div className="scroll-y h-full">
        <div className="mx-auto max-w-lg px-6 py-10">
        <h1 className="text-center font-serif text-[30px] tracking-tight">
          Volať
        </h1>
        <p className="mx-auto mt-2 max-w-xs text-center text-[13.5px] leading-relaxed text-muted">
          Jedna firma naraz. Zavolaj a povedz, ako to dopadlo.
        </p>
        <div className="mt-8">
          <ScoreStrip
            me={scores.find((s) => s.user_id === user.id) ?? null}
            target={org?.weekly_client_target ?? 3}
            orgId={membership.org_id}
          />
          <CallQueue done={doneToday ?? 0} categories={categories} />
        </div>
        </div>
      </div>
    </AppShell>
  );
}

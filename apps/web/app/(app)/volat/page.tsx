import { CallQueue } from "@/components/call/CallQueue";
import {
  fetchCallCategories,
  fetchNextCall,
  fetchScoreboard,
} from "@/lib/calls";
import { ScoreStrip } from "@/components/call/ScoreStrip";
import { requireOrg } from "@/lib/org";
import { supabaseServer } from "@/lib/supabase/server";

export const dynamic = "force-dynamic";

export default async function CallPage() {
  const supabase = await supabaseServer();
  const { user, orgId, org } = await requireOrg<{
    weekly_client_target: number | null;
  }>(supabase, "weekly_client_target");

  // Calls this person settled today: the only number on this screen, because
  // a queue is easier to work when you can see it moving.
  const since = new Date();
  since.setHours(0, 0, 0, 0);
  // The first card is pulled here rather than by the queue on mount. It used
  // to be fetched client-side after hydration, which put four serial waits
  // between the click and the phone number: render the page, ship the HTML,
  // hydrate, then ask for a company -- and that last ask re-authenticated and
  // re-read the membership before it got to the RPC. Handing the queue its
  // first card means the page arrives with a company already on it.
  //
  // next_call reserves the company it hands out, so this must stay off any
  // prefetch path: a hover that speculatively rendered this page would take a
  // company out of the pool for a visit that never happened.
  const [{ count: doneToday }, categories, scores, firstCard] =
    await Promise.all([
      supabase
        .from("call_attempts")
        .select("id", { count: "exact", head: true })
        .eq("actor_user_id", user.id)
        .gte("settled_at", since.toISOString()),
      fetchCallCategories(supabase, orgId),
      fetchScoreboard(supabase, orgId),
      fetchNextCall(supabase, orgId, null),
    ]);

  return (
    /* The layout's <main> is overflow-hidden so master-detail pages can scroll
       their panes independently; an ordinary flowing page has to bring its own
       scroll container or it is simply clipped at the fold. */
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
            orgId={orgId}
          />
          <CallQueue
            done={doneToday ?? 0}
            categories={categories}
            firstCard={firstCard}
          />
        </div>
      </div>
    </div>
  );
}

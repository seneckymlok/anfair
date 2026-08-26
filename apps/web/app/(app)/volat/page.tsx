import { CallQueue } from "@/components/call/CallQueue";
import { fetchCallCategories, fetchNextCall } from "@/lib/calls";
import { requireOrg } from "@/lib/org";
import { supabaseServer } from "@/lib/supabase/server";

export const dynamic = "force-dynamic";

export default async function CallPage() {
  const supabase = await supabaseServer();
  const { user, orgId } = await requireOrg(supabase);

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
  const [{ count: doneToday }, categories, firstCard] = await Promise.all([
    supabase
      .from("call_attempts")
      .select("id", { count: "exact", head: true })
      .eq("actor_user_id", user.id)
      .gte("settled_at", since.toISOString()),
    fetchCallCategories(supabase, orgId),
    fetchNextCall(supabase, orgId, null),
  ]);

  return (
    /* The layout's <main> is overflow-hidden so master-detail pages can scroll
       their panes independently; an ordinary flowing page has to bring its own
       scroll container or it is simply clipped at the fold. */
    <div className="scroll-y h-full">
      <div className="mx-auto max-w-lg px-6 py-10">
        {/* The subtitle and the score strip are gone. Both were addressed to
            somebody opening this screen for the first time, and it is opened
            forty times an hour by people who know exactly what it is -- so
            every hand-out pushed the company and its phone number further down
            to re-explain the page and re-state a weekly total that had not
            moved. Where the team stands is on Moje, which is the screen for
            standing back and looking. This one is for the next call. */}
        <h1 className="text-center font-serif text-[30px] tracking-tight">
          Volať
        </h1>
        <div className="mt-7">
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

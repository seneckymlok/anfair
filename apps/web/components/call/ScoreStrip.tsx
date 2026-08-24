"use client";

/** Name, streak, and the week's progress. One line, above everything.
 *
 * The streak counts days with a settled call, not days with a client.
 * Clients do not arrive daily; a streak that breaks every Tuesday stops
 * meaning anything by Wednesday. Showing up is the part somebody controls.
 *
 * It also listens for somebody else's win and says so. That is the whole
 * competitive mechanism -- not a notification centre, one line that changes.
 */

import { useEffect, useState } from "react";
import { supabaseBrowser } from "@/lib/supabase/client";
import type { Score } from "@/app/actions";

export function ScoreStrip({
  me,
  target,
  orgId,
}: {
  me: Score | null;
  target: number;
  orgId: string;
}) {
  const [cheer, setCheer] = useState<string | null>(null);

  useEffect(() => {
    // A win by anybody in the organisation. lead_events is append-only and
    // carries no company detail, so listening to it leaks nothing that the
    // scoreboard does not already show.
    const supabase = supabaseBrowser();
    const channel = supabase
      .channel("wins")
      .on(
        "postgres_changes",
        {
          event: "INSERT",
          schema: "public",
          table: "lead_events",
          filter: `org_id=eq.${orgId}`,
        },
        (payload) => {
          const row = payload.new as { to_status?: string; actor_user_id?: string };
          if (row.to_status !== "won") return;
          if (row.actor_user_id === me?.user_id) return; // your own party
          setCheer("Niekto z tímu práve získal klienta 🎉");
          setTimeout(() => setCheer(null), 8000);
        },
      )
      .subscribe();
    return () => {
      void supabase.removeChannel(channel);
    };
  }, [orgId, me?.user_id]);

  if (!me) return null;
  const pct = target > 0 ? Math.min(100, (me.clients_week / target) * 100) : 0;

  return (
    <div className="mb-6">
      <div className="flex flex-wrap items-center justify-center gap-x-4 gap-y-1 text-[12.5px]">
        <span className="text-ink">{me.username}</span>
        {me.streak > 0 && (
          <span className="text-faint">
            🔥 {me.streak} {me.streak === 1 ? "deň" : me.streak < 5 ? "dni" : "dní"} v rade
          </span>
        )}
        <span className="text-faint">
          tento týždeň:{" "}
          <span className="text-ink">
            {me.clients_week}/{target}
          </span>{" "}
          {me.clients_week === 1 ? "klient" : "klientov"}
        </span>
      </div>

      <div className="mx-auto mt-2 h-1 w-40 overflow-hidden rounded-full bg-surface">
        <div
          className="h-full rounded-full bg-ink transition-[width] duration-500"
          style={{ width: `${pct}%` }}
        />
      </div>

      {cheer && (
        <p className="rise mt-3 text-center text-[13px] text-ink">{cheer}</p>
      )}
    </div>
  );
}

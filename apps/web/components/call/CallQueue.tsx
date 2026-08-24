"use client";

/** The queue around the card: fetch one, answer it, fetch the next.
 *
 * Client-side on purpose. Every answer would otherwise re-run a server
 * component and the whole page with it, which is what made clicking a company
 * in the book feel like loading a page (see bef99587). Here it would be worse:
 * this screen is used forty times an hour.
 */

import { useCallback, useEffect, useState } from "react";
import { nextCall, type CallCard as Card } from "@/app/actions";
import { CallCard } from "@/components/call/CallCard";

export function CallQueue({ done }: { done: number }) {
  const [card, setCard] = useState<Card | null>(null);
  const [loading, setLoading] = useState(true);
  const [today, setToday] = useState(done);
  const [failed, setFailed] = useState(false);

  const pull = useCallback(async () => {
    setLoading(true);
    setFailed(false);
    try {
      setCard(await nextCall());
    } catch {
      setFailed(true);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void pull();
  }, [pull]);

  if (loading) {
    return <p className="py-20 text-center text-[14px] text-faint">…</p>;
  }

  if (failed) {
    return (
      <div className="py-20 text-center">
        <p className="text-[14px] text-danger">Nepodarilo sa načítať firmu.</p>
        <button
          onClick={() => void pull()}
          className="t mt-3 rounded-full border border-edge px-4 py-2 text-[13px] hover:border-edge-2"
        >
          Skúsiť znova
        </button>
      </div>
    );
  }

  if (!card) {
    return (
      <div className="py-20 text-center">
        <p className="font-serif text-[22px]">Zatiaľ nikto ďalší.</p>
        <p className="mx-auto mt-2 max-w-xs text-[13.5px] leading-relaxed text-faint">
          Anfair dohľadáva ďalšie čísla na pozadí — skús to o chvíľu.
        </p>
      </div>
    );
  }

  return (
    <>
      <p className="mb-5 text-center text-[12.5px] text-faint">
        dnes vybavené: <span className="text-ink">{today}</span>
      </p>
      <CallCard
        card={card}
        onDone={() => {
          setToday((n) => n + 1);
          void pull();
        }}
      />
    </>
  );
}

"use client";

/** The queue around the card: fetch one, answer it, fetch the next.
 *
 * Client-side on purpose. Every answer would otherwise re-run a server
 * component and the whole page with it, which is what made clicking a company
 * in the book feel like loading a page (see bef99587). Here it would be worse:
 * this screen is used forty times an hour.
 *
 * The *first* card is the exception, and it comes from the page. Fetching it
 * on mount put four serial waits between clicking Volať and seeing a phone
 * number -- render, ship, hydrate, then ask -- and the asking re-authenticated
 * and re-read the membership before it reached the query. Every card after it
 * is still pulled from here, because by then the screen is already up.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { nextCall, type CallCard as Card, type CallCategory } from "@/app/actions";
import { CallCard } from "@/components/call/CallCard";
import { CategoryFilter } from "@/components/call/CategoryFilter";

export function CallQueue({
  done,
  categories,
  firstCard,
}: {
  done: number;
  categories: CallCategory[];
  /** The company the page already reserved, so the queue opens with one in
   * hand. Null means the pool had nothing to give, which is a real answer and
   * not a loading state. */
  firstCard: Card | null;
}) {
  const [card, setCard] = useState<Card | null>(firstCard);
  const [loading, setLoading] = useState(false);
  const [today, setToday] = useState(done);
  const [failed, setFailed] = useState(false);
  // The chosen trade survives every hand-out until it is changed: picking it
  // again after each call would be the choosing this screen exists to remove.
  const [division, setDivision] = useState<string | null>(null);

  const pull = useCallback(async (pick: string | null) => {
    setLoading(true);
    setFailed(false);
    try {
      setCard(await nextCall(pick));
    } catch {
      setFailed(true);
    } finally {
      setLoading(false);
    }
  }, []);

  // The page supplied the card for the default (unfiltered) queue, so the
  // first pass has nothing to do. Anything after that -- a chosen trade, a
  // settled call -- pulls as before.
  const served = useRef(false);
  useEffect(() => {
    if (!served.current) {
      served.current = true;
      if (division === null) return;
    }
    void pull(division);
  }, [pull, division]);

  const filter = (
    <CategoryFilter
      categories={categories}
      active={division}
      onPick={setDivision}
      disabled={loading}
    />
  );

  if (loading) {
    return (
      <>
        {filter}
        <p className="py-20 text-center text-[14px] text-faint">…</p>
      </>
    );
  }

  if (failed) {
    return (
      <div className="py-20 text-center">
        {filter}
        <p className="text-[14px] text-danger">Nepodarilo sa načítať firmu.</p>
        <button
          onClick={() => void pull(division)}
          className="t mt-3 rounded-full border border-edge px-4 py-2 text-[13px] hover:border-edge-2"
        >
          Skúsiť znova
        </button>
      </div>
    );
  }

  if (!card) {
    return (
      <>
        {filter}
        <div className="py-16 text-center">
          <p className="font-serif text-[22px]">
            {division ? "V tejto kategórii nikto ďalší." : "Zatiaľ nikto ďalší."}
          </p>
          <p className="mx-auto mt-2 max-w-xs text-[13.5px] leading-relaxed text-faint">
            {division
              ? "Skús inú kategóriu alebo prepni na Všetky."
              : "Anfair dohľadáva ďalšie čísla na pozadí — skús to o chvíľu."}
          </p>
        </div>
      </>
    );
  }

  return (
    <>
      {filter}
      <p className="mb-5 text-center text-[12.5px] text-faint">
        dnes vybavené: <span className="text-ink">{today}</span>
      </p>
      <CallCard
        // Without this, React reuses the same CallCard instance across
        // hand-outs -- same component, same position in the tree -- so its
        // local state (the note field, an opened dossier, and now AI
        // bullets) survived into the next company until touched by hand.
        // attempt_id is unique per hand-out, so a fresh company always means
        // a fresh mount and a clean card.
        key={card.attempt_id}
        card={card}
        onDone={() => {
          setToday((n) => n + 1);
          void pull(division);
        }}
      />
    </>
  );
}

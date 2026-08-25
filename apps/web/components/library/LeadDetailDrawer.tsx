"use client";

/** LeadDetail, away from Knižnica's master-detail layout.
 *
 * LeadDetail already does everything a note needs -- a pinned note, a
 * timestamped history, the full dossier -- and was built once and proven on
 * Knižnica. Rebuilding a second, smaller note editor for Moje would mean two
 * places that can drift, and a person switching between them relearning which
 * one has what. This wraps the same component in an overlay instead, so
 * "richer notes on Moje" costs a container, not new note-taking logic.
 *
 * LeadDetail expects to sit inside a flex row as the `flex-1` sibling of a
 * list; here it is the only child, so the drawer supplies that flex context
 * itself rather than LeadDetail needing two layout modes.
 */

import { useEffect } from "react";
import { IconClose } from "@/components/icons";
import { LeadDetail } from "@/components/library/LeadDetail";
import type { LibraryLead } from "@/components/library/Library";

export function LeadDetailDrawer({
  lead,
  currentUserId,
  onClose,
}: {
  lead: LibraryLead;
  currentUserId: string;
  onClose: () => void;
}) {
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    document.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [onClose]);

  return (
    <div className="fixed inset-0 z-40 flex justify-end">
      <button
        aria-label="Zavrieť"
        onClick={onClose}
        className="absolute inset-0 bg-black/60 backdrop-blur-[1px]"
      />
      <div className="rise relative flex h-full w-full max-w-2xl flex-col border-l border-edge bg-bg shadow-[0_0_60px_-12px_rgba(0,0,0,0.9)]">
        <div className="flex shrink-0 items-center justify-end border-b border-edge px-4 py-2.5">
          <button
            onClick={onClose}
            aria-label="Zavrieť"
            className="t flex h-8 w-8 items-center justify-center rounded-full text-faint hover:bg-surface hover:text-ink"
          >
            <IconClose className="h-4 w-4" />
          </button>
        </div>
        <div className="flex min-h-0 flex-1">
          <LeadDetail
            lead={lead}
            currentUserId={currentUserId}
            onClose={onClose}
          />
        </div>
      </div>
    </div>
  );
}

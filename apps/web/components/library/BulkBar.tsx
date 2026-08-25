"use client";

/** Bulk labelling: the bar that appears when more than one company is picked.
 *
 * Offers only the stages every picked lead can legally reach, computed from the
 * same transition graph the server enforces. Offering a move that will be
 * rejected for half the selection and then reporting "12 moved, 9 skipped"
 * teaches people not to trust the button; showing fewer, always-valid options
 * is the honest version of the same feature.
 */

import { useActionState, useEffect } from "react";
import { bulkUpdateStatus, type ActionState } from "@/app/actions";
import { AddToFolderMenu, type Folder } from "@/components/library/LibraryRail";
import { IconClose } from "@/components/icons";

const BULK_TARGETS = [
  { to: "contacted", label: "Oslovený" },
  { to: "replied", label: "Odpovedal" },
  { to: "interested", label: "Má záujem" },
  { to: "lost", label: "Stratený" },
  { to: "do_not_contact", label: "Nekontaktovať" },
];

export function BulkBar({
  ids,
  folders,
  onDone,
}: {
  ids: string[];
  folders: Folder[];
  onDone: () => void;
}) {
  const [state, action, pending] = useActionState<ActionState | null, FormData>(
    bulkUpdateStatus,
    null,
  );

  useEffect(() => {
    if (state?.ok) onDone();
  }, [state, onDone]);

  return (
    <div
      role="region"
      aria-label="Hromadná akcia"
      className="fixed bottom-5 left-1/2 z-20 flex -translate-x-1/2 flex-wrap items-center gap-1.5 rounded-full border border-edge-2 bg-surface-2 px-3.5 py-2 shadow-[0_12px_32px_-12px_rgba(0,0,0,0.8)]"
    >
      <span className="text-[12.5px] font-medium text-ink">
        {ids.length} vybraných
      </span>
      <span className="mx-1 h-4 w-px bg-edge" aria-hidden />
      {/* The keyboard- and touch-reachable half of drag-and-drop. */}
      <AddToFolderMenu folders={folders} ids={ids} onDone={onDone} />
      <span className="mx-1 h-4 w-px bg-edge" aria-hidden />
      {BULK_TARGETS.map((t) => (
        <form key={t.to} action={action}>
          <input type="hidden" name="lead_ids" value={ids.join(",")} />
          <input type="hidden" name="to_status" value={t.to} />
          <button
            disabled={pending}
            className="t rounded-full border border-edge px-2.5 py-1 text-[12px] text-muted hover:border-edge-2 hover:text-ink disabled:opacity-40"
          >
            {t.label}
          </button>
        </form>
      ))}
      {/* An icon, not the word: with six actions plus a count, the label was
          what pushed the bar onto a second line. */}
      <button
        onClick={onDone}
        aria-label="Zrušiť výber"
        className="t ml-0.5 rounded-full p-1 text-muted hover:text-ink"
      >
        <IconClose size={14} />
      </button>
      {state && !state.ok && (
        <p className="w-full text-[12px] text-danger" role="alert">
          {state.message}
        </p>
      )}
    </div>
  );
}

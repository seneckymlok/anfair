"use client";

/** Priečinky: the grouping the engine cannot make for you.
 *
 * Rows are drop targets as well as filters, because "put these eight
 * somewhere" is a physical thought and dragging is how people express it. The
 * same operation is available without dragging — select and use the bulk bar —
 * since drag-and-drop is unusable by keyboard and awkward on a touch screen,
 * and a feature only reachable by mouse is a feature half the time.
 */

import { useActionState, useEffect, useRef, useState } from "react";
import {
  addLeadsToFolder,
  createFolder,
  deleteFolder,
  removeLeadsFromFolder,
  type ActionState,
} from "@/app/actions";
import { IconCaret, IconClose, IconPlus } from "@/components/icons";

export type Folder = { id: string; name: string; count: number };

/** What an expanded folder shows. Enough to recognise a company and open it —
 * anything more and the rail becomes a second list competing with the real one. */
export type FolderEntry = {
  id: string;
  name: string;
  score: number;
  flagged: boolean;
};

export function FolderRail({
  folders,
  activeId,
  entriesFor,
  selectedLeadId,
  onPick,
  onSelectLead,
  onDropLeads,
}: {
  folders: Folder[];
  activeId: string | null;
  /** Members of one folder, resolved lazily so collapsed folders cost nothing. */
  entriesFor: (folderId: string) => FolderEntry[];
  selectedLeadId: string | null;
  onPick: (id: string | null) => void;
  onSelectLead: (leadId: string) => void;
  onDropLeads: (folderId: string, leadIds: string[]) => void;
}) {
  // Expansion is independent of filtering on purpose: looking inside a folder
  // and narrowing the whole list to it are two different intentions, and
  // conflating them means you cannot peek without losing your place.
  const [expanded, setExpanded] = useState<Set<string>>(new Set());

  function toggleExpanded(id: string) {
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  const [adding, setAdding] = useState(false);
  const [name, setName] = useState("");
  const [dropTarget, setDropTarget] = useState<string | null>(null);
  const [createState, createAction, creating] = useActionState<
    ActionState | null,
    FormData
  >(createFolder, null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (adding) inputRef.current?.focus();
  }, [adding]);
  useEffect(() => {
    if (createState?.ok) {
      setName("");
      setAdding(false);
    }
  }, [createState]);

  return (
    <div className="border-b border-edge px-2 py-2">
      <div className="flex items-center justify-between px-1.5 pb-1">
        <span className="text-[11px] font-medium uppercase tracking-wide text-muted">
          Priečinky
        </span>
        <button
          onClick={() => setAdding(!adding)}
          aria-label="Nový priečinok"
          aria-expanded={adding}
          className="t rounded p-0.5 text-muted hover:text-ink"
        >
          <IconPlus size={14} />
        </button>
      </div>

      {adding && (
        <form action={createAction} className="mb-1 px-1">
          <input
            ref={inputRef}
            name="name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Escape") {
                setAdding(false);
                setName("");
              }
            }}
            placeholder="Názov priečinka"
            maxLength={60}
            className="w-full rounded-md border border-edge bg-surface px-2 py-1 text-[12.5px] text-ink outline-none placeholder:text-muted focus:border-edge-2"
          />
          <button type="submit" disabled={creating || !name.trim()} className="sr-only">
            Vytvoriť
          </button>
        </form>
      )}
      {createState && !createState.ok && (
        <p className="px-1.5 pb-1 text-[11.5px] text-danger" role="alert">
          {createState.message}
        </p>
      )}

      {folders.length === 0 && !adding ? (
        <p className="px-1.5 py-1 text-[12px] leading-snug text-muted">
          Zoskupte firmy podľa seba — pretiahnutím zo zoznamu alebo hromadným
          výberom.
        </p>
      ) : (
        <ul>
          {folders.map((f) => (
            <li key={f.id}>
              <div
                onDragOver={(e) => {
                  e.preventDefault();
                  setDropTarget(f.id);
                }}
                onDragLeave={() => setDropTarget((t) => (t === f.id ? null : t))}
                onDrop={(e) => {
                  e.preventDefault();
                  setDropTarget(null);
                  const raw = e.dataTransfer.getData("text/anfair-leads");
                  if (raw) {
                    onDropLeads(f.id, raw.split(","));
                    // Open it: the point of dropping is to see it land.
                    setExpanded((prev) => new Set(prev).add(f.id));
                  }
                }}
                className={`group flex items-center gap-0.5 rounded-md ${
                  dropTarget === f.id
                    ? "bg-lime/15 ring-1 ring-inset ring-lime/50"
                    : activeId === f.id
                      ? "bg-surface-2"
                      : "hover:bg-surface"
                }`}
              >
                <button
                  onClick={() => toggleExpanded(f.id)}
                  aria-expanded={expanded.has(f.id)}
                  aria-label={
                    expanded.has(f.id)
                      ? `Zbaliť ${f.name}`
                      : `Rozbaliť ${f.name}`
                  }
                  disabled={f.count === 0}
                  className="t shrink-0 rounded p-0.5 text-muted hover:text-ink disabled:opacity-30"
                >
                  <IconCaret
                    size={13}
                    className={`transition-transform ${expanded.has(f.id) ? "rotate-90" : ""}`}
                  />
                </button>
                <button
                  onClick={() => onPick(activeId === f.id ? null : f.id)}
                  aria-pressed={activeId === f.id}
                  className="min-w-0 flex-1 py-1 pr-1 text-left"
                >
                  <span className="flex items-baseline gap-2">
                    <span
                      className={`min-w-0 flex-1 truncate text-[12.5px] ${
                        activeId === f.id ? "text-ink" : "text-muted"
                      }`}
                    >
                      {f.name}
                    </span>
                    <span className="shrink-0 tabular-nums text-[11.5px] text-muted">
                      {f.count}
                    </span>
                  </span>
                </button>
                <DeleteFolder id={f.id} name={f.name} />
              </div>

              {expanded.has(f.id) && (
                <ul className="mb-1 ml-3 border-l border-edge pl-1">
                  {entriesFor(f.id).map((entry) => (
                    <li key={entry.id} className="group/row flex items-center">
                      <button
                        onClick={() => onSelectLead(entry.id)}
                        aria-current={entry.id === selectedLeadId ? "true" : undefined}
                        className={`t min-w-0 flex-1 rounded-md px-1.5 py-0.5 text-left ${
                          entry.id === selectedLeadId
                            ? "bg-surface-2"
                            : "hover:bg-surface"
                        }`}
                      >
                        <span className="flex items-baseline gap-1.5">
                          <span
                            className={`min-w-0 flex-1 truncate text-[12px] ${
                              entry.id === selectedLeadId ? "text-ink" : "text-muted"
                            }`}
                          >
                            {entry.name}
                          </span>
                          <span
                            className={`shrink-0 tabular-nums text-[11px] ${
                              entry.flagged ? "text-lime-strong" : "text-muted"
                            }`}
                          >
                            {entry.score}
                          </span>
                        </span>
                      </button>
                      <RemoveFromFolder
                        folderId={f.id}
                        leadId={entry.id}
                        name={entry.name}
                      />
                    </li>
                  ))}
                </ul>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function DeleteFolder({ id, name }: { id: string; name: string }) {
  const [, action, pending] = useActionState<ActionState | null, FormData>(
    deleteFolder,
    null,
  );
  return (
    <form
      action={action}
      onSubmit={(e) => {
        // Confirmed because it is destructive and one click from a filter.
        if (!confirm(`Zmazať priečinok „${name}"? Firmy v ňom zostanú.`))
          e.preventDefault();
      }}
    >
      <input type="hidden" name="folder_id" value={id} />
      <button
        disabled={pending}
        aria-label={`Zmazať priečinok ${name}`}
        className="t mr-1 rounded p-0.5 text-muted opacity-0 hover:text-danger focus-visible:opacity-100 group-hover:opacity-100"
      >
        <IconClose size={12} />
      </button>
    </form>
  );
}

/** Removing one company from one folder. Lives on the expanded row because
 * that is the only place the membership is visible — offering it anywhere else
 * would mean guessing which folder was meant. */
function RemoveFromFolder({
  folderId,
  leadId,
  name,
}: {
  folderId: string;
  leadId: string;
  name: string;
}) {
  const [, action, pending] = useActionState<ActionState | null, FormData>(
    removeLeadsFromFolder,
    null,
  );
  return (
    <form action={action}>
      <input type="hidden" name="folder_id" value={folderId} />
      <input type="hidden" name="lead_ids" value={leadId} />
      <button
        disabled={pending}
        aria-label={`Odobrať ${name} z priečinka`}
        className="t mr-0.5 rounded p-0.5 text-muted opacity-0 hover:text-danger focus-visible:opacity-100 group-hover/row:opacity-100"
      >
        <IconClose size={11} />
      </button>
    </form>
  );
}

/** The bulk-bar half of the same operation, for keyboard and touch. */
export function AddToFolderMenu({
  folders,
  ids,
  onDone,
}: {
  folders: Folder[];
  ids: string[];
  onDone: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [state, action, pending] = useActionState<ActionState | null, FormData>(
    addLeadsToFolder,
    null,
  );
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (state?.ok) {
      setOpen(false);
      onDone();
    }
  }, [state, onDone]);
  useEffect(() => {
    if (!open) return;
    function onDown(e: MouseEvent) {
      if (!ref.current?.contains(e.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", onDown);
    return () => document.removeEventListener("mousedown", onDown);
  }, [open]);

  if (folders.length === 0) return null;

  return (
    <div className="relative" ref={ref}>
      <button
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        aria-haspopup="menu"
        className="t rounded-full border border-edge px-2.5 py-1 text-[12px] text-muted hover:border-edge-2 hover:text-ink"
      >
        Do priečinka
      </button>
      {open && (
        <div
          role="menu"
          className="absolute bottom-full left-0 mb-1.5 max-h-56 w-48 overflow-y-auto rounded-xl border border-edge-2 bg-surface-2 py-1 shadow-[0_16px_40px_-12px_rgba(0,0,0,0.85)]"
        >
          {folders.map((f) => (
            <form key={f.id} action={action}>
              <input type="hidden" name="folder_id" value={f.id} />
              <input type="hidden" name="lead_ids" value={ids.join(",")} />
              <button
                role="menuitem"
                disabled={pending}
                className="t block w-full truncate px-3 py-1.5 text-left text-[13px] text-ink hover:bg-surface disabled:opacity-40"
              >
                {f.name}
              </button>
            </form>
          ))}
        </div>
      )}
    </div>
  );
}

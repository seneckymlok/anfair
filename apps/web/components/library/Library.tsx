"use client";

/** The library shell: what you are looking at, and what you are looking for.
 *
 * Master–detail rather than one long list, because the two questions are
 * different. The list answers "which company", and has to stay scannable at
 * several hundred rows. The panel answers "what do I know and what do I do
 * next", and needs room for the dossier, the note history and the label. Any
 * layout that answers both in the same column ends up doing neither well —
 * which is what the old single-page book did.
 *
 * Selection lives in the URL (?lead=). A company you are working on is worth
 * linking to and worth surviving a refresh, and it costs nothing: the detail
 * panel fetches its own dossier client-side, so changing selection never
 * re-renders the list from the server.
 */

import {
  startTransition,
  useActionState,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { useSearchParams } from "next/navigation";
import { SIGNAL_LABELS, STATUS_LABELS } from "@/lib/findings";
import {
  IconCheck,
  IconClose,
  IconFilter,
  IconSearch,
  IconSort,
} from "@/components/icons";
import { Checkbox } from "@/components/library/Checkbox";
import {
  FolderRail,
  type Folder,
  type FolderEntry,
} from "@/components/library/FolderRail";
import { SORT_LABELS, sortLeads, type SortKey } from "@/lib/sort";
import { TODO_LABELS, compareTodo, todoReason, type TodoReason } from "@/lib/queue";
import { addLeadsToFolder, type ActionState } from "@/app/actions";
import { LeadDetail } from "@/components/library/LeadDetail";
import { BulkBar } from "@/components/library/BulkBar";

export type LibraryLead = {
  id: string;
  status: string;
  priority_score: number;
  priority_flag: string | null;
  signals: Record<string, boolean> | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
  company: {
    id: string; name: string; ico: string; country: string;
    website_url: string | null; website_verification: string | null;
  } | null;
  lens: { priority_threshold: number; signal_weights: Record<string, number> } | null;
  hasDraft: boolean;
  hasContact: boolean;
  /** Who is working this lead; null means unclaimed and free to take. */
  assigned_to: string | null;
};

/** Pipeline order, not alphabetical: the rail should read like the journey a
 * company actually takes. */
const STATUS_ORDER = [
  "new", "queued", "needs_manual_review", "contacted",
  "replied", "interested", "won", "lost", "do_not_contact",
];

type Filter =
  | { kind: "all" }
  | { kind: "todo" }
  | { kind: "status"; value: string }
  | { kind: "signal"; value: string }
  | { kind: "folder"; value: string };

export function Library({
  leads,
  folders,
  folderMembership,
  currentUserId,
}: {
  leads: LibraryLead[];
  folders: Folder[];
  /** The signed-in person, so a lead can be shown as mine, somebody else's,
   * or free to take. Passed down rather than read from the browser client:
   * the page already knows, and a second auth round trip in the panel would
   * be a round trip for something already in hand. */
  currentUserId: string;
  /** lead id -> folder ids. Passed as a map so filtering by folder and showing
   * a lead's own folders both read from one source. */
  folderMembership: Record<string, string[]>;
}) {
  const params = useSearchParams();
  // Selection is client state, seeded from the URL — not router state.
  //
  // It used to call router.replace(), which on a force-dynamic page re-runs the
  // whole server component: the leads query with three joins, contacts,
  // folders, folder items, the wallet, plus an auth round trip. Measured
  // against the live book that is ~205ms of SQL over five round trips *per
  // click*, before SSR and before the detail panel's own fetch — which is why
  // opening a company felt like loading a page. It was loading a page.
  const [selectedId, setSelectedId] = useState<string | null>(() =>
    params.get("lead"),
  );

  // The overview on /app links straight into a stage, so a filter can arrive
  // in the URL. Read once as the initial value rather than kept in sync: after
  // landing, the rail owns the filter, and fighting the URL for it would make
  // every click a navigation.
  const initialStatus = params.get("stav");
  const [filter, setFilter] = useState<Filter>(
    initialStatus ? { kind: "status", value: initialStatus } : { kind: "all" },
  );
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<SortKey>("score");
  const [sortOpen, setSortOpen] = useState(false);
  const sortRef = useRef<HTMLDivElement>(null);
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const searchRef = useRef<HTMLInputElement>(null);
  const filterRef = useRef<HTMLDivElement>(null);
  const [filterOpen, setFilterOpen] = useState(false);
  const listRef = useRef<HTMLUListElement>(null);

  // Reasons are computed once for the whole book: the rail needs the count
  // before anything is filtered, and the list needs the label per row.
  const todos = useMemo(() => {
    const map = new Map<string, TodoReason>();
    for (const lead of leads) {
      const reason = todoReason(lead as never, {
        hasContact: lead.hasContact,
        hasDraft: lead.hasDraft,
      });
      if (reason) map.set(lead.id, reason);
    }
    return map;
  }, [leads]);

  const counts = useMemo(() => {
    const status: Record<string, number> = {};
    const signal: Record<string, number> = {};
    for (const lead of leads) {
      status[lead.status] = (status[lead.status] ?? 0) + 1;
      for (const [key, passed] of Object.entries(lead.signals ?? {})) {
        if (passed) signal[key] = (signal[key] ?? 0) + 1;
      }
    }
    return { status, signal };
  }, [leads]);

  const visible = useMemo(() => {
    const needle = query.trim().toLowerCase();
    const rows = leads.filter((lead) => {
      if (filter.kind === "todo" && !todos.has(lead.id)) return false;
      if (filter.kind === "status" && lead.status !== filter.value) return false;
      if (filter.kind === "signal" && !lead.signals?.[filter.value]) return false;
      if (
        filter.kind === "folder" &&
        !(folderMembership[lead.id] ?? []).includes(filter.value)
      )
        return false;
      if (!needle) return true;
      // Notes are searched too: months later "that company the receptionist
      // blocked" is the only handle you still remember.
      return (
        lead.company?.name.toLowerCase().includes(needle) ||
        lead.company?.ico.includes(needle) ||
        (lead.notes ?? "").toLowerCase().includes(needle)
      );
    });
    // The to-do view has one correct order — most wasted work first — so it
    // overrides the chosen sort rather than pretending both apply.
    if (filter.kind === "todo") {
      return [...rows].sort((a, b) =>
        compareTodo(
          { reason: todos.get(a.id)!, lead: a as never },
          { reason: todos.get(b.id)!, lead: b as never },
        ),
      );
    }
    return sortLeads(rows, sort);
  }, [leads, filter, query, todos, sort, folderMembership]);

  // Resolved against the whole book, not the filtered view: a company opened
  // from inside an expanded folder — or from a pasted ?lead= link — is often
  // not in the current list, and looking it up there showed an empty pane.
  const selected = leads.find((l) => l.id === selectedId) ?? null;
  // The cursor, however, only moves through what is actually on screen.
  const selectedIndex = visible.findIndex((l) => l.id === selectedId);

  const select = useCallback((id: string | null) => {
    setSelectedId(id);
    // Keep the address bar honest so a company is still linkable and survives
    // a refresh, but do it through the History API rather than the router:
    // replaceState changes the URL without asking Next to re-render anything.
    if (typeof window === "undefined") return;
    const next = new URLSearchParams(window.location.search);
    if (id) next.set("lead", id);
    else next.delete("lead");
    const qs = next.toString();
    window.history.replaceState(null, "", qs ? `/kniha?${qs}` : "/kniha");
  }, []);

  /** folder id -> its companies, inverted once from the membership map and
   * ordered by score so an expanded folder leads with its best. Built over the
   * whole book, not the filtered view: a folder's contents should not change
   * because a filter is on elsewhere. */
  const folderEntries = useMemo(() => {
    const byId = new Map(leads.map((l) => [l.id, l]));
    const out = new Map<string, FolderEntry[]>();
    for (const [leadId, folderIds] of Object.entries(folderMembership)) {
      const lead = byId.get(leadId);
      if (!lead) continue;
      for (const fid of folderIds) {
        (out.get(fid) ?? out.set(fid, []).get(fid)!).push({
          id: lead.id,
          name: lead.company?.name ?? "…",
          score: lead.priority_score,
          flagged: lead.priority_flag != null,
        });
      }
    }
    for (const list of out.values()) list.sort((a, b) => b.score - a.score);
    return out;
  }, [leads, folderMembership]);

  const allPicked = visible.length > 0 && visible.every((l) => picked.has(l.id));

  function toggleAll() {
    setPicked(allPicked ? new Set() : new Set(visible.map((l) => l.id)));
  }

  /** Dragging a row that is part of a selection drags the whole selection —
   * anything else would silently ignore the boxes the user just ticked. */
  function dragPayload(id: string): string[] {
    return picked.has(id) ? [...picked] : [id];
  }

  const [pendingDrop, dropAction] = useActionState<ActionState | null, FormData>(
    addLeadsToFolder,
    null,
  );

  function dropIntoFolder(folderId: string, leadIds: string[]) {
    const fd = new FormData();
    fd.set("folder_id", folderId);
    fd.set("lead_ids", leadIds.join(","));
    // startTransition is required: a useActionState dispatch called outside one
    // leaves isPending stuck and React logs it as an error.
    startTransition(() => dropAction(fd));
    setPicked(new Set());
  }

  function toggle(id: string) {
    setPicked((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  // ── keyboard ──
  // Triaging a few hundred leads is a keyboard job. Handlers are skipped while
  // typing so the shortcuts never eat a note or a search term.
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      const el = e.target as HTMLElement | null;
      const typing =
        el &&
        (el.tagName === "INPUT" ||
          el.tagName === "TEXTAREA" ||
          el.isContentEditable);
      if (e.metaKey || e.ctrlKey || e.altKey) return;

      if (e.key === "/" && !typing) {
        e.preventDefault();
        searchRef.current?.focus();
        return;
      }
      if (e.key === "Escape") {
        if (typing) (el as HTMLElement).blur();
        else if (picked.size) setPicked(new Set());
        else select(null);
        return;
      }
      if (typing) return;

      if (e.key === "j" || e.key === "k") {
        e.preventDefault();
        if (visible.length === 0) return;
        const step = e.key === "j" ? 1 : -1;
        const base = selectedIndex === -1 ? (step === 1 ? -1 : 0) : selectedIndex;
        const next = Math.min(Math.max(base + step, 0), visible.length - 1);
        select(visible[next].id);
        return;
      }
      if (e.key === "x" && selected) {
        e.preventDefault();
        toggle(selected.id);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [visible, selectedIndex, selected, picked.size, select]);

  useEffect(() => {
    if (!filterOpen && !sortOpen) return;
    function onDown(e: MouseEvent) {
      if (!filterRef.current?.contains(e.target as Node)) setFilterOpen(false);
      if (!sortRef.current?.contains(e.target as Node)) setSortOpen(false);
    }
    document.addEventListener("mousedown", onDown);
    return () => document.removeEventListener("mousedown", onDown);
  }, [filterOpen, sortOpen]);

  // Keep the cursor row in view when moving by keyboard.
  useEffect(() => {
    if (!selectedId) return;
    listRef.current
      ?.querySelector(`[data-lead="${selectedId}"]`)
      ?.scrollIntoView({ block: "nearest" });
  }, [selectedId]);

  const railItems: { label: string; count: number; f: Filter; accent?: boolean }[] = [
    { label: "Všetky", count: leads.length, f: { kind: "all" } },
    { label: "Treba konať", count: todos.size, f: { kind: "todo" }, accent: true },
  ];

  return (
    /* h-full, not flex-1: the parent <main> is a block, so flex-1 resolved to
       nothing and the list grew to the height of all 90 rows — which pushed
       the detail pane's centred content a thousand pixels below the fold and
       made a rendered empty state look like a black void. */
    <div className="flex h-full min-h-0 flex-col lg:flex-row">
      {/* ── ľavý stĺpec: filtre + zoznam ── */}
      <div
        className={`flex w-full flex-col border-edge lg:max-w-[26rem] lg:border-r ${
          selected ? "hidden lg:flex" : "flex"
        }`}
      >
        {/* ── search ── */}
        <div className="flex items-center gap-2 border-b border-edge px-3 py-2.5">
          <IconSearch className="shrink-0 text-muted" />
          <input
            ref={searchRef}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Hľadať firmu, IČO, poznámku"
            aria-label="Hľadať v knižnici"
            className="min-w-0 flex-1 bg-transparent text-[13.5px] text-ink outline-none placeholder:text-muted"
          />
          {query ? (
            <button
              onClick={() => setQuery("")}
              aria-label="Vymazať hľadanie"
              className="t shrink-0 rounded p-0.5 text-muted hover:text-ink"
            >
              <IconClose size={14} />
            </button>
          ) : (
            <kbd className="shrink-0 rounded border border-edge px-1.5 text-[11px] text-muted">
              /
            </kbd>
          )}
        </div>

        {/* ── toolbar ──
            Two primary views as a segmented control, everything else behind one
            popover. Eight chips wrapping across four rows gave every filter the
            same weight as the view you actually live in, and read as clutter. */}
        <div className="flex items-center gap-1.5 border-b border-edge px-3 py-2">
          <div className="flex rounded-lg bg-surface p-0.5">
            <SegButton
              label="Všetky"
              count={leads.length}
              active={filter.kind === "all"}
              onClick={() => setFilter({ kind: "all" })}
            />
            <SegButton
              label="Treba konať"
              count={todos.size}
              accent
              active={filter.kind === "todo"}
              onClick={() => setFilter({ kind: "todo" })}
            />
          </div>

          <div className="relative ml-auto" ref={sortRef}>
            <button
              onClick={() => setSortOpen(!sortOpen)}
              aria-expanded={sortOpen}
              aria-haspopup="menu"
              title={`Zoradené podľa: ${SORT_LABELS[sort]}`}
              className="t flex items-center gap-1.5 rounded-lg border border-edge px-2 py-1.5 text-[12.5px] text-muted hover:border-edge-2 hover:text-ink"
            >
              <IconSort size={14} />
              <span className="hidden sm:inline">{SORT_LABELS[sort]}</span>
            </button>
            {sortOpen && (
              <div
                role="menu"
                className="absolute right-0 top-full z-20 mt-1.5 w-52 rounded-xl border border-edge-2 bg-surface-2 py-1 shadow-[0_16px_40px_-12px_rgba(0,0,0,0.85)]"
              >
                {(Object.keys(SORT_LABELS) as SortKey[]).map((k) => (
                  <button
                    key={k}
                    role="menuitemradio"
                    aria-checked={sort === k}
                    onClick={() => {
                      setSort(k);
                      setSortOpen(false);
                    }}
                    className="t flex w-full items-center gap-2 px-3 py-1.5 text-left text-[13px] text-ink hover:bg-surface"
                  >
                    <span className="w-3.5 shrink-0 text-lime-strong">
                      {sort === k && <IconCheck size={14} />}
                    </span>
                    {SORT_LABELS[k]}
                  </button>
                ))}
                {filter.kind === "todo" && (
                  <p className="border-t border-edge px-3 py-2 text-[11.5px] leading-snug text-muted">
                    „Treba konať" má vlastné poradie — najviac zmarenej práce
                    najskôr.
                  </p>
                )}
              </div>
            )}
          </div>

          <div className="relative" ref={filterRef}>
            <button
              onClick={() => setFilterOpen(!filterOpen)}
              aria-expanded={filterOpen}
              aria-haspopup="menu"
              className={`t flex items-center gap-1.5 rounded-lg border px-2 py-1.5 text-[12.5px] ${
                filter.kind === "status" || filter.kind === "signal"
                  ? "border-lime/40 text-lime-strong"
                  : "border-edge text-muted hover:border-edge-2 hover:text-ink"
              }`}
            >
              <IconFilter size={14} />
              {filter.kind === "status"
                ? STATUS_LABELS[filter.value] ?? filter.value
                : filter.kind === "signal"
                  ? SIGNAL_LABELS[filter.value] ?? filter.value
                  : "Filter"}
            </button>

            {filterOpen && (
              <div
                role="menu"
                className="absolute right-0 top-full z-20 mt-1.5 max-h-[24rem] w-64 overflow-y-auto rounded-xl border border-edge-2 bg-surface-2 py-1.5 shadow-[0_16px_40px_-12px_rgba(0,0,0,0.85)]"
              >
                <FilterGroup label="Fáza">
                  {STATUS_ORDER.filter((k) => counts.status[k]).map((k) => (
                    <FilterRow
                      key={k}
                      label={STATUS_LABELS[k] ?? k}
                      count={counts.status[k]}
                      checked={filter.kind === "status" && filter.value === k}
                      onClick={() => {
                        setFilter(
                          filter.kind === "status" && filter.value === k
                            ? { kind: "all" }
                            : { kind: "status", value: k },
                        );
                        setFilterOpen(false);
                      }}
                    />
                  ))}
                </FilterGroup>
                {Object.keys(counts.signal).length > 0 && (
                  <FilterGroup label="Signál">
                    {Object.entries(counts.signal)
                      .sort((a, b) => b[1] - a[1])
                      .map(([k, n]) => (
                        <FilterRow
                          key={k}
                          label={SIGNAL_LABELS[k] ?? k}
                          count={n}
                          checked={filter.kind === "signal" && filter.value === k}
                          onClick={() => {
                            setFilter(
                              filter.kind === "signal" && filter.value === k
                                ? { kind: "all" }
                                : { kind: "signal", value: k },
                            );
                            setFilterOpen(false);
                          }}
                        />
                      ))}
                  </FilterGroup>
                )}
              </div>
            )}
          </div>
        </div>

        <FolderRail
          folders={folders}
          activeId={filter.kind === "folder" ? filter.value : null}
          entriesFor={(id) => folderEntries.get(id) ?? []}
          selectedLeadId={selectedId}
          onPick={(id) => setFilter(id ? { kind: "folder", value: id } : { kind: "all" })}
          onSelectLead={select}
          onDropLeads={dropIntoFolder}
        />

        {/* Where you are, how many, and one way to take all of it. Without this
            the list was a scroll with no header and no sense of extent. */}
        <div className="flex items-center gap-2 border-b border-edge px-3 py-1.5">
          <Checkbox
            checked={allPicked}
            onChange={toggleAll}
            label={allPicked ? "Zrušiť výber všetkých" : "Vybrať všetky zobrazené"}
          />
          <span className="text-[11.5px] text-muted">
            {picked.size > 0
              ? `${picked.size} vybraných`
              : `${visible.length} ${visible.length === 1 ? "firma" : "firiem"}`}
          </span>
          {(filter.kind !== "all" || query) && (
            <button
              onClick={() => {
                setFilter({ kind: "all" });
                setQuery("");
              }}
              className="t ml-auto text-[11.5px] text-muted hover:text-ink"
            >
              zrušiť filtre
            </button>
          )}
        </div>

        <ul
          ref={listRef}
          /* pr-3 keeps the score clear of an overlay scrollbar, which is drawn
             on top of content and reserves no width of its own. */
          className={`scroll-y min-h-0 flex-1 pr-3 ${picked.size > 0 ? "pb-24" : ""}`}
        >
          {visible.length === 0 && (
            <li className="px-4 py-12 text-center text-[13px] text-muted">
              Nič nevyhovuje.
            </li>
          )}
          {visible.map((lead) => (
            <LeadListRow
              key={lead.id}
              lead={lead}
              todo={todos.get(lead.id)}
              active={lead.id === selectedId}
              checked={picked.has(lead.id)}
              onSelect={() => select(lead.id)}
              onToggle={() => toggle(lead.id)}
              dragPayload={() => dragPayload(lead.id)}
            />
          ))}
        </ul>
      </div>

      {/* ── pravý stĺpec: detail ── */}
      <div className={`min-w-0 flex-1 ${selected ? "flex" : "hidden lg:flex"}`}>
        {selected ? (
          <LeadDetail
            lead={selected}
            todo={todos.get(selected.id)}
            currentUserId={currentUserId}
            onClose={() => select(null)}
          />
        ) : (
          <EmptyDetail count={visible.length} />
        )}
      </div>

      {picked.size > 0 && (
        <BulkBar
          ids={[...picked]}
          folders={folders}
          onDone={() => setPicked(new Set())}
        />
      )}
    </div>
  );
}

function SegButton({
  label,
  count,
  active,
  accent,
  onClick,
}: {
  label: string;
  count: number;
  active: boolean;
  accent?: boolean;
  onClick: () => void;
}) {
  return (
    <button
      onClick={onClick}
      aria-pressed={active}
      className={`t rounded-[6px] px-2.5 py-1 text-[12.5px] ${
        active
          ? "bg-surface-2 font-medium text-ink shadow-[0_1px_2px_rgba(0,0,0,0.4)]"
          : "text-muted hover:text-ink"
      }`}
    >
      {label}
      <span
        className={`ml-1.5 tabular-nums ${
          accent && count > 0 && !active ? "text-lime-strong" : "opacity-70"
        }`}
      >
        {count}
      </span>
    </button>
  );
}

function FilterGroup({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <div className="py-1">
      <p className="px-3 pb-1 text-[11px] font-medium uppercase tracking-wide text-muted">
        {label}
      </p>
      {children}
    </div>
  );
}

function FilterRow({
  label,
  count,
  checked,
  onClick,
}: {
  label: string;
  count: number;
  checked: boolean;
  onClick: () => void;
}) {
  return (
    <button
      role="menuitemradio"
      aria-checked={checked}
      onClick={onClick}
      className="t flex w-full items-center gap-2 px-3 py-1.5 text-left text-[13px] text-ink hover:bg-surface"
    >
      <span className="w-3.5 shrink-0 text-lime-strong">
        {checked && <IconCheck size={14} />}
      </span>
      <span className="min-w-0 flex-1 truncate">{label}</span>
      <span className="shrink-0 tabular-nums text-[12px] text-muted">{count}</span>
    </button>
  );
}

function LeadListRow({
  lead,
  todo,
  active,
  checked,
  onSelect,
  onToggle,
  dragPayload,
}: {
  lead: LibraryLead;
  todo?: TodoReason;
  active: boolean;
  checked: boolean;
  onSelect: () => void;
  onToggle: () => void;
  dragPayload: () => string[];
}) {
  // A second line only when there is something to say on it. Reserving one for
  // every row cost 40% of the visible list to repeat the word "nový".
  const sub = todo ? TODO_LABELS[todo] : lead.notes;
  return (
    <li
      data-lead={lead.id}
      draggable
      onDragStart={(e) => {
        const ids = dragPayload();
        // A private type so nothing else on the page accepts this drop, plus
        // text/plain so dragging out to another app still means something.
        e.dataTransfer.setData("text/anfair-leads", ids.join(","));
        e.dataTransfer.setData("text/plain", lead.company?.name ?? "");
        e.dataTransfer.effectAllowed = "copy";
      }}
      className={`group border-b border-edge/40 ${
        active ? "bg-surface-2" : "hover:bg-surface/70"
      }`}
    >
      <div className="flex items-center gap-2 px-3 py-1.5">
        {/* Hidden until hover or use: a column of empty boxes down the whole
            list reads as a form to fill in, not a list to read. */}
        <Checkbox
          checked={checked}
          onChange={onToggle}
          label={`Vybrať ${lead.company?.name ?? "firmu"}`}
          className={
            checked ? "" : "opacity-0 group-hover:opacity-100 focus-within:opacity-100"
          }
        />
        <button
          onClick={onSelect}
          className="min-w-0 flex-1 py-0.5 text-left"
          aria-current={active ? "true" : undefined}
        >
          <span className="flex items-baseline gap-2">
            <span className="min-w-0 flex-1 truncate text-[13.5px] text-ink">
              {lead.company?.name ?? "…"}
            </span>
            {lead.priority_flag && (
              <span
                className="h-1.5 w-1.5 shrink-0 rounded-full bg-lime-strong"
                title="kvalifikované"
              />
            )}
            <span
              className={`w-6 shrink-0 text-right tabular-nums text-[12.5px] ${
                lead.priority_flag ? "text-lime-strong" : "text-muted"
              }`}
            >
              {lead.priority_score}
            </span>
          </span>
          {sub && (
            <span
              className={`mt-0.5 block truncate text-[11.5px] ${
                todo ? "text-lime-strong" : "text-muted"
              }`}
            >
              {sub}
            </span>
          )}
        </button>
      </div>
    </li>
  );
}

/** The pane before anything is selected.
 *
 * It used to be a black rectangle taking two thirds of the window, which read
 * as a page that had failed to load. An empty state is the one moment the
 * interface has the reader's full attention and nothing to compete with, so it
 * spends it teaching the shortcuts that make the rest of the screen fast.
 */
function EmptyDetail({ count }: { count: number }) {
  const keys: [string, string][] = [
    ["j / k", "pohyb v zozname"],
    ["1 – 3", "posunúť fázu"],
    ["/", "hľadať"],
    ["x", "označiť pre hromadnú akciu"],
    ["Esc", "zrušiť"],
  ];
  return (
    <div className="flex flex-1 items-center justify-center px-6 py-10">
      <div className="w-full max-w-xs">
        <p className="text-[14px] text-ink">Vyberte firmu</p>
        <p className="mt-1 text-[13px] text-muted">
          {count === 1 ? "1 firma v zobrazení" : `${count} firiem v zobrazení`}
        </p>
        <dl className="mt-6 space-y-1.5">
          {keys.map(([key, what]) => (
            <div key={key} className="flex items-baseline gap-3 text-[12.5px]">
              <dt className="w-20 shrink-0">
                <kbd className="rounded border border-edge bg-surface px-1.5 py-0.5 text-[11px] text-muted">
                  {key}
                </kbd>
              </dt>
              <dd className="text-muted">{what}</dd>
            </div>
          ))}
        </dl>
      </div>
    </div>
  );
}

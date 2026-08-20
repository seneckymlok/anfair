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

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { SIGNAL_LABELS, STATUS_LABELS } from "@/lib/findings";
import { TODO_LABELS, compareTodo, todoReason, type TodoReason } from "@/lib/queue";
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
  | { kind: "signal"; value: string };

export function Library({ leads }: { leads: LibraryLead[] }) {
  const router = useRouter();
  const params = useSearchParams();
  const selectedId = params.get("lead");

  // The overview on /app links straight into a stage, so a filter can arrive
  // in the URL. Read once as the initial value rather than kept in sync: after
  // landing, the rail owns the filter, and fighting the URL for it would make
  // every click a navigation.
  const initialStatus = params.get("stav");
  const [filter, setFilter] = useState<Filter>(
    initialStatus ? { kind: "status", value: initialStatus } : { kind: "all" },
  );
  const [query, setQuery] = useState("");
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const searchRef = useRef<HTMLInputElement>(null);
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
    let rows = leads.filter((lead) => {
      if (filter.kind === "todo" && !todos.has(lead.id)) return false;
      if (filter.kind === "status" && lead.status !== filter.value) return false;
      if (filter.kind === "signal" && !lead.signals?.[filter.value]) return false;
      if (!needle) return true;
      // Notes are searched too: months later "that company the receptionist
      // blocked" is the only handle you still remember.
      return (
        lead.company?.name.toLowerCase().includes(needle) ||
        lead.company?.ico.includes(needle) ||
        (lead.notes ?? "").toLowerCase().includes(needle)
      );
    });
    if (filter.kind === "todo") {
      rows = [...rows].sort((a, b) =>
        compareTodo(
          { reason: todos.get(a.id)!, lead: a as never },
          { reason: todos.get(b.id)!, lead: b as never },
        ),
      );
    }
    return rows;
  }, [leads, filter, query, todos]);

  const selected = visible.find((l) => l.id === selectedId) ?? null;
  const selectedIndex = visible.findIndex((l) => l.id === selectedId);

  const select = useCallback(
    (id: string | null) => {
      const next = new URLSearchParams(params.toString());
      if (id) next.set("lead", id);
      else next.delete("lead");
      router.replace(`/kniha?${next.toString()}`, { scroll: false });
    },
    [params, router],
  );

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
    <div className="flex min-h-0 flex-1 flex-col lg:flex-row">
      {/* ── ľavý stĺpec: filtre + zoznam ── */}
      <div
        className={`flex w-full flex-col border-edge lg:max-w-[26rem] lg:border-r ${
          selected ? "hidden lg:flex" : "flex"
        }`}
      >
        <div className="border-b border-edge px-4 py-3">
          <input
            ref={searchRef}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Hľadať firmu, IČO alebo poznámku…   /"
            aria-label="Hľadať v knižnici"
            className="w-full rounded-lg border border-edge bg-surface px-3 py-2 text-[13.5px] text-ink outline-none placeholder:text-muted/70 focus:border-edge-2"
          />
        </div>

        <nav
          aria-label="Filtre"
          className="flex flex-wrap gap-1.5 border-b border-edge px-4 py-3"
        >
          {railItems.map((item) => (
            <RailChip
              key={item.label}
              label={item.label}
              count={item.count}
              accent={item.accent}
              active={filter.kind === item.f.kind}
              onClick={() => setFilter(item.f)}
            />
          ))}
          {STATUS_ORDER.filter((s) => counts.status[s]).map((s) => (
            <RailChip
              key={s}
              label={STATUS_LABELS[s] ?? s}
              count={counts.status[s]}
              active={filter.kind === "status" && filter.value === s}
              onClick={() =>
                setFilter(
                  filter.kind === "status" && filter.value === s
                    ? { kind: "all" }
                    : { kind: "status", value: s },
                )
              }
            />
          ))}
          {Object.entries(counts.signal)
            .sort((a, b) => b[1] - a[1])
            .map(([key, count]) => (
              <RailChip
                key={key}
                label={SIGNAL_LABELS[key] ?? key}
                count={count}
                active={filter.kind === "signal" && filter.value === key}
                onClick={() =>
                  setFilter(
                    filter.kind === "signal" && filter.value === key
                      ? { kind: "all" }
                      : { kind: "signal", value: key },
                  )
                }
              />
            ))}
        </nav>

        <ul
          ref={listRef}
          /* Extra bottom room while the bulk bar is up, so the last rows stay
             reachable instead of hiding under it. */
          className={`min-h-0 flex-1 overflow-y-auto ${picked.size > 0 ? "pb-24" : ""}`}
        >
          {visible.length === 0 && (
            <li className="px-4 py-10 text-center text-[13px] text-muted">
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
            onClose={() => select(null)}
          />
        ) : (
          <div className="flex flex-1 items-center justify-center px-6">
            <p className="text-[13px] text-muted">
              Vyberte firmu zo zoznamu.{" "}
              <span className="text-faint">j / k · Esc</span>
            </p>
          </div>
        )}
      </div>

      {picked.size > 0 && (
        <BulkBar
          ids={[...picked]}
          onDone={() => setPicked(new Set())}
        />
      )}
    </div>
  );
}

function RailChip({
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
      className={`t rounded-full border px-2.5 py-1 text-[12px] ${
        active
          ? "border-transparent bg-ink text-bg"
          : accent && count > 0
            ? "border-lime/40 text-lime-strong hover:border-lime"
            : "border-edge text-muted hover:border-edge-2 hover:text-ink"
      }`}
    >
      {label}
      <span className={`ml-1.5 tabular-nums ${active ? "opacity-60" : "opacity-70"}`}>
        {count}
      </span>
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
}: {
  lead: LibraryLead;
  todo?: TodoReason;
  active: boolean;
  checked: boolean;
  onSelect: () => void;
  onToggle: () => void;
}) {
  return (
    <li
      data-lead={lead.id}
      className={`border-b border-edge/60 ${active ? "bg-surface-2" : "hover:bg-surface"}`}
    >
      <div className="flex items-start gap-2 px-3 py-2.5">
        <input
          type="checkbox"
          checked={checked}
          onChange={onToggle}
          aria-label={`Vybrať ${lead.company?.name ?? "firmu"}`}
          className="mt-1 h-3.5 w-3.5 shrink-0 accent-lime"
        />
        <button
          onClick={onSelect}
          className="min-w-0 flex-1 text-left"
          aria-current={active ? "true" : undefined}
        >
          <div className="flex items-baseline gap-2">
            <span className="min-w-0 flex-1 truncate text-[13.5px] font-medium text-ink">
              {lead.company?.name ?? "…"}
            </span>
            <span
              className={`shrink-0 tabular-nums text-[13px] ${
                lead.priority_flag ? "text-lime-strong" : "text-muted"
              }`}
            >
              {lead.priority_score}
            </span>
          </div>
          <div className="mt-1 flex items-center gap-2 text-[11.5px]">
            <span className="text-muted">
              {STATUS_LABELS[lead.status] ?? lead.status}
            </span>
            {todo && (
              <span className="truncate text-lime-strong">
                · {TODO_LABELS[todo]}
              </span>
            )}
            {lead.notes && !todo && (
              <span className="truncate text-muted/80" title={lead.notes}>
                · {lead.notes}
              </span>
            )}
          </div>
        </button>
      </div>
    </li>
  );
}

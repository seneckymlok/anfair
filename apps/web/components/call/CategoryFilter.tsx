"use client";

/** One narrowing, chosen once, kept until changed.
 *
 * Chips rather than a dropdown: there are eight of them at most, they carry
 * counts, and the current choice should be readable without opening anything.
 *
 * Only divisions with a readable name are offered. "NACE 25" would ask
 * somebody to know the classification -- and 25 is one of the larger callable
 * divisions, so this is a real omission rather than a theoretical one. It is
 * the honest trade: a filter nobody can read is worse than one narrowing
 * fewer things.
 */

import type { CallCategory } from "@/app/actions";
import { NACE_DIVISIONS } from "@/lib/nace";

export function CategoryFilter({
  categories,
  active,
  onPick,
  disabled,
}: {
  categories: CallCategory[];
  active: string | null;
  onPick: (division: string | null) => void;
  disabled?: boolean;
}) {
  const named = categories.filter((c) => NACE_DIVISIONS[c.division]);
  if (named.length < 2) return null;

  const chip = (on: boolean) =>
    `t shrink-0 rounded-full border px-3 py-1.5 text-[12.5px] disabled:opacity-40 ${
      on
        ? "border-transparent bg-ink font-semibold text-bg"
        : "border-edge text-muted hover:border-edge-2 hover:text-ink"
    }`;

  return (
    <div className="-mx-6 mb-6 overflow-x-auto px-6">
      <div className="flex gap-2">
        <button
          disabled={disabled}
          onClick={() => onPick(null)}
          className={chip(active === null)}
        >
          Všetky
        </button>
        {named.map((c) => (
          <button
            key={c.division}
            disabled={disabled}
            onClick={() => onPick(c.division)}
            className={chip(active === c.division)}
          >
            {NACE_DIVISIONS[c.division]}
            <span className="ml-1.5 text-faint">{c.n}</span>
          </button>
        ))}
      </div>
    </div>
  );
}

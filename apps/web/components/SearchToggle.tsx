"use client";

/** One search surface, two modes, chosen by two chips above it.
 *
 * Describing a kind of company and naming a specific one are genuinely
 * different questions -- HuntFlow runs a multi-turn clarification,
 * CompanySearch does a live lookup -- so they stay two components rather than
 * one input guessing which was meant. But only one mounts at a time, in the
 * same position, so the page shows a single box that changes mode instead of
 * two boxes stacked with a label between them ("Alebo hľadaj konkrétnu
 * firmu") that used to collapse to the width of its own caption and clip the
 * placeholder text inside it.
 *
 * The chips sit in a pill that hugs them. Stretching that pill to the width of
 * the input below it read as a segmented control over the whole page rather
 * than a two-way switch, and left the two labels marooned in the middle of a
 * 42rem bar. The gap down to the input is owned here too, so both modes start
 * at the same distance from the switch.
 */

import { useState } from "react";
import { CompanySearch } from "@/components/CompanySearch";
import { HuntForm } from "@/components/HuntForm";

export function SearchToggle() {
  const [mode, setMode] = useState<"describe" | "find">("describe");

  return (
    <div className="mt-7 flex w-full max-w-2xl flex-col items-center">
      <div
        role="tablist"
        aria-label="Režim hľadania"
        className="inline-flex items-center gap-1 rounded-full border border-edge bg-surface p-1"
      >
        <ModeButton active={mode === "describe"} onClick={() => setMode("describe")}>
          Popíš firmu
        </ModeButton>
        <ModeButton active={mode === "find"} onClick={() => setMode("find")}>
          Nájdi konkrétnu
        </ModeButton>
      </div>

      <div className="mt-5 w-full">
        {mode === "describe" ? <HuntForm /> : <CompanySearch />}
      </div>
    </div>
  );
}

function ModeButton({
  active,
  onClick,
  children,
}: {
  active: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      role="tab"
      onClick={onClick}
      aria-selected={active}
      className={`t rounded-full px-4 py-1.5 text-[12.5px] font-medium ${
        active ? "bg-ink text-bg" : "text-faint hover:text-ink"
      }`}
    >
      {children}
    </button>
  );
}

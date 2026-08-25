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
 */

import { useState } from "react";
import { CompanySearch } from "@/components/CompanySearch";
import { HuntForm } from "@/components/HuntForm";

export function SearchToggle() {
  const [mode, setMode] = useState<"describe" | "find">("describe");

  return (
    <div className="w-full max-w-2xl">
      <div className="flex justify-center gap-1 rounded-full border border-edge bg-surface p-1">
        <ModeButton active={mode === "describe"} onClick={() => setMode("describe")}>
          Popíš firmu
        </ModeButton>
        <ModeButton active={mode === "find"} onClick={() => setMode("find")}>
          Nájdi konkrétnu
        </ModeButton>
      </div>

      {mode === "describe" ? <HuntForm /> : <CompanySearch />}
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
      onClick={onClick}
      aria-pressed={active}
      className={`t rounded-full px-3.5 py-1.5 text-[12.5px] font-medium ${
        active ? "bg-ink text-bg" : "text-faint hover:text-ink"
      }`}
    >
      {children}
    </button>
  );
}

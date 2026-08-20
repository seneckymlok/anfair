"use client";

/** A checkbox that matches the rest of the interface.
 *
 * The native control renders as a system-blue box on macOS, which is the one
 * element on the page that ignores the palette entirely. `appearance-none` and
 * a real focus ring keep it keyboard-accessible and screen-reader-correct — it
 * is still an <input type="checkbox">, not a div pretending to be one.
 */

import { IconCheck } from "@/components/icons";

export function Checkbox({
  checked,
  onChange,
  label,
  className = "",
}: {
  checked: boolean;
  onChange: () => void;
  label: string;
  className?: string;
}) {
  return (
    <span className={`relative inline-flex h-4 w-4 shrink-0 ${className}`}>
      <input
        type="checkbox"
        checked={checked}
        onChange={onChange}
        aria-label={label}
        className={`peer h-4 w-4 cursor-pointer appearance-none rounded-[5px] border transition-colors ${
          checked
            ? "border-lime bg-lime"
            : "border-edge-2 bg-transparent hover:border-faint"
        } focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-lime`}
      />
      {checked && (
        <IconCheck
          size={12}
          className="pointer-events-none absolute left-0.5 top-0.5 text-bg"
        />
      )}
    </span>
  );
}

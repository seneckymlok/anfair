import Link from "next/link";

/** A number that is also a filter: click it, land on the filtered list.
 * Shared by any page that surfaces a count drawn from the lead pipeline. */
export function StatLink({
  href,
  value,
  label,
  tone,
}: {
  href: string;
  value: number | string;
  label: string;
  tone?: string;
}) {
  return (
    <Link
      href={href}
      className="t rounded-xl border border-edge bg-surface px-4 py-3 text-center hover:border-edge-2 hover:bg-surface-2"
    >
      <span className={`block text-[19px] font-semibold tabular-nums ${tone ?? "text-ink"}`}>
        {value}
      </span>
      <span className="mt-0.5 block text-[12px] text-muted">{label}</span>
    </Link>
  );
}

/** The Anfair mark, drawn (not rastered) so it inherits the current accent and
 * stays crisp at any size: a peaked A whose crossbar is a single tilted bar in
 * the accent. The legs use currentColor; set text color on the parent. */
export function Logo({
  size = 24,
  className = "",
}: {
  size?: number;
  className?: string;
}) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 100 100"
      fill="none"
      aria-hidden="true"
      className={className}
    >
      {/* the two legs */}
      <path
        d="M50 15 L18 90 M50 15 L82 90"
        stroke="currentColor"
        strokeWidth="12.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      {/* the tilted crossbar: the accent, the one warm stroke */}
      <path
        d="M15 71 L85 51"
        stroke="var(--lime)"
        strokeWidth="13.5"
        strokeLinecap="round"
      />
    </svg>
  );
}

/** The full "Anfair" lockup: the mark stands in as the capital A, with the
 * remainder set in the body face. Baseline-nudged so the type sits with the
 * mark rather than floating above it. */
export function Wordmark({
  height = 22,
  className = "",
}: {
  height?: number;
  className?: string;
}) {
  return (
    <span
      className={`inline-flex select-none items-center text-ink ${className}`}
      style={{ height }}
      aria-label="Anfair"
    >
      <Logo size={Math.round(height * 1.18)} />
      <span
        aria-hidden="true"
        className="font-sans font-semibold leading-none tracking-[-0.02em]"
        style={{ fontSize: height * 0.94, marginLeft: height * -0.04 }}
      >
        nfair
      </span>
    </span>
  );
}

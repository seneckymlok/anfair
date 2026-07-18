/** The Anfair mark: an A whose crossbar tilts upward — the unfair advantage
 * drawn into the letter itself. Legs in ink, the tilted bar in lime. */
export function Logo({ size = 24 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden
    >
      <path
        d="M4.5 20.5 L12 3.5 L19.5 20.5"
        stroke="currentColor"
        strokeWidth="2.4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M7.6 15.4 L16.9 12.1"
        stroke="var(--lime)"
        strokeWidth="2.4"
        strokeLinecap="round"
      />
    </svg>
  );
}

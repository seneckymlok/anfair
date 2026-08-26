/** One icon family, one stroke weight, one size token.
 *
 * Hand-rolled rather than pulled from a library: the app needs eight glyphs,
 * and a dependency that ships a thousand is weight for nothing. They share a
 * 24-unit grid, 1.5 stroke, round caps and `currentColor`, so they inherit
 * text colour and never drift from each other the way mixed sets do.
 */

type IconProps = { className?: string; size?: number };

function Svg({
  size = 16,
  className,
  children,
}: IconProps & { children: React.ReactNode }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.5}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className={className}
    >
      {children}
    </svg>
  );
}

export const IconSearch = (p: IconProps) => (
  <Svg {...p}>
    <circle cx="11" cy="11" r="7" />
    <path d="m20 20-3.5-3.5" />
  </Svg>
);

export const IconLibrary = (p: IconProps) => (
  <Svg {...p}>
    <path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H19a1 1 0 0 1 1 1v18a1 1 0 0 1-1 1H6.5a2.5 2.5 0 0 1 0-5H20" />
  </Svg>
);

/** A handset, drawn as the single stroke it is at 16px: the classic outline
 * with an earpiece and a mouthpiece turns to mush that small. */
export const IconPhone = (p: IconProps) => (
  <Svg {...p}>
    <path d="M5 3h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 12l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 5a2 2 0 0 1 2-2Z" />
  </Svg>
);

export const IconPulse = (p: IconProps) => (
  <Svg {...p}>
    <path d="M3 12h4l2.5-6 4 12 2.5-6h5" />
  </Svg>
);

/** Sliders rather than a cogwheel: at 16px a gear's teeth collapse into a
 * fuzzy circle that reads as a sun. Two tracks with knobs stay legible. */
export const IconSettings = (p: IconProps) => (
  <Svg {...p}>
    <path d="M4 8h8M18 8h2" />
    <circle cx="15" cy="8" r="2.25" />
    <path d="M4 16h3M13 16h7" />
    <circle cx="10" cy="16" r="2.25" />
  </Svg>
);

export const IconLogout = (p: IconProps) => (
  <Svg {...p}>
    <path d="M15 17l5-5-5-5" />
    <path d="M20 12H9" />
    <path d="M12 4H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h6" />
  </Svg>
);

export const IconFilter = (p: IconProps) => (
  <Svg {...p}>
    <path d="M4 6h16M7 12h10M10 18h4" />
  </Svg>
);

export const IconCheck = (p: IconProps) => (
  <Svg {...p}>
    <path d="m5 13 4 4L19 7" />
  </Svg>
);

export const IconChevron = (p: IconProps) => (
  <Svg {...p}>
    <path d="m6 9 6 6 6-6" />
  </Svg>
);

export const IconClose = (p: IconProps) => (
  <Svg {...p}>
    <path d="M6 6l12 12M18 6 6 18" />
  </Svg>
);

export const IconBolt = (p: IconProps) => (
  <Svg {...p}>
    <path d="M13 3 5 14h5l-1 7 8-11h-5l1-7Z" />
  </Svg>
);

/** A clock, for deferring a folder until a date. Hands at 10-past rather than
 * noon: two overlapping strokes read as one line at 12px. */
export const IconClock = (p: IconProps) => (
  <Svg {...p}>
    <circle cx="12" cy="12" r="9" />
    <path d="M12 7v5l3.5 2" />
  </Svg>
);

/** Two figures, for the team panel. The second is drawn as a shoulder and a
 * partial head rather than a whole one: two complete circles at 16px read as
 * a pair of eyes. */
export const IconPeople = (p: IconProps) => (
  <Svg {...p}>
    <circle cx="9" cy="8" r="3.25" />
    <path d="M3 20a6 6 0 0 1 12 0" />
    <path d="M16 5.5a3.25 3.25 0 0 1 0 6" />
    <path d="M17.5 14.5A6 6 0 0 1 21 20" />
  </Svg>
);

export const IconPlus = (p: IconProps) => (
  <Svg {...p}>
    <path d="M12 5v14M5 12h14" />
  </Svg>
);

export const IconSort = (p: IconProps) => (
  <Svg {...p}>
    <path d="M7 4v16M7 20l-3-3M7 20l3-3" />
    <path d="M13 6h7M13 12h5M13 18h3" />
  </Svg>
);

/** A disclosure triangle. Rotated in CSS rather than swapped for a second
 * glyph, so the open/closed transition can animate. */
export const IconCaret = (p: IconProps) => (
  <Svg {...p}>
    <path d="m9 6 6 6-6 6" />
  </Svg>
);

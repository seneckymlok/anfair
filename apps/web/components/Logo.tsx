import Image from "next/image";

// Intrinsic pixel dimensions of the source assets (public/brand) — used to
// derive width from a requested height so both scale without distortion.
const MARK = { w: 872, h: 900 };
const WORDMARK = { w: 2013, h: 600 };

/** The Anfair mark alone: an A with a tilted lime crossbar. Used as a
 * standalone glyph (greeting, auth screens' icon-only contexts). */
export function Logo({ size = 24 }: { size?: number }) {
  const width = Math.round((size * MARK.w) / MARK.h);
  return (
    <Image
      src="/brand/mark.webp"
      alt=""
      width={width}
      height={size}
      priority
      className="select-none"
    />
  );
}

/** The full "Anfair" wordmark — mark and type baked into one asset. Used
 * wherever the complete brand lockup belongs: header, auth screens. */
export function Wordmark({ height = 22 }: { height?: number }) {
  const width = Math.round((height * WORDMARK.w) / WORDMARK.h);
  return (
    <Image
      src="/brand/wordmark.webp"
      alt="Anfair"
      width={width}
      height={height}
      priority
      className="select-none"
    />
  );
}

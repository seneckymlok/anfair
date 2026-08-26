"use client";

/** The app frame: a persistent rail on the left, work on the right.
 *
 * Replaces a top bar that had grown to seven items — org name, two page links,
 * a signature link, a credits pill, sign-out — competing with the page's own
 * title for the same horizontal strip. A vertical rail is what every tool in
 * this shape settles on (Linear, Attio, ChatGPT) for the same reason: vertical
 * space is cheap, horizontal space is where the work is, and navigation that
 * never moves stops being something you have to look for.
 *
 * Account concerns live behind the profile button at the bottom, not in the
 * navigation. The signature that letters are signed with is a setting, not a
 * destination, and putting it in the nav implied you would visit it as often
 * as your own leads.
 */

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Wordmark } from "@/components/Logo";
import {
  IconCheck,
  IconChevron,
  IconLibrary,
  IconLogout,
  IconPhone,
  IconPeople,
  IconPulse,
  IconSearch,
  IconSettings,
} from "@/components/icons";

// Volať first: it is the screen the team lives in, and the rail should read in
// the order the day actually goes -- ring somebody, then work what came of it,
// then the wider library behind both. Stav is owner-only: it is the pool's
// operating dashboard (fond size, ingest throughput, filing coverage), and
// none of it changes who a member should call next -- it answers a different
// question than the one this rail otherwise exists to serve.
const NAV = [
  { href: "/volat", label: "Volať", Icon: IconPhone },
  { href: "/moje", label: "Moje", Icon: IconCheck },
  { href: "/app", label: "Prieskum", Icon: IconSearch },
  { href: "/kniha", label: "Knižnica", Icon: IconLibrary },
];

// Owner-only, and both for the same reason: they answer questions a member
// does not have. Tím is per-person daily output, which is a management view --
// the team's own picture of each other stays the weekly leaderboard on Moje,
// deliberately ranked on clients rather than on how fast somebody can dial.
const OWNER_NAV = [
  { href: "/tim", label: "Tím", Icon: IconPeople },
  { href: "/stav", label: "Stav", Icon: IconPulse },
];

export function AppShell({
  orgName,
  balance,
  userEmail,
  isOwner = false,
  signOut,
  children,
}: {
  orgName: string;
  balance: number;
  userEmail: string;
  /** Whether the signed-in person owns the organization. Gates Stav, the
   * pool's own operating dashboard -- a member's day starts and ends in
   * Volať, and the fond's ingest throughput is not a decision they make. */
  isOwner?: boolean;
  signOut: () => Promise<void>;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const nav = isOwner ? [...NAV, ...OWNER_NAV] : NAV;
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  // Click-outside and Escape both close it: a menu that can only be dismissed
  // by clicking the thing that opened it is a trap on a touch screen.
  useEffect(() => {
    if (!menuOpen) return;
    function onDown(e: MouseEvent) {
      if (!menuRef.current?.contains(e.target as Node)) setMenuOpen(false);
    }
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") setMenuOpen(false);
    }
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [menuOpen]);

  return (
    <div className="flex h-dvh overflow-hidden bg-bg">
      {/* ── rail ── */}
      <aside className="hidden w-[13.5rem] shrink-0 flex-col border-r border-edge bg-surface/40 lg:flex">
        <div className="px-4 py-4">
          <Link href="/app" className="t inline-block">
            <Wordmark height={18} />
          </Link>
        </div>

        <nav
          className="flex flex-col gap-0.5 px-2"
          aria-label="Hlavná navigácia"
        >
          {nav.map(({ href, label, Icon }) => {
            const active = pathname === href;
            return (
              <Link
                key={href}
                href={href}
                aria-current={active ? "page" : undefined}
                className={`t flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13.5px] ${
                  active
                    ? "bg-surface-2 font-medium text-ink"
                    : "text-muted hover:bg-surface hover:text-ink"
                }`}
              >
                <Icon className={active ? "text-lime-strong" : ""} />
                {label}
              </Link>
            );
          })}
        </nav>

        <div className="mt-auto p-2">
          <div className="mb-2 flex items-center gap-2 rounded-lg px-2.5 py-2 text-[12.5px] text-muted">
            <span
              className={`h-1.5 w-1.5 shrink-0 rounded-full ${
                balance === 0 ? "bg-danger" : "bg-lime"
              }`}
            />
            {balance.toLocaleString("sk-SK")} kreditov
          </div>

          <div className="relative" ref={menuRef}>
            {menuOpen && (
              <div
                role="menu"
                className="absolute bottom-full left-0 mb-1.5 w-full overflow-hidden rounded-xl border border-edge-2 bg-surface-2 py-1 shadow-[0_16px_40px_-12px_rgba(0,0,0,0.85)]"
              >
                <p className="truncate px-3 py-2 text-[12px] text-muted">
                  {userEmail}
                </p>
                <div className="my-1 h-px bg-edge" />
                <Link
                  href="/nastavenia"
                  role="menuitem"
                  onClick={() => setMenuOpen(false)}
                  className="t flex items-center gap-2.5 px-3 py-2 text-[13px] text-ink hover:bg-surface"
                >
                  <IconSettings /> Nastavenia
                </Link>
                <form action={signOut}>
                  <button
                    role="menuitem"
                    className="t flex w-full items-center gap-2.5 px-3 py-2 text-left text-[13px] text-muted hover:bg-surface hover:text-ink"
                  >
                    <IconLogout /> Odhlásiť sa
                  </button>
                </form>
              </div>
            )}
            <button
              onClick={() => setMenuOpen(!menuOpen)}
              aria-expanded={menuOpen}
              aria-haspopup="menu"
              className="t flex w-full items-center gap-2.5 rounded-lg px-2 py-2 text-left hover:bg-surface"
            >
              <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-lime/15 text-[11px] font-semibold uppercase text-lime-strong">
                {(orgName || "A").slice(0, 2)}
              </span>
              <span className="min-w-0 flex-1 truncate text-[13px] text-ink">
                {orgName}
              </span>
              <IconChevron
                size={14}
                className={`shrink-0 text-muted transition-transform ${menuOpen ? "" : "rotate-180"}`}
              />
            </button>
          </div>
        </div>
      </aside>

      {/* ── mobile top bar ── */}
      <div className="flex min-w-0 flex-1 flex-col">
        <div className="flex items-center justify-between border-b border-edge px-4 py-2.5 lg:hidden">
          <Link href="/app" className="t">
            <Wordmark height={16} />
          </Link>
          <nav
            className="flex items-center gap-1"
            aria-label="Hlavná navigácia"
          >
            {nav.map(({ href, label, Icon }) => (
              <Link
                key={href}
                href={href}
                aria-label={label}
                aria-current={pathname === href ? "page" : undefined}
                className={`t rounded-lg p-2 ${
                  pathname === href
                    ? "bg-surface-2 text-ink"
                    : "text-muted hover:text-ink"
                }`}
              >
                <Icon size={18} />
              </Link>
            ))}
            <Link
              href="/nastavenia"
              aria-label="Nastavenia"
              className="t rounded-lg p-2 text-muted hover:text-ink"
            >
              <IconSettings size={18} />
            </Link>
          </nav>
        </div>

        <main className="min-h-0 flex-1 overflow-hidden">{children}</main>
      </div>
    </div>
  );
}

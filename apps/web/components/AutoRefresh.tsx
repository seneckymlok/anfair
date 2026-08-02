"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

/** Refreshes the server component while background work is outstanding.
 *
 * Research and drafting both happen in the worker now, so the page has two
 * independent reasons to keep looking. Owning the interval here (rather than
 * inside whichever panel happens to be visible) means a lead drafting quietly
 * on its own still gets picked up, and the polling stops the moment nothing
 * is pending. */
export function AutoRefresh({
  active,
  intervalMs = 3500,
}: {
  active: boolean;
  intervalMs?: number;
}) {
  const router = useRouter();

  useEffect(() => {
    if (!active) return;
    const timer = setInterval(() => router.refresh(), intervalMs);
    return () => clearInterval(timer);
  }, [active, intervalMs, router]);

  return null;
}

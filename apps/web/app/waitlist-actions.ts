"use server";

import { headers } from "next/headers";
import { supabaseServer } from "@/lib/supabase/server";

export type WaitlistState = {
  ok: boolean;
  message: string;
  /** Distinguishes a fresh signup from an already-registered address so the UI
   * can celebrate the first but stay calm on the second. */
  fresh?: boolean;
};

// Deliberately loose: enough to reject obvious typos and empty submits without
// bouncing valid-but-unusual addresses. Real verification happens at send time.
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

export async function joinWaitlist(
  _prev: WaitlistState | null,
  formData: FormData,
): Promise<WaitlistState> {
  const email = String(formData.get("email") ?? "")
    .trim()
    .toLowerCase();
  const role = String(formData.get("role") ?? "").trim() || null;

  if (!EMAIL.test(email))
    return { ok: false, message: "That address doesn't look right." };

  const supabase = await supabaseServer();
  const h = await headers();

  const { error } = await supabase.from("waitlist").insert({
    email,
    role,
    referrer: h.get("referer"),
    user_agent: h.get("user-agent"),
  });

  if (error) {
    // Unique-index collision: they're already in. Not an error worth showing.
    if (/duplicate key|unique/i.test(error.message))
      return {
        ok: true,
        fresh: false,
        message: "You're already on the list. We'll be in touch.",
      };
    return {
      ok: false,
      message: "Something broke on our end. Give it another try.",
    };
  }

  return {
    ok: true,
    fresh: true,
    message: "You're in. We'll reach out the moment your market opens.",
  };
}

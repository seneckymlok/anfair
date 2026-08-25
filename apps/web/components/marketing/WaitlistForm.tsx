"use client";

import { useActionState } from "react";
import { joinWaitlist, type WaitlistState } from "@/app/waitlist-actions";

/** The real capture. Posts to the joinWaitlist server action, which writes to
 * the public.waitlist table. `size` tunes it for the hero vs the closing block. */
export function WaitlistForm({
  size = "default",
  autoFocus = false,
  // The form used to hold its own English strings, which meant the Slovak
  // page shipped an English call to action sitting directly under Slovak
  // copy. Caught by reading the rendered page back rather than the source.
  copy,
}: {
  size?: "default" | "large";
  autoFocus?: boolean;
  copy: {
    placeholder: string;
    submit: string;
    submitting: string;
    aria: string;
    small: string;
  };
}) {
  const [state, action, pending] = useActionState<WaitlistState | null, FormData>(
    joinWaitlist,
    null,
  );

  const done = state?.ok === true;
  const large = size === "large";

  if (done) {
    return (
      <div
        role="status"
        className={`rise flex items-center gap-3 rounded-full border border-lime/40 bg-lime/[0.06] text-ink ${
          large ? "px-6 py-4 text-[15px]" : "px-5 py-3.5 text-[14px]"
        }`}
      >
        <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-lime text-bg">
          <svg width="11" height="11" viewBox="0 0 12 12" fill="none" aria-hidden="true">
            <path
              d="M2.5 6.5 5 9l4.5-5"
              stroke="currentColor"
              strokeWidth="1.8"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
        </span>
        <span className="leading-snug">{state?.message}</span>
      </div>
    );
  }

  return (
    <form action={action} className="w-full">
      <div
        className={`t flex items-center gap-1.5 rounded-full border border-edge bg-surface/80 backdrop-blur-sm focus-within:border-lime/60 focus-within:shadow-[0_0_0_3px_rgba(255,149,0,0.10)] ${
          large ? "p-1.5 pl-5" : "p-1.5 pl-4"
        }`}
      >
        <input
          name="email"
          type="email"
          required
          autoFocus={autoFocus}
          autoComplete="email"
          placeholder={copy.placeholder}
          aria-label={copy.aria}
          className={`min-w-0 flex-1 bg-transparent outline-none placeholder:text-faint ${
            large ? "py-3 text-[15.5px]" : "py-2.5 text-[14.5px]"
          }`}
        />
        <button
          type="submit"
          disabled={pending}
          className={`shrink-0 whitespace-nowrap rounded-full bg-lime font-semibold text-bg transition-all duration-150 ease-out hover:-translate-y-0.5 hover:bg-lime-strong hover:shadow-[0_10px_24px_-10px_rgba(255,149,0,0.7)] active:translate-y-0 disabled:translate-y-0 disabled:opacity-50 ${
            large ? "px-6 py-3 text-[15px]" : "px-5 py-2.5 text-[14px]"
          }`}
        >
          {pending ? copy.submitting : copy.submit}
        </button>
      </div>
      {state && !state.ok && (
        <p role="alert" className="rise mt-2.5 pl-4 text-[13px] text-danger">
          {state.message}
        </p>
      )}
      <p className={`pl-4 text-faint ${large ? "mt-3 text-[13px]" : "mt-2.5 text-[12.5px]"}`}>
        {copy.small}
      </p>
    </form>
  );
}

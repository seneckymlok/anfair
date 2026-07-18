"use client";

import { useActionState } from "react";
import { createOrganization, type ActionState } from "@/app/actions";
import { Logo } from "@/components/Logo";

export default function OnboardingPage() {
  const [state, action, pending] = useActionState<ActionState | null, FormData>(
    createOrganization,
    null,
  );

  return (
    <main className="flex min-h-screen flex-col items-center justify-center px-6">
      <div className="hero-glow w-full max-w-sm text-center">
        <div className="flex justify-center">
          <Logo size={36} />
        </div>
        <h1 className="mt-6 font-serif text-4xl leading-tight tracking-tight">
          Name your agency.
        </h1>
        <p className="mx-auto mt-3 max-w-xs text-[14px] leading-relaxed text-muted">
          This creates your organization and its credit wallet. Teammates can
          join later.
        </p>

        <form action={action} className="mt-10 space-y-3 text-left">
          <input
            name="name"
            required
            minLength={2}
            placeholder="Growth Partners s.r.o."
            className="t w-full rounded-xl border border-edge bg-surface px-4 py-3 text-[14px] outline-none placeholder:text-faint focus:border-edge-2"
          />
          {state && !state.ok && (
            <p className="rise px-1 text-[13px] text-danger" role="alert">
              {state.message}
            </p>
          )}
          <button
            type="submit"
            disabled={pending}
            className="t w-full rounded-xl bg-ink px-4 py-3 text-[14px] font-semibold text-bg hover:bg-white disabled:opacity-40"
          >
            {pending ? "…" : "Create organization"}
          </button>
        </form>
      </div>
    </main>
  );
}

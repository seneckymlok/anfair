"use client";

import { useActionState } from "react";
import { createOrganization, type ActionState } from "@/app/actions";

export default function OnboardingPage() {
  const [state, action, pending] = useActionState<ActionState | null, FormData>(
    createOrganization,
    null,
  );

  return (
    <main className="flex min-h-screen items-center justify-center px-6">
      <div className="w-full max-w-sm">
        <p className="font-mono text-xs uppercase tracking-[0.3em] text-acid">
          Step 1 of 1
        </p>
        <h1 className="mt-3 text-3xl font-extrabold tracking-tight">
          Name your agency.
        </h1>
        <p className="mt-2 text-sm text-muted">
          This creates your organization and its credit wallet. You can invite
          teammates later.
        </p>

        <form action={action} className="mt-8 space-y-3">
          <input
            name="name"
            required
            minLength={2}
            placeholder="e.g. Growth Partners s.r.o."
            className="w-full border border-line bg-panel px-4 py-3 font-mono text-sm outline-none transition-colors focus:border-acid"
          />
          {state && !state.ok && (
            <p className="font-mono text-xs text-danger" role="alert">
              {state.message}
            </p>
          )}
          <button
            type="submit"
            disabled={pending}
            className="w-full bg-acid px-4 py-3 text-sm font-bold uppercase tracking-widest text-black transition-opacity hover:opacity-85 disabled:opacity-40"
          >
            {pending ? "…" : "Create organization"}
          </button>
        </form>
      </div>
    </main>
  );
}

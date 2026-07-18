"use client";

import { useActionState } from "react";
import { runHunt, type ActionState } from "@/app/actions";

export function HuntForm() {
  const [state, action, pending] = useActionState<ActionState | null, FormData>(
    runHunt,
    null,
  );

  return (
    <form action={action} className="mt-6 space-y-3">
      <input
        name="prompt"
        required
        placeholder="Find growing SK e-shops paying for ads with slow mobile sites"
        className="w-full border border-line bg-panel px-4 py-3 text-sm outline-none transition-colors placeholder:text-muted focus:border-acid"
      />
      <textarea
        name="targets"
        required
        rows={4}
        placeholder={"SK;46706305;https://www.dedoles.sk;Dedoles\nSK;31333532;https://www.eset.sk;ESET"}
        className="w-full resize-y border border-line bg-panel px-4 py-3 font-mono text-xs leading-relaxed outline-none transition-colors placeholder:text-muted focus:border-acid"
      />
      <div className="flex items-center gap-4">
        <button
          type="submit"
          disabled={pending}
          className="bg-acid px-6 py-3 text-sm font-bold uppercase tracking-widest text-black transition-opacity hover:opacity-85 disabled:opacity-40"
        >
          {pending ? "Hunting…" : "Hunt"}
        </button>
        {state && (
          <p
            role="status"
            className={`font-mono text-xs ${state.ok ? "text-acid" : "text-danger"}`}
          >
            {state.message}
          </p>
        )}
      </div>
    </form>
  );
}

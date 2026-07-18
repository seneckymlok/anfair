"use client";

import { useActionState, useState } from "react";
import { runHunt, type ActionState } from "@/app/actions";

export function HuntForm() {
  const [state, action, pending] = useActionState<ActionState | null, FormData>(
    runHunt,
    null,
  );
  const [showTargets, setShowTargets] = useState(true);

  return (
    <form action={action} className="mt-9 w-full max-w-2xl text-left">
      {/* the composer: one soft vessel, like the tools they already trust */}
      <div className="t rounded-2xl border border-edge bg-surface focus-within:border-edge-2">
        <input
          name="prompt"
          required
          placeholder="Growing SK e-shops paying for ads with slow mobile sites…"
          className="w-full bg-transparent px-5 pb-3 pt-4 text-[15px] outline-none placeholder:text-faint"
        />
        {showTargets && (
          <div className="border-t border-edge px-5 py-3">
            <textarea
              name="targets"
              required
              rows={3}
              placeholder={"SK;46706305;https://www.dedoles.sk;Dedoles\nSK;31333532;https://www.eset.sk;ESET"}
              className="w-full resize-none bg-transparent font-mono text-[12.5px] leading-relaxed outline-none placeholder:text-faint"
            />
          </div>
        )}
        <div className="flex items-center justify-between px-4 pb-3">
          <button
            type="button"
            onClick={() => setShowTargets(!showTargets)}
            className="t rounded-full px-2 py-1 text-[12px] text-faint hover:text-muted"
          >
            {showTargets ? "targets · COUNTRY;IČO;URL;NAME" : "add targets"}
          </button>
          <button
            type="submit"
            disabled={pending}
            aria-label="Hunt"
            className="t flex h-9 items-center gap-2 rounded-full bg-amber px-4 text-[13px] font-semibold text-[#181614] hover:bg-amber-strong disabled:opacity-40"
          >
            {pending ? "Hunting…" : "Hunt"}
            {!pending && <span aria-hidden>↑</span>}
          </button>
        </div>
      </div>

      {state && (
        <p
          role="status"
          className={`rise mt-3 px-2 text-[13px] leading-relaxed ${
            state.ok ? "text-verify" : "text-danger"
          }`}
        >
          {state.message}
        </p>
      )}
    </form>
  );
}

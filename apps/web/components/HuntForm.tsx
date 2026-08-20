"use client";

import { startTransition, useActionState, useEffect, useState } from "react";
import { proposeTargets, runHunt, type ActionState } from "@/app/actions";

export function HuntForm() {
  const [state, action, pending] = useActionState<ActionState | null, FormData>(
    runHunt,
    null,
  );
  // Collapsed by default: pasting explicit targets is the rare path, and an
  // open textarea full of semicolon-separated example rows was the first thing
  // the eye landed on when the answer is almost always "just describe them".
  const [showTargets, setShowTargets] = useState(false);
  const [targetsText, setTargetsText] = useState("");
  const [proposeState, proposeAction, proposing] = useActionState<
    ActionState | null,
    FormData
  >(proposeTargets, null);

  useEffect(() => {
    if (proposeState?.ok && typeof proposeState.detail === "string") {
      setTargetsText(proposeState.detail);
      setShowTargets(true);
    }
  }, [proposeState]);

  return (
    <form action={action} className="mt-10 w-full max-w-2xl text-left">
      {/* one vessel: a tall soft pill, affordances like the tools they trust */}
      <div className="t rounded-[28px] border border-edge bg-surface shadow-[0_1px_0_0_rgba(255,255,255,0.03)_inset,0_8px_24px_-16px_rgba(0,0,0,0.6)] focus-within:border-edge-2">
        <div className="flex items-center gap-2 pl-3 pr-2.5 pt-2.5 pb-2">
          <button
            type="button"
            onClick={() => setShowTargets(!showTargets)}
            aria-label={showTargets ? "Skryť ciele" : "Pridať ciele"}
            title={showTargets ? "Skryť ciele" : "Pridať ciele"}
            className={`t flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-lg ${
              showTargets
                ? "bg-surface-2 text-ink"
                : "text-muted hover:bg-surface-2 hover:text-ink"
            }`}
          >
            +
          </button>
          <input
            name="prompt"
            required
            placeholder="Koho má Anfair nájsť?"
            className="min-w-0 flex-1 bg-transparent px-1 py-2 text-[15px] outline-none placeholder:text-faint"
          />
          <button
            type="submit"
            disabled={pending}
            aria-label="Spustiť prieskum"
            className="t flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-ink text-[15px] font-semibold text-bg hover:bg-white disabled:opacity-40"
          >
            {pending ? "…" : "↑"}
          </button>
        </div>

        {showTargets && (
          <div className="border-t border-edge px-5 py-3">
            <textarea
              name="targets"
              rows={3}
              value={targetsText}
              onChange={(e) => setTargetsText(e.target.value)}
              placeholder={"SK;46706305;https://www.dedoles.sk;Dedoles\nSK;31333532;https://www.eset.sk;ESET"}
              className="w-full resize-none bg-transparent font-mono text-[12.5px] leading-relaxed outline-none placeholder:text-faint"
            />
            <button
              type="button"
              formNoValidate
              onClick={() => {
                const fd = new FormData();
                startTransition(() => proposeAction(fd));
              }}
              disabled={proposing}
              className="t mt-1 rounded-full text-[12px] text-lime-strong hover:text-lime disabled:opacity-40"
            >
              {proposing ? "Prehľadávam register…" : "✦ Nechať Anfair navrhnúť ciele"}
            </button>
          </div>
        )}
      </div>

      {state && (
        <p
          role="status"
          className={`rise mt-3 px-3 text-[13px] leading-relaxed ${
            state.ok ? "text-verify" : "text-danger"
          }`}
        >
          {state.message}
        </p>
      )}
    </form>
  );
}

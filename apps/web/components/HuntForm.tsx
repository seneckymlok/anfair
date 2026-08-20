"use client";

/** The hunt entry point: two paths that stay separate on purpose.
 *
 * A described hunt goes through HuntFlow, which resolves it into criteria and
 * asks about whatever the prompt left open before spending anything. A pasted
 * list of targets skips all of that — the companies are already named, so
 * there is nothing to clarify and nothing to select from the pool.
 */

import { startTransition, useActionState, useEffect, useState } from "react";
import { proposeTargets, runHunt, type ActionState } from "@/app/actions";
import { HuntFlow } from "@/components/HuntFlow";

export function HuntForm() {
  const [state, action, pending] = useActionState<ActionState | null, FormData>(
    runHunt,
    null,
  );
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

  function run(prompt: string, criteria: Record<string, unknown>) {
    const fd = new FormData();
    fd.set("prompt", prompt);
    fd.set("criteria", JSON.stringify(criteria));
    startTransition(() => action(fd));
  }

  return (
    <div className="w-full max-w-2xl">
      <HuntFlow onRun={run} running={pending} />

      {/* ── explicit targets ── */}
      <div className="mt-3 px-1">
        <button
          type="button"
          onClick={() => setShowTargets(!showTargets)}
          aria-expanded={showTargets}
          className="t text-[12.5px] text-muted hover:text-ink"
        >
          {showTargets ? "− Skryť vlastné ciele" : "+ Vložiť vlastné ciele"}
        </button>
      </div>

      {showTargets && (
        <form action={action} className="mt-2 rounded-2xl border border-edge bg-surface px-4 py-3.5">
          <input type="hidden" name="prompt" value="vlastné ciele" />
          <textarea
            name="targets"
            rows={3}
            value={targetsText}
            onChange={(e) => setTargetsText(e.target.value)}
            aria-label="Vlastné ciele"
            placeholder={"SK;46706305;https://www.dedoles.sk;Dedoles\nSK;31333532;https://www.eset.sk;ESET"}
            className="w-full resize-none bg-transparent font-mono text-[12.5px] leading-relaxed outline-none placeholder:text-muted"
          />
          <div className="mt-2 flex items-center gap-3">
            <button
              disabled={pending || !targetsText.trim()}
              className="t rounded-full bg-ink px-3.5 py-1.5 text-[12.5px] font-medium text-bg hover:bg-white disabled:opacity-40"
            >
              {pending ? "…" : "Preskúmať tieto firmy"}
            </button>
            <button
              type="button"
              formNoValidate
              onClick={() => startTransition(() => proposeAction(new FormData()))}
              disabled={proposing}
              className="t text-[12.5px] text-lime-strong hover:text-lime disabled:opacity-40"
            >
              {proposing ? "Prehľadávam register…" : "✦ Nechať Anfair navrhnúť ciele"}
            </button>
          </div>
        </form>
      )}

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
    </div>
  );
}

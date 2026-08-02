"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { supabaseBrowser } from "@/lib/supabase/client";
import { Wordmark } from "@/components/Logo";

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const supabase = supabaseBrowser();
    const { error } =
      mode === "signin"
        ? await supabase.auth.signInWithPassword({ email, password })
        : await supabase.auth.signUp({ email, password });
    setBusy(false);
    if (error) {
      setError(error.message);
      return;
    }
    router.push("/app");
    router.refresh();
  }

  return (
    <main className="flex min-h-screen flex-col items-center justify-center px-6">
      <div className="w-full max-w-sm text-center">
        <div className="flex justify-center">
          <Wordmark height={30} />
        </div>
        <h1 className="mt-6 font-serif text-4xl leading-tight tracking-tight">
          The unfair advantage.
        </h1>
        <p className="mx-auto mt-3 max-w-xs text-[14px] leading-relaxed text-muted">
          Verified registry facts. Detected ad waste. Outreach that cannot
          hallucinate.
        </p>

        <form onSubmit={submit} className="mt-10 space-y-3 text-left">
          <input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@agency.sk"
            className="t w-full rounded-xl border border-edge bg-surface px-4 py-3 text-[14px] outline-none placeholder:text-faint focus:border-edge-2"
          />
          <input
            type="password"
            required
            minLength={8}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="password"
            className="t w-full rounded-xl border border-edge bg-surface px-4 py-3 text-[14px] outline-none placeholder:text-faint focus:border-edge-2"
          />
          {error && (
            <p className="rise px-1 text-[13px] text-danger" role="alert">
              {error}
            </p>
          )}
          <button
            type="submit"
            disabled={busy}
            className="t w-full rounded-xl bg-ink px-4 py-3 text-[14px] font-semibold text-bg hover:bg-white disabled:opacity-40"
          >
            {busy ? "…" : mode === "signin" ? "Sign in" : "Create account"}
          </button>
        </form>

        <button
          onClick={() => setMode(mode === "signin" ? "signup" : "signin")}
          className="t mt-6 text-[13px] text-faint hover:text-ink"
        >
          {mode === "signin"
            ? "New here? Create an account"
            : "Already registered? Sign in"}
        </button>
      </div>
    </main>
  );
}

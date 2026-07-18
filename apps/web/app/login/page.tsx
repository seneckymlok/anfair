"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { supabaseBrowser } from "@/lib/supabase/client";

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
    router.push("/");
    router.refresh();
  }

  return (
    <main className="flex min-h-screen items-center justify-center px-6">
      <div className="w-full max-w-sm">
        <p className="font-mono text-xs uppercase tracking-[0.3em] text-acid">
          Anfair
        </p>
        <h1 className="mt-3 text-4xl font-extrabold tracking-tight">
          The unfair
          <br />
          advantage.
        </h1>
        <p className="mt-2 text-sm text-muted">
          Registry-verified leads. Ad-waste signals. Outreach that can&apos;t
          hallucinate.
        </p>

        <form onSubmit={submit} className="mt-10 space-y-3">
          <input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@agency.sk"
            className="w-full border border-line bg-panel px-4 py-3 font-mono text-sm outline-none transition-colors focus:border-acid"
          />
          <input
            type="password"
            required
            minLength={8}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="password"
            className="w-full border border-line bg-panel px-4 py-3 font-mono text-sm outline-none transition-colors focus:border-acid"
          />
          {error && (
            <p className="font-mono text-xs text-danger" role="alert">
              {error}
            </p>
          )}
          <button
            type="submit"
            disabled={busy}
            className="w-full bg-acid px-4 py-3 text-sm font-bold uppercase tracking-widest text-black transition-opacity hover:opacity-85 disabled:opacity-40"
          >
            {busy ? "…" : mode === "signin" ? "Sign in" : "Create account"}
          </button>
        </form>

        <button
          onClick={() => setMode(mode === "signin" ? "signup" : "signin")}
          className="mt-6 font-mono text-xs text-muted underline-offset-4 hover:text-acid hover:underline"
        >
          {mode === "signin"
            ? "New here? Create an account"
            : "Already registered? Sign in"}
        </button>
      </div>
    </main>
  );
}

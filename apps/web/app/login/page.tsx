"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { supabaseBrowser } from "@/lib/supabase/client";
import { Wordmark } from "@/components/Logo";

// Where a bare username lives. One place, so the login form and
// scripts/pridaj-clena.sql cannot drift apart.
const TEAM_DOMAIN = "stproject.eu";

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [identity, setIdentity] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // The team signs in with a name, not an address. Supabase Auth has no
  // concept of a username, so the address is derived here and never typed:
  // "janka" becomes janka@stproject.eu.
  //
  // An input containing "@" is passed through untouched, which is what keeps
  // the owner's own account reachable -- it is a gmail address and would be
  // mangled by appending anything.
  function toEmail(input: string) {
    const value = input.trim().toLowerCase();
    return value.includes("@") ? value : `${value}@${TEAM_DOMAIN}`;
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const email = toEmail(identity);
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
            type="text"
            required
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck={false}
            autoComplete="username"
            value={identity}
            onChange={(e) => setIdentity(e.target.value)}
            placeholder="meno"
            className="t w-full rounded-xl border border-edge bg-surface px-4 py-3 text-[14px] outline-none placeholder:text-faint focus:border-edge-2"
          />
          <input
            type="password"
            required
            minLength={8}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="heslo"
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
            {busy ? "…" : mode === "signin" ? "Prihlásiť sa" : "Vytvoriť účet"}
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

import { supabaseServer } from "@/lib/supabase/server";

const ORCHESTRATOR_URL = process.env.ORCHESTRATOR_URL ?? "http://127.0.0.1:8000";

/** Server-side proxy to the FastAPI orchestrator. The browser never talks to
 * it directly — server actions forward the caller's Supabase access token, so
 * the orchestrator does its own JWT verification and org resolution. */
export async function orchestratorFetch(path: string, init?: RequestInit) {
  const supabase = await supabaseServer();
  const {
    data: { session },
  } = await supabase.auth.getSession();
  if (!session) throw new Error("not signed in");

  const resp = await fetch(`${ORCHESTRATOR_URL}${path}`, {
    ...init,
    headers: {
      Authorization: `Bearer ${session.access_token}`,
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    cache: "no-store",
  });
  const body = await resp.json().catch(() => ({}));
  return { status: resp.status, body };
}

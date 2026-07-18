"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { orchestratorFetch } from "@/lib/orchestrator";
import { supabaseServer } from "@/lib/supabase/server";

export type ActionState = {
  ok: boolean;
  message: string;
  detail?: unknown;
};

function slugify(name: string): string {
  return name
    .toLowerCase()
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/(^-|-$)/g, "")
    .slice(0, 40);
}

/** Onboarding: one security-definer RPC creates the org + owner membership
 * atomically (raw inserts 403 under RLS for a brand-new org — see
 * supabase/migrations/0008_org_bootstrap_fix.sql). */
export async function createOrganization(
  _prev: ActionState | null,
  formData: FormData,
): Promise<ActionState> {
  const name = String(formData.get("name") ?? "").trim();
  if (name.length < 2) return { ok: false, message: "Name the agency first." };

  const supabase = await supabaseServer();
  const slug = slugify(name);
  let { error } = await supabase.rpc("create_organization", {
    p_name: name,
    p_slug: slug,
  });
  // Two agencies can share a display name; slugs cannot. Retry once with a
  // random suffix instead of surfacing a "duplicate key" error to the user.
  if (error && /duplicate key|unique/i.test(error.message)) {
    ({ error } = await supabase.rpc("create_organization", {
      p_name: name,
      p_slug: `${slug}-${Math.random().toString(36).slice(2, 6)}`,
    }));
  }
  if (error) return { ok: false, message: error.message };
  redirect("/");
}

type Target = { country: string; ico: string; url?: string; name?: string };

/** One target per line: COUNTRY;ICO[;URL[;NAME]]  e.g.
 *  SK;46706305;https://www.dedoles.sk;Dedoles */
function parseTargets(text: string): { targets: Target[]; bad: string[] } {
  const targets: Target[] = [];
  const bad: string[] = [];
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    if (!line) continue;
    const [country, ico, url, name] = line.split(";").map((p) => p?.trim());
    if (!/^(SK|CZ)$/i.test(country ?? "") || !/^\d{6,10}$/.test(ico ?? "")) {
      bad.push(line);
      continue;
    }
    targets.push({
      country: country.toUpperCase(),
      ico,
      ...(url ? { url } : {}),
      ...(name ? { name } : {}),
    });
  }
  return { targets, bad };
}

export async function runHunt(
  _prev: ActionState | null,
  formData: FormData,
): Promise<ActionState> {
  const prompt = String(formData.get("prompt") ?? "").trim();
  const { targets, bad } = parseTargets(String(formData.get("targets") ?? ""));

  if (prompt.length < 3) return { ok: false, message: "Describe what you're hunting for." };
  if (bad.length > 0)
    return {
      ok: false,
      message: `Unparseable target line(s): ${bad.join(" | ")} — expected COUNTRY;ICO;URL;NAME`,
    };
  if (targets.length === 0) return { ok: false, message: "Add at least one target." };

  const { status, body } = await orchestratorFetch("/orchestrate", {
    method: "POST",
    body: JSON.stringify({ prompt, targets }),
  });

  if (status === 402)
    return { ok: false, message: "Out of Hunter Credits. Top up to keep hunting." };
  if (status === 503)
    return { ok: false, message: "The AI engine isn't configured yet (missing API key)." };
  if (status !== 200)
    return { ok: false, message: `Engine error (${status}).`, detail: body };

  revalidatePath("/");
  const enqueued = Object.entries(body.jobs_enqueued as Record<string, number>)
    .map(([k, v]) => `${k}×${v}`)
    .join(", ");
  return {
    ok: true,
    message: `Lens “${body.lens_name}” matched — ${body.leads_created} lead(s), jobs: ${enqueued || "none"}. Balance: ${body.credit_balance} cr.`,
    detail: body,
  };
}

export async function draftLead(
  _prev: ActionState | null,
  formData: FormData,
): Promise<ActionState> {
  const leadId = String(formData.get("lead_id") ?? "");
  if (!leadId) return { ok: false, message: "No lead." };

  const { status, body } = await orchestratorFetch(`/leads/${leadId}/draft`, {
    method: "POST",
  });

  if (status === 402)
    return { ok: false, message: "Out of Hunter Credits. Top up to keep drafting." };
  if (status === 503)
    return { ok: false, message: "The AI engine isn't configured yet (missing API key)." };
  if (status !== 200)
    return { ok: false, message: `Draft failed (${status}).`, detail: body };

  revalidatePath("/");
  return { ok: true, message: "Draft ready.", detail: body };
}

export async function signOut() {
  const supabase = await supabaseServer();
  await supabase.auth.signOut();
  redirect("/login");
}

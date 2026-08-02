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
  redirect("/app");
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

  const { status, body } = await orchestratorFetch("/orchestrate", {
    method: "POST",
    // No targets pasted -> the engine selects them from the registry pool
    // using the criteria parsed out of the prompt.
    body: JSON.stringify(
      targets.length > 0 ? { prompt, targets } : { prompt },
    ),
  });

  if (status === 402)
    return { ok: false, message: "Out of Hunter Credits. Top up to keep hunting." };
  if (status === 503)
    return { ok: false, message: "The AI engine isn't configured yet (missing API key)." };
  // The engine's 422s carry a human-readable reason (no matching companies,
  // no lens for the parsed persona, ...) — always relay it.
  if (status === 422 && typeof body?.detail?.message === "string")
    return { ok: false, message: body.detail.message };
  if (status !== 200)
    return { ok: false, message: `Engine error (${status}).`, detail: body };

  revalidatePath("/app");
  const enqueued = Object.entries(body.jobs_enqueued as Record<string, number>)
    .map(([k, v]) => `${k}×${v}`)
    .join(", ");
  const found = body.auto_selected
    ? ` Found: ${(body.selected_companies as string[]).slice(0, 5).join(", ")}${body.selected_companies.length > 5 ? "…" : ""}.`
    : "";
  return {
    ok: true,
    message: `Lens “${body.lens_name}” matched — ${body.leads_created} lead(s), jobs: ${enqueued || "none"}.${found} Balance: ${body.credit_balance} cr.`,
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

  revalidatePath("/app");
  return { ok: true, message: "Draft ready.", detail: body };
}

const LEAD_TRANSITIONS: Record<string, string[]> = {
  new: ["contacted", "do_not_contact"],
  queued: ["contacted", "do_not_contact"],
  needs_manual_review: ["contacted", "do_not_contact"],
  contacted: ["replied", "lost", "do_not_contact"],
  replied: ["interested", "lost", "do_not_contact"],
  interested: ["won", "lost", "do_not_contact"],
  won: [],
  lost: ["contacted"],
  do_not_contact: [],
};

/** One pipeline step: update the lead, append the immutable event, and mirror
 * do_not_contact into the org's suppression registry (the dispatcher refuses
 * DNC companies before spending a single credit). */
export async function updateLeadStatus(
  _prev: ActionState | null,
  formData: FormData,
): Promise<ActionState> {
  const leadId = String(formData.get("lead_id") ?? "");
  const toStatus = String(formData.get("to_status") ?? "");
  const note = String(formData.get("note") ?? "").trim() || null;

  const supabase = await supabaseServer();
  const { data: lead } = await supabase
    .from("leads")
    .select("id, org_id, company_id, status")
    .eq("id", leadId)
    .maybeSingle();
  if (!lead) return { ok: false, message: "Lead not found." };
  if (!LEAD_TRANSITIONS[lead.status]?.includes(toStatus))
    return { ok: false, message: `Can't move ${lead.status} → ${toStatus}.` };

  const { error } = await supabase
    .from("leads")
    .update({ status: toStatus, updated_at: new Date().toISOString() })
    .eq("id", leadId);
  if (error) return { ok: false, message: error.message };

  const {
    data: { user },
  } = await supabase.auth.getUser();
  await supabase.from("lead_events").insert({
    lead_id: leadId,
    org_id: lead.org_id,
    actor_user_id: user?.id,
    from_status: lead.status,
    to_status: toStatus,
    note,
  });

  if (toStatus === "do_not_contact") {
    await supabase.from("do_not_contact").insert({
      org_id: lead.org_id,
      company_id: lead.company_id,
      reason: note ?? "marked from pipeline",
    });
  }

  revalidatePath("/app");
  return { ok: true, message: `Moved to ${toStatus.replaceAll("_", " ")}.` };
}

/** SOURCE gear, user-facing half: Anfair proposes its own targets from the
 * ingested registry pool — fresh SK companies the org has never touched. */
export async function proposeTargets(
  _prev: ActionState | null,
  _formData: FormData,
): Promise<ActionState> {
  const supabase = await supabaseServer();
  const { data: membership } = await supabase
    .from("organization_members")
    .select("org_id")
    .limit(1)
    .maybeSingle();
  if (!membership) return { ok: false, message: "No organization." };

  const [{ data: leadCompanies }, { data: dncCompanies }] = await Promise.all([
    supabase.from("leads").select("company_id").eq("org_id", membership.org_id),
    supabase
      .from("do_not_contact")
      .select("company_id")
      .eq("org_id", membership.org_id),
  ]);
  const exclude = new Set(
    [...(leadCompanies ?? []), ...(dncCompanies ?? [])].map(
      (r) => r.company_id,
    ),
  );

  const { data: pool } = await supabase
    .from("companies")
    .select("id, ico, name")
    .eq("source", "registeruz_ingest")
    .eq("country", "SK")
    .not("name", "ilike", "%likvid%")
    .not("name", "ilike", "%konkurz%")
    .order("updated_at", { ascending: false })
    .limit(50);

  const fresh = (pool ?? []).filter((c) => !exclude.has(c.id)).slice(0, 10);
  if (fresh.length === 0)
    return {
      ok: false,
      message: "The pool has nothing new for you yet — the ingest is still growing.",
    };

  return {
    ok: true,
    message: `Proposed ${fresh.length} companies you've never touched.`,
    detail: fresh.map((c) => `SK;${c.ico};;${c.name}`).join("\n"),
  };
}

export async function signOut() {
  const supabase = await supabaseServer();
  await supabase.auth.signOut();
  redirect("/login");
}

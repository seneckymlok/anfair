"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { orchestratorFetch } from "@/lib/orchestrator";
import { supabaseServer } from "@/lib/supabase/server";
import {
  fetchCallCategories,
  fetchNextCall,
  fetchScoreboard,
  type CallCard,
  type CallCategory,
  type Score,
} from "@/lib/calls";

export type ActionState = {
  ok: boolean;
  message: string;
  detail?: unknown;
};

/** Redraw the rail as well as the page.
 *
 * The credit balance moved into (app)/layout.tsx, and Next keeps a shared
 * layout mounted across navigations under it -- which is exactly what makes
 * moving between pages fast, and exactly what would leave the pill showing a
 * balance from before the hunt that just spent it. Anything that can move the
 * wallet says so here. Every route under the layout is force-dynamic, so
 * revalidating the whole tree costs nothing that was being cached anyway.
 */
function revalidateShell() {
  revalidatePath("/", "layout");
}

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
  if (name.length < 2)
    return { ok: false, message: "Najprv zadajte názov agentúry." };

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

  if (prompt.length < 3)
    return { ok: false, message: "Popíšte, koho hľadáte." };
  if (bad.length > 0)
    return {
      ok: false,
      message: `Nečitateľné riadky cieľov: ${bad.join(" | ")} (očakávam KRAJINA;IČO;URL;NÁZOV)`,
    };

  // Criteria confirmed in the clarify step travel back verbatim, so the engine
  // does not re-parse the prompt (which would charge a second time and could
  // resolve differently than what the user just agreed to).
  const rawCriteria = String(formData.get("criteria") ?? "");
  let criteria: unknown = undefined;
  if (rawCriteria) {
    try {
      criteria = JSON.parse(rawCriteria);
    } catch {
      return { ok: false, message: "Kritériá sa nepodarilo prečítať." };
    }
  }

  const { status, body } = await orchestratorFetch("/orchestrate", {
    method: "POST",
    // No targets pasted -> the engine selects them from the registry pool
    // using the criteria parsed out of the prompt.
    body: JSON.stringify({
      prompt,
      ...(targets.length > 0 ? { targets } : {}),
      ...(criteria ? { criteria } : {}),
    }),
  });

  if (status === 402)
    return {
      ok: false,
      message: "Došli vám kredity. Dobite si ich a pokračujte.",
    };
  if (status === 503)
    return {
      ok: false,
      message: "AI engine nie je nakonfigurovaný (chýba API kľúč).",
    };
  // The engine's 422s carry a human-readable reason (no matching companies,
  // no lens for the parsed persona, ...) — always relay it.
  if (status === 422 && typeof body?.detail?.message === "string")
    return { ok: false, message: body.detail.message };
  if (status !== 200)
    return { ok: false, message: `Chyba enginu (${status}).`, detail: body };

  revalidatePath("/app");
  revalidateShell();
  const n = body.leads_created as number;
  const asked = (body.requested_count as number | null) ?? n;
  const pool = body.pool_matches as number | null;
  const noun = (k: number) => (k === 1 ? "firma" : k < 5 ? "firmy" : "firiem");

  // "Here are your five" and "these five are everything I have" look identical
  // in a list, and the difference is the whole answer. A hunt for realitné
  // agentúry once returned three property landlords because the pool held
  // exactly three companies in that sector; saying so is the honest version.
  const thin =
    pool !== null && pool <= asked
      ? ` Toto je všetko, čo fond pre toto zadanie má (${pool} ${noun(pool)}). Skúste širšie zadanie alebo počkajte, kým databáza narastie.`
      : "";

  return {
    ok: true,
    message: `Prieskum beží: ${n} ${noun(n)} v hĺbkovej kontrole. Výsledky sa objavia postupne nižšie.${thin} Zostatok: ${body.credit_balance} kr.`,
    detail: body,
  };
}

export async function draftLead(
  _prev: ActionState | null,
  formData: FormData,
): Promise<ActionState> {
  const leadId = String(formData.get("lead_id") ?? "");
  if (!leadId) return { ok: false, message: "Chýba lead." };

  const { status, body } = await orchestratorFetch(`/leads/${leadId}/draft`, {
    method: "POST",
  });

  if (status === 402)
    return {
      ok: false,
      message: "Došli vám kredity. Dobite si ich a pokračujte.",
    };
  if (status === 503)
    return {
      ok: false,
      message: "AI engine nie je nakonfigurovaný (chýba API kľúč).",
    };
  // 202: the letter is queued, the worker writes it, the page polls it in.
  if (status !== 202 && status !== 200)
    return {
      ok: false,
      message: `Návrh listu zlyhal (${status}).`,
      detail: body,
    };

  revalidatePath("/app");
  revalidateShell();
  return { ok: true, message: "List sa píše.", detail: body };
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
  if (!lead) return { ok: false, message: "Lead sa nenašiel." };
  if (!LEAD_TRANSITIONS[lead.status]?.includes(toStatus))
    return {
      ok: false,
      message: `Presun ${lead.status} → ${toStatus} nie je možný.`,
    };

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
  return { ok: true, message: "Stav aktualizovaný." };
}

/** The sender identity every draft is signed with. Stored on the
 * organization (org_update restricts writes to owner/admin), never generated:
 * the drafting model is forbidden from inventing a name, and the signature is
 * attached by the orchestrator from exactly these values. */
export async function saveSenderIdentity(
  _prev: ActionState | null,
  formData: FormData,
): Promise<ActionState> {
  const supabase = await supabaseServer();
  const { data: membership } = await supabase
    .from("organization_members")
    .select("org_id")
    .limit(1)
    .maybeSingle();
  if (!membership) return { ok: false, message: "Chýba organizácia." };

  const field = (name: string) => {
    const value = String(formData.get(name) ?? "").trim();
    return value.length > 0 ? value.slice(0, 300) : null;
  };

  const senderName = field("sender_name");
  if (!senderName)
    return { ok: false, message: "Meno odosielateľa je povinné." };

  const email = field("sender_email");
  if (email && !/^[^@\s]+@[^@\s.]+\.[^@\s]+$/.test(email))
    return { ok: false, message: "E-mailová adresa nemá platný tvar." };

  const { error } = await supabase
    .from("organizations")
    .update({
      sender_name: senderName,
      sender_role: field("sender_role"),
      agency_name: field("agency_name"),
      services_description: field("services_description"),
      sender_email: email,
      sender_phone: field("sender_phone"),
      sender_website: field("sender_website"),
    })
    .eq("id", membership.org_id);
  if (error) return { ok: false, message: error.message };

  revalidatePath("/nastavenia");
  revalidatePath("/app");
  return { ok: true, message: "Podpis uložený. Nové listy ho už budú niesť." };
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
  if (!membership) return { ok: false, message: "Chýba organizácia." };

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
      message:
        "V registri zatiaľ nie je nič nové. Databáza sa priebežne rozširuje.",
    };

  return {
    ok: true,
    message: `Navrhnutých ${fresh.length} firiem, ktoré ste ešte neoslovili.`,
    detail: fresh.map((c) => `SK;${c.ico};;${c.name}`).join("\n"),
  };
}

export async function signOut() {
  const supabase = await supabaseServer();
  await supabase.auth.signOut();
  redirect("/login");
}

// ─────────────────────────────── Stráže ───────────────────────────────
// A watch is a hunt that outlives the session. Creating one goes through the
// orchestrator because the sentence still has to be parsed into criteria by
// the same call a hunt uses; pausing and deleting are plain rows the org owns,
// so they go straight to Postgres under RLS.

export async function createWatch(
  _prev: ActionState | null,
  formData: FormData,
): Promise<ActionState> {
  const prompt = String(formData.get("prompt") ?? "").trim();
  const cap = Number(formData.get("max_leads_per_day") ?? 5);

  if (prompt.length < 3)
    return { ok: false, message: "Napíšte, čo má stráž sledovať." };
  if (!Number.isFinite(cap) || cap < 1 || cap > 25)
    return { ok: false, message: "Denný strop musí byť medzi 1 a 25." };

  const { status, body } = await orchestratorFetch("/watches", {
    method: "POST",
    body: JSON.stringify({ prompt, max_leads_per_day: cap }),
  });

  if (status === 402)
    return { ok: false, message: "Nedostatok kreditov na vytvorenie stráže." };
  if (status === 503)
    return {
      ok: false,
      message: "Motor zatiaľ nemá nastavený jazykový model.",
    };
  if (status === 422 && typeof body?.detail?.message === "string")
    return { ok: false, message: body.detail.message };
  if (status !== 201)
    return {
      ok: false,
      message: `Stráž sa nepodarilo vytvoriť (${status}).`,
      detail: body,
    };

  revalidatePath("/app");
  return {
    ok: true,
    message: `Stráž beží. Šošovka „${body.lens_name}", najviac ${body.max_leads_per_day} leadov denne.`,
  };
}

export async function setWatchStatus(
  _prev: ActionState | null,
  formData: FormData,
): Promise<ActionState> {
  const id = String(formData.get("watch_id") ?? "");
  const to = String(formData.get("to_status") ?? "");
  if (!["active", "paused"].includes(to))
    return { ok: false, message: "Neplatný stav stráže." };

  const supabase = await supabaseServer();
  const { error } = await supabase
    .from("watches")
    .update({ status: to, updated_at: new Date().toISOString() })
    .eq("id", id);
  if (error) return { ok: false, message: error.message };

  revalidatePath("/app");
  return {
    ok: true,
    message: to === "paused" ? "Stráž pozastavená." : "Stráž beží.",
  };
}

export async function deleteWatch(
  _prev: ActionState | null,
  formData: FormData,
): Promise<ActionState> {
  const id = String(formData.get("watch_id") ?? "");
  const supabase = await supabaseServer();
  // Leads keep their watch_id as null (on delete set null): deleting the rule
  // must never delete the work it already produced.
  const { error } = await supabase.from("watches").delete().eq("id", id);
  if (error) return { ok: false, message: error.message };

  revalidatePath("/app");
  return {
    ok: true,
    message: "Stráž zmazaná. Leady, ktoré priniesla, zostávajú.",
  };
}

/** The pinned note: overwritable by design. The durable record of what was
 * known when lives in lead_events, so editing this cannot rewrite history. */
export async function savePinnedNote(
  _prev: ActionState | null,
  formData: FormData,
): Promise<ActionState> {
  const leadId = String(formData.get("lead_id") ?? "");
  // Empty clears the pin rather than storing an empty string, so the UI can
  // treat "no pinned note" as one condition instead of two.
  const note = String(formData.get("note") ?? "").trim() || null;

  const supabase = await supabaseServer();
  const { error } = await supabase
    .from("leads")
    .update({ notes: note, updated_at: new Date().toISOString() })
    .eq("id", leadId);
  if (error) return { ok: false, message: error.message };

  revalidatePath("/kniha");
  return {
    ok: true,
    message: note ? "Poznámka pripnutá." : "Poznámka odopnutá.",
  };
}

/** A note with no status change — "called, they said try again in a month" is
 * a fact about a lead whose stage did not move. 0033 made to_status nullable
 * precisely so this no longer has to pretend to be a transition. */
export async function addLeadNote(
  _prev: ActionState | null,
  formData: FormData,
): Promise<ActionState> {
  const leadId = String(formData.get("lead_id") ?? "");
  const note = String(formData.get("note") ?? "").trim();
  if (!note) return { ok: false, message: "Poznámka je prázdna." };

  const supabase = await supabaseServer();
  const { data: lead } = await supabase
    .from("leads")
    .select("id, org_id")
    .eq("id", leadId)
    .maybeSingle();
  if (!lead) return { ok: false, message: "Lead sa nenašiel." };

  const {
    data: { user },
  } = await supabase.auth.getUser();
  const { error } = await supabase.from("lead_events").insert({
    lead_id: leadId,
    org_id: lead.org_id,
    actor_user_id: user?.id,
    to_status: null,
    note,
  });
  if (error) return { ok: false, message: error.message };

  revalidatePath("/kniha");
  return { ok: true, message: "Poznámka pridaná." };
}

/** Label many leads at once. Each lead is validated against the same
 * transition graph as a single move — a bulk action is a convenience, never a
 * way around the rules — and leads whose current stage forbids the move are
 * reported back rather than silently skipped. */
export async function bulkUpdateStatus(
  _prev: ActionState | null,
  formData: FormData,
): Promise<ActionState> {
  const ids = String(formData.get("lead_ids") ?? "")
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
  const toStatus = String(formData.get("to_status") ?? "");
  const note = String(formData.get("note") ?? "").trim() || null;
  if (ids.length === 0) return { ok: false, message: "Nič nie je vybrané." };

  const supabase = await supabaseServer();
  const {
    data: { user },
  } = await supabase.auth.getUser();
  const { data: leads } = await supabase
    .from("leads")
    .select("id, org_id, company_id, status")
    .in("id", ids);
  if (!leads?.length) return { ok: false, message: "Leady sa nenašli." };

  const movable = leads.filter((l) =>
    LEAD_TRANSITIONS[l.status]?.includes(toStatus),
  );
  if (movable.length === 0)
    return {
      ok: false,
      message: `Ani jeden z vybraných leadov sa nedá presunúť na „${toStatus}“.`,
    };

  const { error } = await supabase
    .from("leads")
    .update({ status: toStatus, updated_at: new Date().toISOString() })
    .in(
      "id",
      movable.map((l) => l.id),
    );
  if (error) return { ok: false, message: error.message };

  await supabase.from("lead_events").insert(
    movable.map((l) => ({
      lead_id: l.id,
      org_id: l.org_id,
      actor_user_id: user?.id,
      from_status: l.status,
      to_status: toStatus,
      note,
    })),
  );

  if (toStatus === "do_not_contact") {
    await supabase.from("do_not_contact").insert(
      movable.map((l) => ({
        org_id: l.org_id,
        company_id: l.company_id,
        reason: note ?? "bulk marked from library",
      })),
    );
  }

  revalidatePath("/kniha");
  const skipped = leads.length - movable.length;
  return {
    ok: true,
    message:
      skipped > 0
        ? `Presunutých ${movable.length}, ${skipped} preskočených (ich stav to nedovoľuje).`
        : `Presunutých ${movable.length}.`,
  };
}

/** Folders are the user's own filing, so these actions do no interpreting:
 * create what was typed, add exactly what was selected, remove exactly what
 * was asked. RLS scopes every one of them to the caller's organization. */
export async function createFolder(
  _prev: ActionState | null,
  formData: FormData,
): Promise<ActionState> {
  const name = String(formData.get("name") ?? "").trim();
  if (!name) return { ok: false, message: "Názov je prázdny." };
  if (name.length > 60) return { ok: false, message: "Názov je príliš dlhý." };

  const supabase = await supabaseServer();
  const { data: membership } = await supabase
    .from("organization_members")
    .select("org_id")
    .limit(1)
    .maybeSingle();
  if (!membership) return { ok: false, message: "Organizácia sa nenašla." };

  // Appended, not sorted in: folders carry a manual order because a person's
  // filing has its own priority.
  const { data: last } = await supabase
    .from("lead_folders")
    .select("position")
    .eq("org_id", membership.org_id)
    .order("position", { ascending: false })
    .limit(1)
    .maybeSingle();

  const { data: created, error } = await supabase
    .from("lead_folders")
    .insert({
      org_id: membership.org_id,
      name,
      position: (last?.position ?? -1) + 1,
    })
    .select("id")
    .single();
  if (error) {
    if (/duplicate key|unique/i.test(error.message))
      return { ok: false, message: `Priečinok „${name}“ už existuje.` };
    return { ok: false, message: error.message };
  }

  // Created *with* companies, when it was made by dropping some onto empty
  // space. Both writes happen here so a drop cannot leave an empty folder
  // behind by getting through the first and not the second.
  const ids = String(formData.get("lead_ids") ?? "")
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
  if (ids.length) {
    const { error: fileError } = await supabase
      .from("lead_folder_items")
      .upsert(
        ids.map((lead_id) => ({ folder_id: created.id, lead_id })),
        { onConflict: "folder_id,lead_id", ignoreDuplicates: true },
      );
    if (fileError) return { ok: false, message: fileError.message };
  }

  revalidatePath("/kniha");
  return {
    ok: true,
    message: ids.length
      ? `Priečinok „${name}“ vytvorený s ${ids.length} firmami.`
      : `Priečinok „${name}“ vytvorený.`,
  };
}

export async function renameFolder(
  _prev: ActionState | null,
  formData: FormData,
): Promise<ActionState> {
  const id = String(formData.get("folder_id") ?? "");
  const name = String(formData.get("name") ?? "").trim();
  if (!name) return { ok: false, message: "Názov je prázdny." };

  const supabase = await supabaseServer();
  const { error } = await supabase
    .from("lead_folders")
    .update({ name })
    .eq("id", id);
  if (error) {
    if (/duplicate key|unique/i.test(error.message))
      return { ok: false, message: `Priečinok „${name}“ už existuje.` };
    return { ok: false, message: error.message };
  }
  revalidatePath("/kniha");
  return { ok: true, message: "Premenované." };
}

/** Deletes the folder, never the leads. The cascade drops the membership rows
 * only — a company filed in a folder that is later thrown away is still a
 * company you researched. */
export async function deleteFolder(
  _prev: ActionState | null,
  formData: FormData,
): Promise<ActionState> {
  const id = String(formData.get("folder_id") ?? "");
  const supabase = await supabaseServer();
  const { error } = await supabase.from("lead_folders").delete().eq("id", id);
  if (error) return { ok: false, message: error.message };
  revalidatePath("/kniha");
  return { ok: true, message: "Priečinok zmazaný. Firmy v ňom zostávajú." };
}

/** Defer a folder, or wake it now.
 *
 * The whole point of a wake date is that filing stops meaning "hidden
 * forever": on the day, the companies inside count as unfiled again and come
 * back to Nezaradené on their own. Nothing here moves or removes a row --
 * waking is derived on read (see 0051), so clearing the date puts the folder
 * straight back to sleep with its contents intact.
 *
 * A past date is accepted rather than rejected: "wake it on a day that has
 * gone" is a perfectly clear way to say "wake it now", and refusing it would
 * be pedantry about a field whose only job is a comparison.
 */
export async function setFolderWake(
  _prev: ActionState | null,
  formData: FormData,
): Promise<ActionState> {
  const folderId = String(formData.get("folder_id") ?? "");
  const raw = String(formData.get("wakes_at") ?? "").trim();
  if (!folderId) return { ok: false, message: "Priečinok sa nenašiel." };
  if (raw && !/^\d{4}-\d{2}-\d{2}$/.test(raw))
    return { ok: false, message: "Neplatný dátum." };

  const supabase = await supabaseServer();
  const { error } = await supabase
    .from("lead_folders")
    .update({ wakes_at: raw || null })
    .eq("id", folderId);
  if (error) return { ok: false, message: error.message };

  revalidatePath("/kniha");
  return {
    ok: true,
    message: raw ? "Priečinok je odložený." : "Odloženie zrušené.",
  };
}

export async function addLeadsToFolder(
  _prev: ActionState | null,
  formData: FormData,
): Promise<ActionState> {
  const folderId = String(formData.get("folder_id") ?? "");
  const ids = String(formData.get("lead_ids") ?? "")
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
  if (!folderId || ids.length === 0)
    return { ok: false, message: "Nič nie je vybrané." };

  const supabase = await supabaseServer();
  // Idempotent: dropping the same companies onto a folder twice is a natural
  // thing to do and must not be an error.
  const { error } = await supabase.from("lead_folder_items").upsert(
    ids.map((lead_id) => ({ folder_id: folderId, lead_id })),
    { onConflict: "folder_id,lead_id", ignoreDuplicates: true },
  );
  if (error) return { ok: false, message: error.message };

  revalidatePath("/kniha");
  return {
    ok: true,
    message:
      ids.length === 1 ? "Pridané do priečinka." : `Pridaných ${ids.length}.`,
  };
}

export async function removeLeadsFromFolder(
  _prev: ActionState | null,
  formData: FormData,
): Promise<ActionState> {
  const folderId = String(formData.get("folder_id") ?? "");
  const ids = String(formData.get("lead_ids") ?? "")
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
  if (!folderId || ids.length === 0)
    return { ok: false, message: "Nič nie je vybrané." };

  const supabase = await supabaseServer();
  const { error } = await supabase
    .from("lead_folder_items")
    .delete()
    .eq("folder_id", folderId)
    .in("lead_id", ids);
  if (error) return { ok: false, message: error.message };

  revalidatePath("/kniha");
  return { ok: true, message: "Odobrané z priečinka." };
}

export type ClarifyResult = {
  ok: boolean;
  message?: string;
  ready?: boolean;
  questions?: {
    id: string;
    header: string;
    question: string;
    multi_select: boolean;
    options: { value: string; label: string; count: number | null }[];
  }[];
  criteria?: Record<string, unknown>;
  lensName?: string;
  poolMatches?: number;
  estimate?: {
    per_company: number;
    companies: number;
    credits: number;
    scrapers: number;
  };
  balance?: number;
};

/** Resolve a prompt into criteria and ask only what is still missing.
 *
 * Called again with each round of answers: the engine decides what is still
 * open, so the client never has to model the question order itself. */
export async function clarifyHunt(
  prompt: string,
  answers: Record<string, string[]>,
  criteria?: Record<string, unknown>,
): Promise<ClarifyResult> {
  if (prompt.trim().length < 3)
    return { ok: false, message: "Popíšte, koho hľadáte." };

  const { status, body } = await orchestratorFetch("/clarify", {
    method: "POST",
    // Passing the previous round's criteria back is what keeps a multi-round
    // clarification to a single parse charge.
    body: JSON.stringify({
      prompt: prompt.trim(),
      answers,
      ...(criteria ? { criteria } : {}),
    }),
  });

  if (status === 402)
    return {
      ok: false,
      message: "Došli vám kredity. Dobite si ich a pokračujte.",
    };
  if (status === 503)
    return {
      ok: false,
      message: "AI engine nie je nakonfigurovaný (chýba API kľúč).",
    };
  if (status === 422 && typeof body?.detail?.message === "string")
    return { ok: false, message: body.detail.message };
  if (status !== 200)
    return { ok: false, message: `Chyba enginu (${status}).` };

  return {
    ok: true,
    ready: body.ready as boolean,
    questions: body.questions,
    criteria: body.criteria,
    lensName: body.lens_name as string,
    poolMatches: body.pool_matches as number,
    estimate: body.estimate,
    balance: body.credit_balance as number,
  };
}

/** Take a lead, or give it back.
 *
 * Ownership is what makes a shared pipeline divisible: without it there is no
 * "Janka's lead", so two people can call the same company on the same morning
 * and neither can be credited for the ones they win.
 *
 * Deliberately thin. Who may claim what is decided by the row-level policy in
 * migration 0040 -- a member may take an unclaimed lead or work one already
 * theirs, and cannot hand a lead to somebody else -- so re-checking it here
 * would be a second copy of the rule, free to drift from the one that
 * actually binds. A refused claim comes back as a policy error, not as a
 * check this function forgot to write.
 */
export async function claimLead(
  _prev: ActionState | null,
  formData: FormData,
): Promise<ActionState> {
  const leadId = String(formData.get("lead_id") ?? "");
  const release = String(formData.get("release") ?? "") === "1";

  const supabase = await supabaseServer();
  const {
    data: { user },
  } = await supabase.auth.getUser();
  if (!user) return { ok: false, message: "Neprihlásený." };

  const { data: lead } = await supabase
    .from("leads")
    .select("id, org_id, assigned_to")
    .eq("id", leadId)
    .maybeSingle();
  if (!lead) return { ok: false, message: "Lead sa nenašiel." };

  const { error } = await supabase
    .from("leads")
    .update({
      assigned_to: release ? null : user.id,
      updated_at: new Date().toISOString(),
    })
    .eq("id", leadId);
  // The policy's `with check` refuses a member releasing somebody else's
  // lead, which surfaces here rather than as a silent no-op.
  if (error) return { ok: false, message: error.message };

  // Recorded as an event so the history reads as one story: 0033 made
  // to_status nullable precisely so a note-only entry like this is expressible
  // without inventing a status change that did not happen.
  await supabase.from("lead_events").insert({
    lead_id: leadId,
    org_id: lead.org_id,
    actor_user_id: user.id,
    from_status: null,
    to_status: null,
    note: release ? "uvoľnil lead" : "prevzal lead",
  });

  revalidatePath("/kniha");
  revalidatePath("/app");
  return {
    ok: true,
    message: release ? "Lead uvoľnený." : "Lead je tvoj.",
  };
}

// ── the calling queue ───────────────────────────────────────────────────────

/** Re-exported so the components that already import these from here keep
 * working; the shapes and the queries themselves live in lib/calls.ts. */
export type { CallCard, CallCategory, Score } from "@/lib/calls";

/** The browser-callable wrappers. Each resolves the organisation from the
 * session rather than taking one, because everything in this file is an
 * endpoint and every argument to it is whatever the caller chose to send. */
export async function scoreboard(): Promise<Score[]> {
  const supabase = await supabaseServer();
  const org = await currentOrg(supabase);
  if (!org) return [];
  return fetchScoreboard(supabase, org);
}

export type CompanyHit = {
  id: string;
  ico: string;
  name: string;
  municipality: string | null;
  nace_code: string | null;
  website_url: string | null;
  tech_weak: boolean | null;
  has_phone: boolean;
};

/** Find one company by name or by exact ICO.
 *
 * Diacritic-insensitive, because Slovak is typed without them at least as
 * often as with them. Three characters minimum: below that everything matches
 * and the answer is noise. Backed by a trigram index over the folded name --
 * unindexed this was a sequential scan at 170ms and climbing with the pool.
 */
export async function searchCompanies(query: string): Promise<CompanyHit[]> {
  const q = query.trim();
  if (q.length < 3) return [];
  const supabase = await supabaseServer();
  const { data, error } = await supabase.rpc("search_companies", {
    p_query: q,
    p_limit: 12,
  });
  if (error) throw new Error(error.message);
  return (data as CompanyHit[] | null) ?? [];
}

export type CallPrep =
  | {
      ok: true;
      bullets: string[];
      followUpQuestion: string | null;
      creditBalance: number;
    }
  | { ok: false; message: string };

/** Two to four grounded talking points for one company, plus an optional
 * question inviting whatever the caller noticed that no scraper would catch.
 *
 * A real model call (see call_prep.py for the grounding rule), so unlike
 * companyDossier this costs credits and is fetched on request, not on every
 * hand-out -- the queue moves forty times an hour and most calls need only
 * the free static reasons already on the card.
 *
 * `extraContext`, when passed, is the caller's own observation from looking
 * at the site or its socials just now -- a second real call that folds it in,
 * never treated as a measurement Anfair itself made. */
export async function suggestCallBullets(
  companyId: string,
  extraContext?: string,
): Promise<CallPrep> {
  const { status, body } = await orchestratorFetch(
    `/companies/${companyId}/call-prep`,
    {
      method: "POST",
      body: JSON.stringify({ extra_context: extraContext || null }),
    },
  );
  if (status === 402)
    return {
      ok: false,
      message: "Došli vám kredity. Dobite si ich a pokračujte.",
    };
  if (status === 404) return { ok: false, message: "Firma sa nenašla." };
  if (status !== 200)
    return { ok: false, message: `Chyba enginu (${status}).` };
  // Charged, so the rail's pill is now behind by three credits.
  revalidateShell();
  return {
    ok: true,
    bullets: (body.bullets as string[]) ?? [],
    followUpQuestion: (body.follow_up_question as string | null) ?? null,
    creditBalance: body.credit_balance as number,
  };
}

/** Everything already gathered about one company. Fetches nothing new and
 * charges nothing -- the instant half of an analysis. */
export async function companyDossier(companyId: string) {
  const supabase = await supabaseServer();
  const { data, error } = await supabase.rpc("company_dossier", {
    p_company: companyId,
  });
  if (error) throw new Error(error.message);
  return data as unknown;
}

async function currentOrg(
  supabase: Awaited<ReturnType<typeof supabaseServer>>,
) {
  const { data } = await supabase
    .from("organization_members")
    .select("org_id")
    .limit(1)
    .maybeSingle();
  return data?.org_id as string | undefined;
}

/** The next company to ring, reserved for the caller.
 *
 * The picking and the reserving happen inside one SQL function on purpose:
 * between a select and an insert, two people can be handed the same company,
 * and a shared pool where both ring the same business on the same morning is
 * the specific embarrassment this design exists to avoid. See migration 0042.
 */
export async function nextCall(
  division?: string | null,
): Promise<CallCard | null> {
  const supabase = await supabaseServer();
  const org = await currentOrg(supabase);
  if (!org) return null;
  return fetchNextCall(supabase, org, division);
}

/** Divisions worth offering as a filter.
 *
 * Counted over the callable pool rather than the whole one, so a chip never
 * advertises a number that vanishes when pressed, and never offers a trade
 * with nobody left to ring. Divisions this app has no readable name for are
 * dropped by the caller: an option reading "NACE 25" asks somebody to know the
 * classification, which is the opposite of making the screen simple.
 */
export async function callCategories(): Promise<CallCategory[]> {
  const supabase = await supabaseServer();
  const org = await currentOrg(supabase);
  if (!org) return [];
  return fetchCallCategories(supabase, org);
}

/** What came of a call.
 *
 * Three outcomes, and only one of them creates anything. "Nobody answered" is
 * deliberately not a rejection -- the company comes back in two days, up to
 * three times -- because treating an unanswered phone as a no would burn the
 * pool at the speed of people's lunch breaks.
 */
export async function recordCall(
  _prev: ActionState | null,
  formData: FormData,
): Promise<ActionState> {
  const attemptId = String(formData.get("attempt_id") ?? "");
  const companyId = String(formData.get("company_id") ?? "");
  const outcome = String(formData.get("outcome") ?? "");
  const note = String(formData.get("note") ?? "").trim() || null;

  if (!["no_answer", "not_interested", "interested"].includes(outcome))
    return { ok: false, message: "Neznámy výsledok hovoru." };

  const supabase = await supabaseServer();
  const {
    data: { user },
  } = await supabase.auth.getUser();
  const org = await currentOrg(supabase);
  if (!user || !org) return { ok: false, message: "Neprihlásená." };

  const { error } = await supabase
    .from("call_attempts")
    .update({ outcome, note, settled_at: new Date().toISOString() })
    .eq("id", attemptId);
  if (error) return { ok: false, message: error.message };

  if (outcome === "not_interested") {
    // A person said no. That is an answer about the company, not about this
    // call, so it belongs where every other part of the product looks before
    // contacting anybody.
    await supabase.from("do_not_contact").insert({
      org_id: org,
      company_id: companyId,
      reason: note ?? "odmietli po telefóne",
    });
  }

  if (outcome === "interested") {
    // Only interest creates a lead. Making one for every dial would fill the
    // book with companies nobody spoke to and break the one thing it is good
    // at -- being a list of real prospects.
    const { data: lead } = await supabase
      .from("leads")
      .insert({
        org_id: org,
        company_id: companyId,
        status: "interested",
        assigned_to: user.id,
        priority_score: 0,
        signals: {},
      })
      .select("id")
      .maybeSingle();
    if (lead) {
      await supabase.from("lead_events").insert({
        lead_id: lead.id,
        org_id: org,
        actor_user_id: user.id,
        from_status: null,
        to_status: "interested",
        note: note ?? "prejavili záujem po telefóne",
      });
    }
  }

  revalidatePath("/volat");
  revalidatePath("/moje");
  return { ok: true, message: "Zapísané." };
}

/** The client landed. The one moment this whole queue exists to reach. */
export async function markWon(
  _prev: ActionState | null,
  formData: FormData,
): Promise<ActionState> {
  const leadId = String(formData.get("lead_id") ?? "");
  const supabase = await supabaseServer();
  const {
    data: { user },
  } = await supabase.auth.getUser();
  if (!user) return { ok: false, message: "Neprihlásená." };

  const { data: lead } = await supabase
    .from("leads")
    .select("id, org_id, status")
    .eq("id", leadId)
    .maybeSingle();
  if (!lead) return { ok: false, message: "Lead sa nenašiel." };

  const { error } = await supabase
    .from("leads")
    .update({ status: "won", updated_at: new Date().toISOString() })
    .eq("id", leadId);
  if (error) return { ok: false, message: error.message };

  await supabase.from("lead_events").insert({
    lead_id: leadId,
    org_id: lead.org_id,
    actor_user_id: user.id,
    from_status: lead.status,
    to_status: "won",
    note: "získaný klient",
  });

  revalidatePath("/moje");
  return { ok: true, message: "🎉 Klient!" };
}

/** Remove a lead entirely.
 *
 * Needed because the pipeline now creates leads from phone calls, and a call
 * that was a mistake, a test or a wrong number leaves a row that no status
 * honestly describes. `lost` means somebody said no; `do_not_contact` means
 * never approach them again. Neither is true of a lead that should not exist.
 *
 * Everything hanging off it goes with it -- events, jobs, drafts, folder
 * membership -- by the cascades already declared on those tables. The company
 * itself is untouched and returns to the calling queue, which is the point:
 * a mistaken lead should not quietly retire a business from the pool.
 *
 * Who may delete what is the policy from 0040: a member can only remove a
 * lead they hold or one nobody holds, and the owner can remove any. No second
 * check here, so there is one rule rather than two that can drift.
 */
export async function deleteLead(
  _prev: ActionState | null,
  formData: FormData,
): Promise<ActionState> {
  const leadId = String(formData.get("lead_id") ?? "");
  const supabase = await supabaseServer();

  const { error } = await supabase.from("leads").delete().eq("id", leadId);
  if (error) return { ok: false, message: error.message };

  revalidatePath("/moje");
  revalidatePath("/kniha");
  revalidatePath("/app");
  return { ok: true, message: "Lead zmazaný." };
}

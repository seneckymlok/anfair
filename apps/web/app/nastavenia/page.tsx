import { redirect } from "next/navigation";
import { supabaseServer } from "@/lib/supabase/server";
import { signOut } from "@/app/actions";
import { AppShell } from "@/components/AppShell";
import { SenderForm, type Sender } from "@/components/SenderForm";

export const dynamic = "force-dynamic";

export default async function SettingsPage() {
  const supabase = await supabaseServer();
  const {
    data: { user },
  } = await supabase.auth.getUser();
  if (!user) redirect("/login");

  const { data: membership } = await supabase
    .from("organization_members")
    .select("org_id, role")
    .limit(1)
    .maybeSingle();
  if (!membership) redirect("/onboarding");

  const [{ data: org }, { data: wallet }] = await Promise.all([
    supabase
      .from("organizations")
      .select(
        `name, sender_name, sender_role, agency_name, services_description,
         sender_email, sender_phone, sender_website`,
      )
      .eq("id", membership.org_id)
      .maybeSingle(),
    supabase
      .from("internal_wallets")
      .select("balance_credits")
      .eq("org_id", membership.org_id)
      .maybeSingle(),
  ]);
  if (!org) redirect("/onboarding");

  return (
    <AppShell
      orgName={org.name ?? ""}
      balance={wallet?.balance_credits ?? 0}
      userEmail={user.email ?? ""}
      isOwner={membership.role === "owner"}
      signOut={signOut}
    >
      <div className="scroll-y h-full">
        <div className="mx-auto w-full max-w-2xl px-6 py-10">
          <h1 className="text-[20px] font-semibold text-ink">Nastavenia</h1>

          <section className="mt-8">
            <h2 className="text-[13px] font-medium uppercase tracking-wide text-muted">
              Podpis pod listami
            </h2>
            <p className="mt-2 max-w-prose text-[13.5px] leading-relaxed text-muted">
              Dopĺňa sa pod každý vygenerovaný list presne tak, ako to zadáte.
            </p>
            <div className="mt-5">
              <SenderForm sender={org as Sender} />
            </div>
          </section>
        </div>
      </div>
    </AppShell>
  );
}

import Link from "next/link";
import { redirect } from "next/navigation";
import { supabaseServer } from "@/lib/supabase/server";
import { SenderForm, type Sender } from "@/components/SenderForm";
import { Wordmark } from "@/components/Logo";

export const dynamic = "force-dynamic";

export default async function SettingsPage() {
  const supabase = await supabaseServer();

  const { data: membership } = await supabase
    .from("organization_members")
    .select("org_id")
    .limit(1)
    .maybeSingle();
  if (!membership) redirect("/onboarding");

  const { data: org } = await supabase
    .from("organizations")
    .select(
      `name, sender_name, sender_role, agency_name, services_description,
       sender_email, sender_phone, sender_website`,
    )
    .eq("id", membership.org_id)
    .maybeSingle();
  if (!org) redirect("/onboarding");

  return (
    <div className="flex min-h-screen flex-col">
      <header className="mx-auto flex w-full max-w-2xl items-center justify-between px-6 py-5">
        <Link href="/app">
          <Wordmark height={19} />
        </Link>
        <Link href="/app" className="t text-[13px] text-faint hover:text-ink">
          Späť na leady
        </Link>
      </header>

      <main className="mx-auto w-full max-w-2xl flex-1 px-6 pb-16 pt-6">
        <h1 className="font-serif text-3xl tracking-tight text-ink">
          Podpis pod listami
        </h1>
        <p className="mt-3 text-[14px] leading-relaxed text-muted">
          Anfair nikdy nevymýšľa, kto list posiela. Údaje odtiaľto sa dopĺňajú
          pod každý vygenerovaný list presne tak, ako ich zadáte.
        </p>

        <div className="mt-10">
          <SenderForm sender={org as Sender} />
        </div>
      </main>
    </div>
  );
}

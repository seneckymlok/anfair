import { redirect } from "next/navigation";
import { supabaseServer } from "@/lib/supabase/server";
import { requireOrg } from "@/lib/org";
import { SenderForm, type Sender } from "@/components/SenderForm";

export const dynamic = "force-dynamic";

export default async function SettingsPage() {
  const supabase = await supabaseServer();
  // The sender fields are the whole page, so they come back with the
  // membership rather than in a second round trip after it.
  const { org } = await requireOrg<Sender & { name: string | null }>(
    supabase,
    `name, sender_name, sender_role, agency_name, services_description,
     sender_email, sender_phone, sender_website`,
  );
  if (!org) redirect("/onboarding");

  return (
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
            <SenderForm sender={org} />
          </div>
        </section>
      </div>
    </div>
  );
}

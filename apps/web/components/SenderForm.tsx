"use client";

import { useActionState } from "react";
import { saveSenderIdentity, type ActionState } from "@/app/actions";

export type Sender = {
  name: string;
  sender_name: string | null;
  sender_role: string | null;
  agency_name: string | null;
  services_description: string | null;
  sender_email: string | null;
  sender_phone: string | null;
  sender_website: string | null;
};

function Field({
  label,
  name,
  defaultValue,
  placeholder,
  hint,
  required,
  type = "text",
}: {
  label: string;
  name: string;
  defaultValue?: string | null;
  placeholder?: string;
  hint?: string;
  required?: boolean;
  type?: string;
}) {
  return (
    <label className="block">
      <span className="text-[13px] text-muted">
        {label}
        {required && <span className="ml-1 text-lime-strong">*</span>}
      </span>
      <input
        name={name}
        type={type}
        required={required}
        defaultValue={defaultValue ?? ""}
        placeholder={placeholder}
        className="t mt-1.5 w-full rounded-xl border border-edge bg-surface px-3.5 py-2.5 text-[14px] outline-none placeholder:text-faint focus:border-edge-2"
      />
      {hint && <span className="mt-1 block text-[12px] text-faint">{hint}</span>}
    </label>
  );
}

/** Live preview of exactly what gets appended: the signature is assembled by
 * the same rules server-side, so what the user sees here is what the company
 * receives. */
function SignaturePreview({ sender }: { sender: Sender }) {
  const agency = sender.agency_name || sender.name;
  const contact = [sender.sender_email, sender.sender_phone, sender.sender_website]
    .filter(Boolean)
    .join(" · ");
  if (!sender.sender_name)
    return (
      <p className="text-[13px] text-faint">
        Bez mena sa pod list nepodpíše nikto a budete ho musieť dopĺňať ručne.
      </p>
    );
  return (
    <pre className="whitespace-pre-wrap font-sans text-[13.5px] leading-relaxed text-ink/85">
      {["S pozdravom", sender.sender_name, sender.sender_role, agency, contact]
        .filter(Boolean)
        .join("\n")}
    </pre>
  );
}

export function SenderForm({ sender }: { sender: Sender }) {
  const [state, action, pending] = useActionState<ActionState | null, FormData>(
    saveSenderIdentity,
    null,
  );

  return (
    <form action={action} className="space-y-8">
      <section className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field
            label="Meno a priezvisko"
            name="sender_name"
            required
            defaultValue={sender.sender_name}
            placeholder="Filip Hegedüs"
          />
          <Field
            label="Pozícia"
            name="sender_role"
            defaultValue={sender.sender_role}
            placeholder="konateľ"
          />
          <Field
            label="Názov agentúry"
            name="agency_name"
            defaultValue={sender.agency_name}
            placeholder={sender.name}
            hint={`Ak nevyplníte, použije sa „${sender.name}".`}
          />
          <Field
            label="Web"
            name="sender_website"
            defaultValue={sender.sender_website}
            placeholder="www.vasaagentura.sk"
          />
          <Field
            label="E-mail"
            name="sender_email"
            type="email"
            defaultValue={sender.sender_email}
            placeholder="filip@vasaagentura.sk"
          />
          <Field
            label="Telefón"
            name="sender_phone"
            defaultValue={sender.sender_phone}
            placeholder="+421 900 000 000"
          />
        </div>

        <label className="block">
          <span className="text-[13px] text-muted">Čím sa agentúra zaoberá</span>
          <textarea
            name="services_description"
            rows={2}
            defaultValue={sender.services_description ?? ""}
            placeholder="Robíme redizajn webov a zrýchľovanie e-shopov."
            className="t mt-1.5 w-full resize-none rounded-xl border border-edge bg-surface px-3.5 py-2.5 text-[14px] outline-none placeholder:text-faint focus:border-edge-2"
          />
          <span className="mt-1 block text-[12px] text-faint">
            Jedna veta. Anfair ju použije, aby bola ponuka v liste konkrétna
            namiesto všeobecného „radi vám pomôžeme".
          </span>
        </label>
      </section>

      <section>
        <h2 className="mb-3 text-[12px] font-medium uppercase tracking-wide text-faint">
          Takto sa list podpíše
        </h2>
        <div className="rounded-xl border border-edge bg-bg/40 px-4 py-3">
          <SignaturePreview sender={sender} />
        </div>
        <p className="mt-2 text-[12px] text-faint">
          Podpis dopĺňa Anfair z týchto údajov, nevymýšľa ho jazykový model.
          Preto je vždy presne taký, aký ste ho zadali.
        </p>
      </section>

      <div className="flex items-center gap-4">
        <button
          disabled={pending}
          className="t rounded-full bg-ink px-5 py-2.5 text-[13px] font-semibold text-bg hover:bg-white disabled:opacity-40"
        >
          {pending ? "Ukladám…" : "Uložiť podpis"}
        </button>
        {state && (
          <span
            role="status"
            className={`text-[13px] ${state.ok ? "text-verify" : "text-danger"}`}
          >
            {state.message}
          </span>
        )}
      </div>
    </form>
  );
}

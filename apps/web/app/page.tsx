import Link from "next/link";
import { Logo, Wordmark } from "@/components/Logo";
import { Reveal } from "@/components/marketing/Reveal";
import { TeardownCard } from "@/components/marketing/TeardownCard";
import { OpenerCard } from "@/components/marketing/OpenerCard";
import { SweepScene } from "@/components/marketing/SweepScene";
import { WaitlistForm } from "@/components/marketing/WaitlistForm";
import { SmoothScroll } from "@/components/marketing/SmoothScroll";
import { ScrollProgress } from "@/components/marketing/ScrollProgress";
import { SectionIndex } from "@/components/marketing/SectionIndex";

export const metadata = {
  title: "Anfair — find the businesses whose websites are failing them",
  description:
    "For web studios. Anfair finds local businesses whose websites are quietly failing, proves it with real numbers, and writes the first line to send. In their language, without inventing a word.",
};

export default function Landing() {
  return (
    <div className="grain relative flex min-h-screen flex-col overflow-x-hidden">
      <SmoothScroll />
      <ScrollProgress />
      <SectionIndex />
      <div
        aria-hidden
        className="pointer-events-none absolute -top-40 right-[-10%] -z-0 h-[560px] w-[560px] rounded-full opacity-[0.07] blur-[120px]"
        style={{ background: "radial-gradient(circle, #ff9500 0%, transparent 70%)" }}
      />
      {/* faint vignette so the near-black has depth toward the edges */}
      <div
        aria-hidden
        className="pointer-events-none fixed inset-0 -z-0"
        style={{ background: "radial-gradient(120% 90% at 50% 0%, transparent 55%, rgba(0,0,0,0.45) 100%)" }}
      />

      {/* ── top bar ── */}
      <header className="relative z-10 mx-auto flex w-full max-w-6xl items-center justify-between px-6 py-6">
        <Wordmark height={22} />
        <nav className="flex items-center gap-6 text-[14px]">
          <Link href="/login" className="t hidden text-muted hover:text-ink sm:inline">
            Sign in
          </Link>
          <a
            href="#waitlist"
            className="t rounded-full border border-edge px-4 py-2 text-ink hover:border-lime/60"
          >
            Request access
          </a>
        </nav>
      </header>

      <main className="relative z-10 flex-1">
        {/* ══ HERO ══ */}
        <section id="top" className="mx-auto grid w-full max-w-6xl grid-cols-1 items-center gap-14 px-6 pb-24 pt-12 lg:grid-cols-[1.02fr_0.98fr] lg:gap-12 lg:pt-20">
          <div>
            <Reveal>
              <p className="flex items-center gap-2.5 font-mono text-[12px] uppercase tracking-[0.18em] text-faint">
                <span className="h-1.5 w-1.5 rounded-full bg-lime" />
                For web studios and agencies
              </p>
            </Reveal>
            <Reveal delay={80}>
              <h1 className="mt-6 font-serif text-[clamp(2.5rem,5.4vw,4.3rem)] leading-[1.04] tracking-[-0.02em] text-ink">
                The businesses that need you don&apos;t know it yet.{" "}
                <span className="relative whitespace-nowrap italic text-lime-strong">
                  Anfair does
                  <span
                    aria-hidden
                    className="absolute -bottom-1 left-0 h-[3px] w-full rounded-full bg-lime/50"
                  />
                </span>
                .
              </h1>
            </Reveal>
            <Reveal delay={160}>
              <p className="mt-7 max-w-xl text-[17px] leading-relaxed text-muted">
                Anfair finds local businesses whose websites are quietly failing
                them, slow on mobile, stuck in 2015, losing customers before the
                page even loads, and hands you the proof and the first line to
                send. In their language, without inventing a word.
              </p>
            </Reveal>
            <Reveal delay={240}>
              <div className="mt-9 max-w-md">
                <WaitlistForm />
              </div>
            </Reveal>
          </div>

          <Reveal delay={200} className="w-full">
            <TeardownCard loop />
          </Reveal>
        </section>

        {/* ══ THE PROBLEM ══ */}
        <section id="problem" className="scroll-mt-20 border-y border-edge/60 bg-surface/30">
          <div className="mx-auto max-w-3xl px-6 py-24 text-center sm:py-28">
            <Reveal>
              <p className="font-mono text-[12px] uppercase tracking-[0.18em] text-faint">
                01 — the problem
              </p>
            </Reveal>
            <Reveal delay={80}>
              <h2 className="mt-6 font-serif text-[clamp(1.9rem,4vw,2.9rem)] leading-tight tracking-[-0.01em] text-ink">
                You build great sites. Finding who needs one is the hard part.
              </h2>
            </Reveal>
            <Reveal delay={140}>
              <p className="mx-auto mt-6 max-w-xl text-[17px] leading-relaxed text-muted">
                The pipeline goes quiet, referrals dry up, and{" "}
                <span className="text-faint line-through decoration-danger/60">
                  &ldquo;hi, we build websites, interested?&rdquo;
                </span>{" "}
                gets deleted in half a second. So you guess who might need you,
                and hope.
              </p>
            </Reveal>
            <Reveal delay={200}>
              <p className="mx-auto mt-5 max-w-xl font-serif text-[19px] italic leading-relaxed text-ink">
                There is a better way to know.
              </p>
            </Reveal>
          </div>
        </section>

        {/* ══ THE PIPELINE (how it works, cinematic) ══ */}
        <section id="how" className="mx-auto max-w-5xl scroll-mt-20 px-6 py-24 sm:py-32">
          <Reveal>
            <p className="font-mono text-[12px] uppercase tracking-[0.18em] text-faint">
              02 — how it works
            </p>
            <h2 className="mt-6 max-w-2xl font-serif text-[clamp(1.9rem,4vw,2.9rem)] leading-tight tracking-[-0.01em] text-ink">
              Watch it work. One real business, start to finish.
            </h2>
          </Reveal>

          <div className="mt-16 space-y-20 sm:space-y-28">
            <Scene
              n="01"
              step="describe"
              title="Say who you want. The way you'd say it to a friend."
              body="No filters to learn, no lists to buy. Plain words are the whole interface."
              visual={<PromptBar />}
            />
            <Scene
              n="02"
              step="find"
              title="Anfair sweeps the register, then looks at every site."
              body="It pulls every company that fits, and keeps only the ones whose live website is actually letting them down."
              visual={<SweepScene />}
              flip
            />
            <Scene
              n="03"
              step="prove"
              title="It measures the site. For real."
              body="Mobile speed, security, how old it is. The numbers below are from an actual audit taken today. The business is masked; the faults are real."
              visual={<TeardownCard />}
            />
            <Scene
              n="04"
              step="write"
              title="It writes the opener. In their language."
              body="Every sentence is tied to something it measured. Nothing invented, and it's ready to send."
              visual={<OpenerCard />}
              flip
            />
          </div>
        </section>

        {/* ══ THE GUARANTEE ══ */}
        <section className="border-t border-edge/60 bg-surface/30">
          <div className="mx-auto max-w-4xl px-6 py-28 text-center sm:py-36">
            <Reveal>
              <span aria-hidden className="mx-auto mb-10 block h-px w-16 bg-lime" />
              <h2 className="mx-auto max-w-3xl font-serif text-[clamp(2rem,4.6vw,3.4rem)] leading-[1.08] tracking-[-0.02em] text-ink">
                If Anfair can&apos;t measure it,{" "}
                <br className="hidden sm:block" />
                Anfair won&apos;t claim it.
              </h2>
            </Reveal>
            <Reveal delay={120}>
              <p className="mx-auto mt-8 max-w-xl text-[17px] leading-relaxed text-muted">
                You never send a word you can&apos;t stand behind on the call.
                When a site can&apos;t be reached, you get a gap, never a guess.
              </p>
            </Reveal>
          </div>
        </section>

        {/* ══ WHY IT LANDS ══ */}
        <section id="why" className="mx-auto max-w-3xl scroll-mt-20 px-6 py-24 text-center sm:py-28">
          <Reveal>
            <p className="font-mono text-[12px] uppercase tracking-[0.18em] text-faint">
              03 — why it lands
            </p>
            <h2 className="mt-6 font-serif text-[clamp(1.9rem,4vw,2.9rem)] leading-tight tracking-[-0.01em] text-ink">
              This isn&apos;t a blast. It&apos;s a diagnosis.
            </h2>
          </Reveal>
          <Reveal delay={120}>
            <p className="mx-auto mt-6 max-w-xl text-[17px] leading-relaxed text-muted">
              Specific, true, and genuinely useful to the person reading it. In
              2026 that is the only kind of cold message that still gets a reply.
              Generic AI email is dead on arrival. A real problem, proven, is not.
            </p>
          </Reveal>
        </section>

        {/* ══ CLOSE / WAITLIST ══ */}
        <section id="waitlist" className="scroll-mt-20 border-t border-edge/60 bg-surface/40">
          <div className="mx-auto max-w-2xl px-6 py-28 text-center sm:py-36">
            <Reveal>
              <Logo size={44} className="mx-auto text-ink" />
              <h2 className="mt-8 font-serif text-[clamp(2rem,4.5vw,3.2rem)] leading-[1.06] tracking-[-0.02em] text-ink">
                Your next ten clients already have websites failing them.
              </h2>
              <p className="mx-auto mt-6 max-w-lg text-[17px] leading-relaxed text-muted">
                Get the list. Anfair opens in waves, by market. Join now and
                you&apos;re in the first one.
              </p>
            </Reveal>
            <Reveal delay={120}>
              <div className="mx-auto mt-10 max-w-md">
                <WaitlistForm size="large" />
              </div>
            </Reveal>
            <Reveal delay={220}>
              <p className="mt-14 font-serif text-[16px] italic text-faint">
                An honest name for an unfair advantage.
              </p>
            </Reveal>
          </div>
        </section>
      </main>

      {/* ── footer ── */}
      <footer className="relative z-10 border-t border-edge/60">
        <div className="mx-auto flex w-full max-w-6xl flex-col items-center justify-between gap-6 px-6 py-10 sm:flex-row">
          <Wordmark height={18} />
          <p className="font-mono text-[12px] text-faint">
            Czech and Slovak markets first. More to follow.
          </p>
          <p className="font-mono text-[12px] text-faint">© 2026 Anfair</p>
        </div>
      </footer>
    </div>
  );
}

/** One cinematic step: a numbered text column beside its visual, alternating
 * sides on desktop, stacking (text first) on mobile. */
function Scene({
  n,
  step,
  title,
  body,
  visual,
  flip = false,
}: {
  n: string;
  step: string;
  title: string;
  body: string;
  visual: React.ReactNode;
  flip?: boolean;
}) {
  return (
    <div className="grid grid-cols-1 items-center gap-8 lg:grid-cols-2 lg:gap-14">
      <Reveal className={flip ? "lg:order-2" : ""}>
        <div className="flex items-baseline gap-4">
          <span className="font-mono text-[13px] text-lime-strong">{n}</span>
          <span className="font-mono text-[11px] uppercase tracking-[0.18em] text-faint">
            {step}
          </span>
        </div>
        <h3 className="mt-5 font-serif text-[26px] leading-snug tracking-[-0.01em] text-ink sm:text-[30px]">
          {title}
        </h3>
        <p className="mt-4 max-w-md text-[16px] leading-relaxed text-muted">{body}</p>
      </Reveal>
      <Reveal delay={120} className={`w-full ${flip ? "lg:order-1" : ""}`}>
        {visual}
      </Reveal>
    </div>
  );
}

/** Scene 01's visual: the plain-language prompt, with a live caret. */
function PromptBar() {
  return (
    <div className="t w-full rounded-2xl border border-edge bg-surface/70 p-5 shadow-[0_1px_0_0_rgba(255,255,255,0.04)_inset,0_30px_80px_-40px_rgba(0,0,0,0.9)] backdrop-blur-sm hover:border-lime/25">
      <p className="mb-3 font-mono text-[11px] uppercase tracking-[0.14em] text-faint">
        who are you hunting?
      </p>
      <div className="flex items-center gap-2 rounded-xl border border-edge bg-bg px-4 py-3.5">
        <span className="font-serif text-[19px] text-ink">reštaurácie v Bratislave</span>
        <span className="caret inline-block h-[1.1em] w-[2px] translate-y-[2px] bg-lime" />
      </div>
      <p className="mt-3 font-mono text-[11px] text-faint">
        no filters · no boolean · no list to buy
      </p>
    </div>
  );
}

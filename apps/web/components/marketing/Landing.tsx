import Link from "next/link";

import { Logo, Wordmark } from "@/components/Logo";
import { OpenerCard } from "@/components/marketing/OpenerCard";
import { QueueCard } from "@/components/marketing/QueueCard";
import { Reveal } from "@/components/marketing/Reveal";
import { ScrollProgress } from "@/components/marketing/ScrollProgress";
import { SectionIndex } from "@/components/marketing/SectionIndex";
import { SmoothScroll } from "@/components/marketing/SmoothScroll";
import { SweepScene } from "@/components/marketing/SweepScene";
import { TeardownCard } from "@/components/marketing/TeardownCard";
import { WaitlistForm } from "@/components/marketing/WaitlistForm";
import { LANDING, type Lang } from "@/lib/landing-copy";

/** The waitlist landing, in one of two languages.
 *
 * One component rather than two pages, because the structure is the argument
 * and only the words change. Two copies would drift: a section rewritten in
 * Slovak would keep saying last month's thing in English, and nobody proofs
 * the language they don't speak.
 *
 * The hero is the calling queue rather than the site teardown it used to be.
 * Proving a website is broken says Anfair can find things; a company, a number
 * and three buttons says what that finding is *for*. The teardown keeps its
 * place further down, where it belongs -- as the evidence, not the promise.
 */
export function Landing({ lang }: { lang: Lang }) {
  const t = LANDING[lang];

  return (
    <div className="relative flex min-h-dvh flex-col overflow-x-hidden bg-bg">
      <SmoothScroll />
      <ScrollProgress />
      <SectionIndex />

      <div
        aria-hidden
        className="pointer-events-none fixed inset-0 -z-0"
        style={{
          background:
            "radial-gradient(120% 90% at 50% 0%, transparent 55%, rgba(0,0,0,0.45) 100%)",
        }}
      />

      <header className="relative z-10 mx-auto flex w-full max-w-6xl items-center justify-between px-6 py-6">
        <Wordmark height={22} />
        <nav className="flex items-center gap-5 text-[14px]">
          {/* The language switch is a plain link to the twin route, not client
              state: it survives a share, a refresh and a search engine, and
              costs no JavaScript at all. */}
          <Link
            href={t.other.href}
            hrefLang={t.other.label.toLowerCase()}
            className="t font-mono text-[12px] uppercase tracking-[0.14em] text-faint hover:text-ink"
          >
            {t.other.label}
          </Link>
          <Link href="/login" className="t hidden text-muted hover:text-ink sm:inline">
            {t.nav.signIn}
          </Link>
          <a
            href="#waitlist"
            className="t rounded-full border border-edge px-4 py-2 text-ink hover:border-lime/60"
          >
            {t.nav.waitlist}
          </a>
        </nav>
      </header>

      <main className="relative z-10 flex-1">
        {/* ══ HERO ══ */}
        <section
          id="top"
          className="mx-auto grid w-full max-w-6xl grid-cols-1 items-center gap-14 px-6 pb-20 pt-12 lg:grid-cols-[1.02fr_0.98fr] lg:gap-12 lg:pt-20"
        >
          <div>
            <Reveal>
              <p className="flex items-center gap-2.5 font-mono text-[12px] uppercase tracking-[0.18em] text-faint">
                <span className="h-1.5 w-1.5 rounded-full bg-lime" />
                {t.hero.eyebrow}
              </p>
            </Reveal>
            <Reveal delay={80}>
              <h1 className="mt-6 font-serif text-[clamp(2.5rem,5.4vw,4.3rem)] leading-[1.04] tracking-[-0.02em] text-ink">
                {t.hero.title}{" "}
                <span className="relative whitespace-nowrap italic text-lime-strong">
                  {t.hero.titleAccent}
                  <span
                    aria-hidden
                    className="absolute -bottom-1 left-0 h-[3px] w-full rounded-full bg-lime/50"
                  />
                </span>
              </h1>
            </Reveal>
            <Reveal delay={160}>
              <p className="mt-7 max-w-xl text-[17px] leading-relaxed text-muted">
                {t.hero.body}
              </p>
            </Reveal>
            <Reveal delay={240}>
              <div className="mt-9 max-w-md">
                <WaitlistForm />
                <p className="mt-3 font-mono text-[11.5px] text-faint">
                  {t.hero.note}
                </p>
              </div>
            </Reveal>
          </div>

          <Reveal delay={200} className="w-full">
            <QueueCard lang={lang} />
          </Reveal>
        </section>

        {/* ══ SCALE ══ */}
        <section className="border-y border-edge/60 bg-surface/30">
          <div className="mx-auto max-w-5xl px-6 py-20 sm:py-24">
            <Reveal>
              <p className="font-mono text-[12px] uppercase tracking-[0.18em] text-faint">
                {t.scale.kicker}
              </p>
              <h2 className="mt-5 max-w-2xl font-serif text-[clamp(1.7rem,3.6vw,2.5rem)] leading-tight tracking-[-0.01em] text-ink">
                {t.scale.title}
              </h2>
              <p className="mt-4 max-w-xl text-[16px] leading-relaxed text-muted">
                {t.scale.body}
              </p>
            </Reveal>
            {/* Three figures, but not three matching cards with icons: a rule,
                a number and a line, sized so the eye lands on the count. */}
            <div className="mt-12 grid grid-cols-1 gap-8 sm:grid-cols-3 sm:gap-6">
              {t.scale.stats.map((s, i) => (
                <Reveal key={s.label} delay={80 + i * 90}>
                  <div className="border-t border-edge pt-5">
                    <p className="font-serif text-[clamp(2rem,4vw,2.8rem)] leading-none tracking-tight text-ink">
                      {s.n}
                    </p>
                    <p className="mt-3 max-w-[22ch] text-[13.5px] leading-relaxed text-faint">
                      {s.label}
                    </p>
                  </div>
                </Reveal>
              ))}
            </div>
          </div>
        </section>

        {/* ══ THE PROBLEM ══ */}
        <section id="problem" className="scroll-mt-20">
          <div className="mx-auto max-w-3xl px-6 py-24 text-center sm:py-28">
            <Reveal>
              <p className="font-mono text-[12px] uppercase tracking-[0.18em] text-faint">
                {t.problem.kicker}
              </p>
            </Reveal>
            <Reveal delay={80}>
              <h2 className="mt-6 font-serif text-[clamp(1.9rem,4vw,2.9rem)] leading-tight tracking-[-0.01em] text-ink">
                {t.problem.title}
              </h2>
            </Reveal>
            <Reveal delay={140}>
              <p className="mx-auto mt-6 max-w-xl text-[17px] leading-relaxed text-muted">
                {t.problem.body_1}
                <span className="text-faint line-through decoration-danger/60">
                  {t.problem.body_strike}
                </span>
                {t.problem.body_2}
              </p>
            </Reveal>
            <Reveal delay={200}>
              <p className="mx-auto mt-5 max-w-xl font-serif text-[19px] italic leading-relaxed text-ink">
                {t.problem.turn}
              </p>
            </Reveal>
          </div>
        </section>

        {/* ══ THE PIPELINE ══ */}
        <section id="how" className="mx-auto max-w-5xl scroll-mt-20 px-6 pb-24 sm:pb-32">
          <Reveal>
            <p className="font-mono text-[12px] uppercase tracking-[0.18em] text-faint">
              {t.steps.kicker}
            </p>
          </Reveal>

          <div className="mt-16 space-y-24 sm:space-y-32">
            <Scene
              n="01"
              step={t.steps.one.kicker}
              title={t.steps.one.title}
              body={t.steps.one.body}
              visual={<PromptBar lang={lang} />}
            />
            <Scene
              n="02"
              step={t.steps.two.kicker}
              title={t.steps.two.title}
              body={t.steps.two.body}
              visual={<SweepScene />}
              flip
            />
            <Scene
              n="03"
              step={t.steps.three.kicker}
              title={t.steps.three.title}
              body={t.steps.three.body}
              visual={<TeardownCard />}
            />
            <Scene
              n="04"
              step={t.steps.four.kicker}
              title={t.steps.four.title}
              body={t.steps.four.body}
              visual={<QueueCard lang={lang} />}
              flip
            />
            <Scene
              n="05"
              step={t.steps.five.kicker}
              title={t.steps.five.title}
              body={t.steps.five.body}
              visual={<OpenerCard />}
            />
          </div>
        </section>

        {/* ══ HONESTY ══ */}
        <section className="border-t border-edge/60 bg-surface/30">
          <div className="mx-auto max-w-4xl px-6 py-28 text-center sm:py-36">
            <Reveal>
              <span aria-hidden className="mx-auto mb-10 block h-px w-16 bg-lime" />
              <h2 className="mx-auto max-w-3xl font-serif text-[clamp(2rem,4.6vw,3.4rem)] leading-[1.08] tracking-[-0.02em] text-ink">
                {t.honesty.title_1} <br className="hidden sm:block" />
                {t.honesty.title_2}
              </h2>
            </Reveal>
            <Reveal delay={120}>
              <p className="mx-auto mt-8 max-w-xl text-[17px] leading-relaxed text-muted">
                {t.honesty.body}
              </p>
            </Reveal>
          </div>
        </section>

        {/* ══ WHY IT LANDS ══ */}
        <section
          id="why"
          className="mx-auto max-w-3xl scroll-mt-20 px-6 py-24 text-center sm:py-28"
        >
          <Reveal>
            <h2 className="font-serif text-[clamp(1.9rem,4vw,2.9rem)] leading-tight tracking-[-0.01em] text-ink">
              {t.why.title}
            </h2>
          </Reveal>
          <Reveal delay={120}>
            <p className="mx-auto mt-6 max-w-xl text-[17px] leading-relaxed text-muted">
              {t.why.body}
            </p>
          </Reveal>
        </section>

        {/* ══ CLOSE / WAITLIST ══ */}
        <section
          id="waitlist"
          className="scroll-mt-20 border-t border-edge/60 bg-surface/40"
        >
          <div className="mx-auto max-w-2xl px-6 py-28 text-center sm:py-36">
            <Reveal>
              <Logo size={44} className="mx-auto text-ink" />
              <p className="mt-8 font-mono text-[12px] uppercase tracking-[0.18em] text-faint">
                {t.waitlist.kicker}
              </p>
              <h2 className="mt-5 font-serif text-[clamp(2rem,4.5vw,3.2rem)] leading-[1.06] tracking-[-0.02em] text-ink">
                {t.waitlist.title}
              </h2>
              <p className="mx-auto mt-6 max-w-lg text-[17px] leading-relaxed text-muted">
                {t.waitlist.body}
              </p>
            </Reveal>
            <Reveal delay={120}>
              <div className="mx-auto mt-10 max-w-md">
                <WaitlistForm size="large" />
              </div>
            </Reveal>
            <Reveal delay={220}>
              <p className="mt-14 font-serif text-[16px] italic text-faint">
                {t.why.closing}
              </p>
            </Reveal>
          </div>
        </section>
      </main>

      <footer className="relative z-10 border-t border-edge/60">
        <div className="mx-auto flex w-full max-w-6xl flex-col items-center justify-between gap-6 px-6 py-10 sm:flex-row">
          <Wordmark height={18} />
          <Link
            href={t.other.href}
            className="t font-mono text-[12px] uppercase tracking-[0.14em] text-faint hover:text-ink"
          >
            {t.other.label}
          </Link>
          <p className="font-mono text-[12px] text-faint">{t.footer.rights}</p>
        </div>
      </footer>
    </div>
  );
}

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
            {step.replace(/^\d+\s*—\s*/, "")}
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

/** Scene 01's visual: the plain-language prompt, with a live caret. The typed
 *  line stays Slovak in both languages -- it is what a Slovak studio would
 *  actually type, and translating it would be showing the product doing
 *  something it does not do. */
function PromptBar({ lang }: { lang: Lang }) {
  const label = lang === "sk" ? "koho hľadáme?" : "who are you hunting?";
  const foot =
    lang === "sk"
      ? "žiadne filtre · žiadne zoznamy na kúpenie"
      : "no filters · no boolean · no list to buy";
  return (
    <div className="t w-full rounded-2xl border border-edge bg-surface/70 p-5 shadow-[0_1px_0_0_rgba(255,255,255,0.04)_inset,0_30px_80px_-40px_rgba(0,0,0,0.9)] backdrop-blur-sm hover:border-lime/25">
      <p className="mb-3 font-mono text-[11px] uppercase tracking-[0.14em] text-faint">
        {label}
      </p>
      <div className="flex items-center gap-2 rounded-xl border border-edge bg-bg px-4 py-3.5">
        <span className="font-serif text-[19px] text-ink">
          reštaurácie v Bratislave
        </span>
        <span className="caret inline-block h-[1.1em] w-[2px] translate-y-[2px] bg-lime" />
      </div>
      <p className="mt-3 font-mono text-[11px] text-faint">{foot}</p>
    </div>
  );
}

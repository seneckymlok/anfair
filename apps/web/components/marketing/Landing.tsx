import Link from "next/link";

import { Logo, Wordmark } from "@/components/Logo";
import { Descent } from "@/components/marketing/Descent";
import { QueueCard } from "@/components/marketing/QueueCard";
import { Reveal } from "@/components/marketing/Reveal";
import { ScrollProgress } from "@/components/marketing/ScrollProgress";
import { SmoothScroll } from "@/components/marketing/SmoothScroll";
import { SweepScene } from "@/components/marketing/SweepScene";
import { WaitlistForm } from "@/components/marketing/WaitlistForm";
import { LANDING, type Lang } from "@/lib/landing-copy";

/** The waitlist landing.
 *
 * The argument is a ratio -- two and a half million records behind it, one
 * card in front of you -- so the page is built as a descent rather than a
 * feature tour. Everyone in this category sells a dashboard; the thing worth
 * saying is that this one gives you less.
 *
 * There is no three-column grid of icons anywhere on it, on purpose. Every
 * section is either a number, a comparison, or a piece of evidence with the
 * date it was measured.
 */
export function Landing({ lang }: { lang: Lang }) {
  const t = LANDING[lang];

  return (
    <div className="relative flex min-h-dvh flex-col overflow-x-hidden bg-bg">
      <SmoothScroll />
      <ScrollProgress />

      <div
        aria-hidden
        className="pointer-events-none fixed inset-0 -z-0"
        style={{
          background:
            "radial-gradient(120% 90% at 50% 0%, transparent 55%, rgba(0,0,0,0.5) 100%)",
        }}
      />

      <header className="relative z-10 mx-auto flex w-full max-w-6xl items-center justify-between px-6 py-6">
        <Wordmark height={22} />
        <nav className="flex items-center gap-5 text-[14px]">
          <Link
            href={t.other.href}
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
        {/* ══ HERO: the descent ══ */}
        <section className="mx-auto w-full max-w-6xl px-6 pb-24 pt-10 lg:pt-16">
          <Reveal>
            <p className="font-mono text-[12px] uppercase tracking-[0.18em] text-faint">
              {t.hero.eyebrow}
            </p>
          </Reveal>
          <Reveal delay={70}>
            <h1 className="mt-6 max-w-4xl font-serif text-[clamp(2.6rem,7vw,5rem)] leading-[0.98] tracking-[-0.03em] text-ink">
              {t.hero.title}{" "}
              <span className="italic text-lime-strong">{t.hero.titleAccent}</span>
            </h1>
          </Reveal>

          <div className="mt-14 grid grid-cols-1 gap-14 lg:grid-cols-[1fr_0.85fr] lg:items-end lg:gap-16">
            <Reveal delay={140}>
              <Descent lang={lang} />
            </Reveal>

            <div>
              <Reveal delay={200}>
                <QueueCard lang={lang} />
              </Reveal>
              <Reveal delay={260}>
                <p className="mt-8 max-w-md text-[16px] leading-relaxed text-muted">
                  {t.hero.body}
                </p>
                <div className="mt-6 max-w-md">
                  <WaitlistForm copy={t.form} />
                  <p className="mt-3 font-mono text-[11.5px] text-faint">
                    {t.hero.note}
                  </p>
                </div>
              </Reveal>
            </div>
          </div>
        </section>

        {/* ══ THE CONTRAST: fewer, not more ══ */}
        <section className="border-y border-edge/60 bg-surface/25">
          <div className="mx-auto max-w-5xl px-6 py-24 sm:py-28">
            <Reveal>
              <p className="font-mono text-[12px] uppercase tracking-[0.18em] text-faint">
                {t.contrast.kicker}
              </p>
              <h2 className="mt-5 max-w-3xl font-serif text-[clamp(1.8rem,4vw,2.8rem)] leading-tight tracking-[-0.015em] text-ink">
                {t.contrast.title}
              </h2>
            </Reveal>

            {/* Two columns whose *length* is the argument. Nothing is drawn to
                make the right side look better; it is simply shorter. */}
            <div className="mt-14 grid grid-cols-1 gap-10 sm:grid-cols-2 sm:gap-16">
              <Reveal delay={80}>
                <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-faint">
                  {t.contrast.old.label}
                </p>
                <ol className="mt-4 space-y-2.5">
                  {t.contrast.old.steps.map((s) => (
                    <li
                      key={s}
                      className="border-l border-edge pl-4 text-[15px] leading-relaxed text-faint line-through decoration-danger/40"
                    >
                      {s}
                    </li>
                  ))}
                </ol>
              </Reveal>
              <Reveal delay={160}>
                <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-lime-strong">
                  {t.contrast.neu.label}
                </p>
                <ol className="mt-4 space-y-2.5">
                  {t.contrast.neu.steps.map((s) => (
                    <li
                      key={s}
                      className="border-l border-lime/60 pl-4 font-serif text-[24px] leading-snug tracking-tight text-ink"
                    >
                      {s}
                    </li>
                  ))}
                </ol>
              </Reveal>
            </div>

            <Reveal delay={220}>
              <p className="mt-14 max-w-xl text-[16px] leading-relaxed text-muted">
                {t.contrast.body}
              </p>
            </Reveal>
          </div>
        </section>

        {/* ══ EVIDENCE ══ */}
        <section className="mx-auto max-w-5xl px-6 py-24 sm:py-32">
          <div className="grid grid-cols-1 gap-12 lg:grid-cols-[0.95fr_1fr] lg:gap-16">
            <Reveal>
              <p className="font-mono text-[12px] uppercase tracking-[0.18em] text-faint">
                {t.evidence.kicker}
              </p>
              <h2 className="mt-5 font-serif text-[clamp(1.8rem,4vw,2.6rem)] leading-tight tracking-[-0.015em] text-ink">
                {t.evidence.title}
              </h2>
              <p className="mt-5 max-w-md text-[16px] leading-relaxed text-muted">
                {t.evidence.lead}
              </p>
              <p className="mt-8 max-w-md text-[13px] leading-relaxed text-faint">
                {t.evidence.body}
              </p>
            </Reveal>

            <Reveal delay={120}>
              {/* A record, not a card: rules and a value column, the way a
                  measurement is written down rather than advertised. */}
              <dl className="divide-y divide-edge border-y border-edge">
                {t.evidence.lines.map((l) => (
                  <div
                    key={l.k}
                    className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 py-4"
                  >
                    <dt className="font-mono text-[11.5px] uppercase tracking-[0.12em] text-faint">
                      {l.k}
                    </dt>
                    <dd className="font-serif text-[clamp(1.15rem,2.4vw,1.6rem)] tracking-tight text-ink">
                      {l.v}
                    </dd>
                  </div>
                ))}
              </dl>
              <p className="mt-8 font-serif text-[clamp(1.6rem,3.6vw,2.3rem)] leading-tight tracking-tight text-lime-strong">
                {t.evidence.punch}
              </p>
            </Reveal>
          </div>
        </section>

        {/* ══ THE SWEEP ══ */}
        <section className="border-y border-edge/60 bg-surface/25">
          <div className="mx-auto max-w-5xl px-6 py-24">
            <Reveal>
              <SweepScene />
            </Reveal>
          </div>
        </section>

        {/* ══ HONESTY ══ */}
        <section className="mx-auto max-w-3xl px-6 py-28 text-center sm:py-36">
          <Reveal>
            <span aria-hidden className="mx-auto mb-10 block h-px w-16 bg-lime" />
            <h2 className="font-serif text-[clamp(1.9rem,4.4vw,3rem)] leading-[1.1] tracking-[-0.02em] text-ink">
              {t.honest.title}
            </h2>
          </Reveal>
          <Reveal delay={120}>
            <p className="mx-auto mt-7 max-w-xl text-[17px] leading-relaxed text-muted">
              {t.honest.body}
            </p>
          </Reveal>
        </section>

        {/* ══ CLOSE ══ */}
        <section
          id="waitlist"
          className="scroll-mt-20 border-t border-edge/60 bg-surface/40"
        >
          <div className="mx-auto max-w-2xl px-6 py-28 text-center sm:py-36">
            <Reveal>
              <Logo size={44} className="mx-auto text-ink" />
              <p className="mt-8 font-mono text-[12px] uppercase tracking-[0.18em] text-faint">
                {t.close.kicker}
              </p>
              <h2 className="mt-5 font-serif text-[clamp(2rem,4.6vw,3.2rem)] leading-[1.06] tracking-[-0.02em] text-ink">
                {t.close.title}
              </h2>
              <p className="mx-auto mt-6 max-w-lg text-[17px] leading-relaxed text-muted">
                {t.close.body}
              </p>
            </Reveal>
            <Reveal delay={120}>
              <div className="mx-auto mt-10 max-w-md">
                <WaitlistForm size="large" copy={t.form} />
              </div>
            </Reveal>
            <Reveal delay={220}>
              <p className="mt-14 font-serif text-[16px] italic text-faint">
                {t.close.closing}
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

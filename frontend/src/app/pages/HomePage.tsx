import { Link } from 'react-router-dom';
import {
  ArrowRight,
  BookOpenCheck,
  CheckCircle2,
  ClipboardCheck,
  LibraryBig,
  ShieldCheck,
} from 'lucide-react';
import { LearningConstellation } from '@/components/brand/LearningConstellation';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { paths } from '@/routes/paths';

const learningLoop = [
  {
    icon: LibraryBig,
    title: 'Follow the syllabus',
    detail: 'A clear path through the official APPSC Group 2 topics.',
  },
  {
    icon: ClipboardCheck,
    title: 'Practice with purpose',
    detail: 'Bilingual assessments with server-graded results.',
  },
  {
    icon: BookOpenCheck,
    title: 'Keep what you learn',
    detail: 'Return to lessons and revision at the right moment.',
  },
];

export function HomePage() {
  useDocumentTitle('Home');
  return (
    <main className="min-h-screen overflow-hidden bg-navy-950 text-white">
      <div className="mx-auto max-w-[1320px] px-4 pb-8 pt-5 sm:px-7 sm:pt-7 lg:px-10 lg:pb-12">
        <header className="flex items-center justify-between gap-4">
          <Link to={paths.home} className="flex min-w-0 items-center gap-2.5">
            <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl border border-violet-300/25 bg-violet-300/10 text-violet-100">
              <ShieldCheck className="h-5 w-5" aria-hidden="true" />
            </span>
            <span className="min-w-0">
              <span className="block truncate whitespace-nowrap text-xs font-bold tracking-tight sm:text-sm">
                Group2 Academy AI
              </span>
              <span className="hidden text-[10px] font-semibold uppercase tracking-[0.18em] text-slate-400 sm:block">
                APPSC preparation
              </span>
            </span>
          </Link>
          <nav aria-label="Account" className="flex shrink-0 items-center gap-1 sm:gap-3">
            <Link
              to={paths.login}
              className="inline-flex min-h-10 shrink-0 items-center whitespace-nowrap rounded-lg px-2 text-[11px] font-semibold text-slate-200 transition hover:bg-white/10 hover:text-white sm:px-4 sm:text-sm"
            >
              Sign in
            </Link>
            <Link
              to={paths.register}
              className="inline-flex min-h-10 shrink-0 items-center gap-1 whitespace-nowrap rounded-lg border border-violet-300/35 bg-violet-300/10 px-2.5 text-[11px] font-semibold text-white transition hover:border-violet-200/70 hover:bg-violet-300/20 sm:gap-2 sm:px-4 sm:text-sm"
            >
              <span className="sm:hidden">Create</span>
              <span className="hidden sm:inline">Create account</span>
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
          </nav>
        </header>

        <section className="relative mt-8 overflow-hidden rounded-[1.6rem] border border-white/10 bg-paper-warm text-ink shadow-[0_38px_100px_-60px_rgba(114,87,232,.55)] sm:mt-12 lg:mt-16">
          <div className="pointer-events-none absolute -right-36 -top-40 h-[28rem] w-[28rem] rounded-full border border-violet-300/25" />
          <div className="pointer-events-none absolute -right-16 -top-20 h-[19rem] w-[19rem] rounded-full border border-violet-300/20" />
          <div className="relative grid min-h-[31rem] lg:grid-cols-[1.04fr_0.96fr]">
            <div className="flex flex-col justify-center px-6 py-10 sm:px-10 sm:py-14 lg:px-14 lg:py-16">
              <div className="inline-flex w-fit items-center gap-2 rounded-full border border-violet-200 bg-violet-50 px-3 py-1.5 text-[10px] font-bold uppercase tracking-[0.14em] text-violet-900 sm:text-[11px]">
                <span className="h-1.5 w-1.5 rounded-full bg-violet-600" />
                A steadier way to prepare
              </div>
              <h1 className="mt-6 max-w-[13ch] text-[2.55rem] font-semibold leading-[1.08] tracking-[-0.045em] text-navy-950 sm:text-5xl lg:text-[3.55rem]">
                Make every study session count.
              </h1>
              <p className="mt-5 max-w-xl text-sm leading-7 text-slate-600 sm:text-base sm:leading-8">
                A focused learning space for APPSC Group 2 aspirants—grounded in the syllabus,
                built for bilingual study, and shaped around your progress.
              </p>
              <div className="mt-8 flex flex-wrap items-center gap-3">
                <Link
                  to={paths.register}
                  className="inline-flex min-h-12 items-center justify-center gap-2 rounded-xl bg-violet-700 px-5 text-sm font-semibold text-white shadow-[0_12px_22px_-14px_rgba(94,69,214,.9)] transition hover:bg-violet-800 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-violet-700"
                >
                  Begin your preparation
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </Link>
                <Link
                  to={paths.login}
                  className="inline-flex min-h-12 items-center justify-center rounded-xl border border-slate-300 bg-white px-5 text-sm font-semibold text-slate-800 transition hover:border-violet-300 hover:bg-violet-50"
                >
                  I already have an account
                </Link>
              </div>
              <div className="mt-9 flex flex-wrap items-center gap-x-5 gap-y-2 border-t border-slate-200 pt-5 text-xs font-medium text-slate-600">
                <span className="inline-flex items-center gap-2">
                  <CheckCircle2 className="h-4 w-4 text-emerald-700" aria-hidden="true" />
                  Official syllabus workflow
                </span>
                <span className="inline-flex items-center gap-2">
                  <CheckCircle2 className="h-4 w-4 text-emerald-700" aria-hidden="true" />
                  English and Telugu learning
                </span>
              </div>
            </div>

            <div className="relative flex min-h-[18rem] items-center justify-center overflow-hidden bg-[radial-gradient(ellipse_at_55%_42%,rgba(114,87,232,.22),transparent_44%),linear-gradient(145deg,#111a32,#0b1020)] px-6 py-8 sm:min-h-[23rem] lg:min-h-full">
              <div className="absolute inset-0 opacity-30 [background-image:linear-gradient(rgba(255,255,255,.07)_1px,transparent_1px),linear-gradient(90deg,rgba(255,255,255,.07)_1px,transparent_1px)] [background-size:38px_38px] [mask-image:radial-gradient(ellipse_at_center,black,transparent_74%)]" />
              <div className="relative flex w-full max-w-[27rem] flex-col items-center">
                <LearningConstellation />
                <div className="relative -mt-2 grid w-full grid-cols-2 gap-3">
                  <div className="rounded-xl border border-white/10 bg-white/[0.065] p-3.5 shadow-[inset_0_1px_0_rgba(255,255,255,.08)]">
                    <p className="text-[10px] font-bold uppercase tracking-[0.13em] text-slate-400">
                      Study flow
                    </p>
                    <p className="mt-1 text-sm font-semibold text-white">Learn · practise · review</p>
                  </div>
                  <div className="rounded-xl border border-white/10 bg-white/[0.065] p-3.5 shadow-[inset_0_1px_0_rgba(255,255,255,.08)]">
                    <p className="text-[10px] font-bold uppercase tracking-[0.13em] text-slate-400">
                      Your pace
                    </p>
                    <p className="mt-1 text-sm font-semibold text-white">Progress you can trust</p>
                  </div>
                </div>
                <p className="mt-5 text-center text-[10px] font-semibold uppercase tracking-[0.2em] text-slate-500">
                  A constellation of things learned
                </p>
              </div>
            </div>
          </div>
        </section>

        <section aria-label="Your learning loop" className="mt-7 grid gap-3 sm:grid-cols-3">
          {learningLoop.map(({ icon: Icon, title, detail }, index) => (
            <article
              key={title}
              className="flex items-start gap-3 border-t border-white/15 px-1 py-4 sm:px-3 sm:py-5"
            >
              <span className="grid h-9 w-9 shrink-0 place-items-center rounded-lg border border-violet-300/20 bg-violet-300/[0.08] text-violet-200">
                <Icon className="h-4 w-4" aria-hidden="true" />
              </span>
              <div>
                <p className="text-[10px] font-bold uppercase tracking-[0.16em] text-violet-200/80">
                  0{index + 1}
                </p>
                <h2 className="mt-1 text-sm font-semibold text-white">{title}</h2>
                <p className="mt-1 max-w-xs text-xs leading-5 text-slate-400">{detail}</p>
              </div>
            </article>
          ))}
        </section>
      </div>
    </main>
  );
}

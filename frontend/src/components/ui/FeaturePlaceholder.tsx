import { CircleDashed, DatabaseZap } from 'lucide-react';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';

interface FeaturePlaceholderProps {
  title: string;
  description: string;
  phase: string;
}

export function FeaturePlaceholder({ title, description, phase }: FeaturePlaceholderProps) {
  useDocumentTitle(title);

  return (
    <section
      aria-labelledby="unavailable-heading"
      className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-[0_16px_38px_-32px_rgba(17,26,50,.34)]"
    >
      <div className="grid gap-6 p-6 sm:p-8 lg:grid-cols-[minmax(0,1fr)_auto] lg:items-center lg:p-10">
        <div className="max-w-2xl">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-200 bg-amber-50 px-2.5 py-1 text-[10px] font-bold uppercase tracking-[0.12em] text-amber-900">
              <CircleDashed className="h-3.5 w-3.5" aria-hidden="true" />
              Capability not connected
            </span>
            <span className="text-[11px] font-semibold uppercase tracking-[0.12em] text-slate-500">
              {phase}
            </span>
          </div>
          <h1 id="unavailable-heading" className="mt-4 text-2xl font-semibold tracking-tight text-slate-950 sm:text-3xl">
            {title}
          </h1>
          <p className="mt-3 text-sm leading-7 text-slate-600">{description}</p>
          <div className="mt-5 flex items-start gap-2.5 border-l-2 border-violet-500 bg-violet-50/80 px-3 py-2.5 text-xs leading-5 text-slate-700">
            <DatabaseZap className="mt-0.5 h-4 w-4 shrink-0 text-violet-800" aria-hidden="true" />
            <p>
              This route has no connected service for this capability yet. No records are simulated
              and no actions are offered until its data flow is implemented.
            </p>
          </div>
        </div>
        <div
          aria-hidden="true"
          className="relative hidden h-36 w-36 place-items-center rounded-[1.65rem] border border-violet-200/80 bg-[radial-gradient(circle_at_50%_45%,#fff,rgba(238,234,254,.78))] lg:grid"
        >
          <div className="absolute inset-5 rounded-full border border-dashed border-violet-300" />
          <div className="absolute inset-9 rounded-full border border-violet-200" />
          <span className="relative grid h-12 w-12 place-items-center rounded-2xl bg-navy-900 text-violet-100 shadow-lg">
            <DatabaseZap className="h-6 w-6" />
          </span>
          <span className="absolute right-7 top-6 h-2 w-2 rounded-full bg-violet-500 ring-4 ring-violet-100" />
          <span className="absolute bottom-7 left-6 h-1.5 w-1.5 rounded-full bg-amber-500 ring-4 ring-amber-50" />
        </div>
      </div>
    </section>
  );
}

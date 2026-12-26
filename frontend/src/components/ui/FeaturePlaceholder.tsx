import { useDocumentTitle } from '@/hooks/useDocumentTitle';

interface FeaturePlaceholderProps {
  title: string;
  description: string;
  phase: string;
}

export function FeaturePlaceholder({ title, description, phase }: FeaturePlaceholderProps) {
  useDocumentTitle(title);

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-8 shadow-sm">
      <p className="text-xs font-semibold uppercase tracking-wider text-brand-600">{phase}</p>
      <h1 className="mt-2 text-2xl font-bold text-slate-900">{title}</h1>
      <p className="mt-3 max-w-2xl text-sm text-slate-600">{description}</p>
    </section>
  );
}

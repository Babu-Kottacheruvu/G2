import { useQuery } from '@tanstack/react-query';
import { BookOpen, Calendar, CheckCircle2, FileText } from 'lucide-react';
import { EmptyState, ErrorState, LoadingState } from '@/components/ui';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { notificationService } from '@/services';
import { SyllabusTree } from '../components/SyllabusTree';

export function ActiveSyllabusPage() {
  useDocumentTitle('Official syllabus');
  const query = useQuery({
    queryKey: ['syllabus', 'active'],
    queryFn: notificationService.getActiveSyllabus,
  });

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-bold text-slate-900">Official APPSC Group 2 syllabus</h1>
        <p className="mt-1 text-sm text-slate-600">
          Verified syllabus published directly from the official APPSC notification, with source
          page references for every topic.
        </p>
      </header>

      {query.isPending ? (
        <LoadingState label="Loading the official syllabus…" />
      ) : query.isError ? (
        <ErrorState
          title="Unable to load syllabus"
          message={query.error.message}
          onRetry={() => void query.refetch()}
        />
      ) : !query.data.version ? (
        <EmptyState
          title="Syllabus not published yet"
          description="The official verified syllabus will appear here once an administrator approves a notification."
        />
      ) : (
        <>
          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <BookOpen className="h-5 w-5 text-brand-600" aria-hidden="true" />
                <h2 className="text-base font-bold text-slate-900">
                  {query.data.version.title}
                </h2>
              </div>
              <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-100 px-2.5 py-1 text-xs font-semibold text-emerald-800">
                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                Verified & active
              </span>
            </div>
            <div className="mt-3 flex flex-wrap gap-4 text-xs text-slate-600">
              <span className="font-mono">{query.data.version.version_code}</span>
              {query.data.version.notification_number && (
                <span>Notification: {query.data.version.notification_number}</span>
              )}
              {query.data.version.notification_date && (
                <span className="inline-flex items-center gap-1">
                  <Calendar className="h-3.5 w-3.5" aria-hidden="true" />
                  {query.data.version.notification_date}
                </span>
              )}
              {query.data.published_at && (
                <span>Published: {query.data.published_at.slice(0, 10)}</span>
              )}
            </div>
            {query.data.negative_marking_rules.length > 0 && (
              <div className="mt-4 rounded-lg border border-slate-200 bg-slate-50 p-3">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                  Negative marking rules
                </h3>
                <ul className="mt-2 space-y-1 text-xs text-slate-700">
                  {query.data.negative_marking_rules.map((entry, index) => {
                    if (typeof entry !== 'object' || entry === null) return null;
                    const record = entry as Record<string, unknown>;
                    const paperCode =
                      typeof record.paper_code === 'string' ? record.paper_code : '';
                    const rule = typeof record.rule === 'string' ? record.rule : '';
                    return (
                      <li key={paperCode || String(index)} className="flex gap-2">
                        <FileText className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-400" aria-hidden="true" />
                        <span>
                          <strong>{paperCode}:</strong> {rule}
                        </span>
                      </li>
                    );
                  })}
                </ul>
              </div>
            )}
          </section>

          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="text-sm font-semibold text-slate-900">Complete syllabus hierarchy</h2>
            <p className="mt-0.5 text-xs text-slate-500">
              Examination stage → paper → subject → unit → topic → subtopic
            </p>
            <div className="mt-4">
              <SyllabusTree nodes={query.data.hierarchy} />
            </div>
          </section>
        </>
      )}
    </div>
  );
}

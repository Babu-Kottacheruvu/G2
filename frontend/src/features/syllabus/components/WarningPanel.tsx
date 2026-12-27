import { AlertCircle, AlertTriangle, CheckCircle2, Info } from 'lucide-react';
import { clsx } from 'clsx';
import type { ExtractionWarning, WarningSeverity } from '@/types';

const SEVERITY_STYLES: Record<WarningSeverity, string> = {
  critical: 'border-red-200 bg-red-50 text-red-900',
  warning: 'border-amber-200 bg-amber-50 text-amber-900',
  info: 'border-sky-200 bg-sky-50 text-sky-900',
};

function SeverityIcon({ severity }: { severity: WarningSeverity }) {
  if (severity === 'critical') return <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />;
  if (severity === 'warning') return <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />;
  return <Info className="h-4 w-4 shrink-0" aria-hidden="true" />;
}

interface WarningPanelProps {
  warnings: ExtractionWarning[];
  acknowledgedIds: ReadonlySet<string>;
  onToggleAcknowledge: (warningId: string) => void;
  onSelectNode: (nodeId: string) => void;
}

export function WarningPanel({
  warnings,
  acknowledgedIds,
  onToggleAcknowledge,
  onSelectNode,
}: WarningPanelProps) {
  const unresolved = warnings.filter((w) => !w.is_resolved).length;

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-semibold text-slate-900">
          Extraction warnings & missing-topic checks
        </h2>
        <span
          className={clsx(
            'rounded-full px-2.5 py-0.5 text-xs font-semibold',
            unresolved > 0 ? 'bg-amber-100 text-amber-800' : 'bg-emerald-100 text-emerald-800',
          )}
        >
          {unresolved} unresolved
        </span>
      </div>

      {warnings.length === 0 ? (
        <p className="mt-4 flex items-center gap-2 text-sm text-emerald-700">
          <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
          No validation warnings recorded for this extraction.
        </p>
      ) : (
        <ul className="mt-4 space-y-2">
          {warnings.map((warning) => {
            const resolved = warning.is_resolved || acknowledgedIds.has(warning.id);
            return (
              <li
                key={warning.id}
                className={clsx(
                  'rounded-lg border p-3 text-xs',
                  SEVERITY_STYLES[warning.severity],
                  resolved && 'opacity-75',
                )}
              >
                <div className="flex flex-wrap items-start gap-2">
                  <SeverityIcon severity={warning.severity} />
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold uppercase">{warning.severity}</span>
                      <span className="font-mono text-[10px] opacity-80">{warning.code}</span>
                      {warning.page_numbers.length > 0 && (
                        <span className="opacity-80">pp. {warning.page_numbers.join(', ')}</span>
                      )}
                    </div>
                    <p className="mt-1 text-slate-800">{warning.message}</p>
                    <div className="mt-2 flex flex-wrap items-center gap-3">
                      {warning.node_id && (
                        <button
                          type="button"
                          onClick={() => {
                            if (warning.node_id) onSelectNode(warning.node_id);
                          }}
                          className="font-medium underline underline-offset-2 hover:opacity-80"
                        >
                          Locate node
                        </button>
                      )}
                      {warning.is_resolved ? (
                        <span className="inline-flex items-center gap-1 font-medium">
                          <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                          Verified & resolved
                        </span>
                      ) : warning.severity === 'critical' ? (
                        <span className="font-medium">
                          Correct the syllabus against the cited PDF page before publishing.
                        </span>
                      ) : (
                        <label className="inline-flex cursor-pointer items-center gap-1.5 font-medium">
                          <input
                            type="checkbox"
                            checked={acknowledgedIds.has(warning.id)}
                            onChange={() => { onToggleAcknowledge(warning.id); }}
                            className="h-3.5 w-3.5 rounded border-slate-400"
                          />
                          Acknowledge after checking PDF
                        </label>
                      )}
                    </div>
                  </div>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

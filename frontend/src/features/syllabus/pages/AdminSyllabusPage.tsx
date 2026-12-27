import { useEffect, useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  CheckCircle2,
  ClipboardCheck,
  FileUp,
  History,
  Loader2,
  Play,
  ShieldAlert,
  UploadCloud,
  XCircle,
} from 'lucide-react';
import { clsx } from 'clsx';
import { EmptyState, ErrorState, LoadingState } from '@/components/ui';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { notificationService } from '@/services';
import type { ApprovalRequest, NotificationStatus, SyllabusEditRequest } from '@/types';
import { DocumentPreview } from '../components/DocumentPreview';
import { SyllabusEditor } from '../components/SyllabusEditor';
import { SyllabusTree } from '../components/SyllabusTree';
import { WarningPanel } from '../components/WarningPanel';

const LIST_KEY = ['admin', 'notifications'] as const;
const EXTRACTION_STAGES = [
  'loading_document',
  'extracting_text',
  'verifying_pages',
  'classifying_syllabus',
  'validating_clauses',
];

const STATUS_STYLES: Record<NotificationStatus, string> = {
  uploaded: 'bg-slate-100 text-slate-700',
  extracting: 'bg-sky-100 text-sky-800',
  extracted: 'bg-sky-100 text-sky-800',
  needs_review: 'bg-amber-100 text-amber-800',
  approved: 'bg-emerald-100 text-emerald-800',
  rejected: 'bg-red-100 text-red-800',
};

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${String(bytes)} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function AdminSyllabusPage() {
  useDocumentTitle('Official syllabus management');
  const queryClient = useQueryClient();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [revisionOfId, setRevisionOfId] = useState<string>('');
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [selectedPage, setSelectedPage] = useState<number | null>(null);
  const [pageTranscriptions, setPageTranscriptions] = useState<Record<number, string>>({});
  const [acknowledgedIds, setAcknowledgedIds] = useState<Set<string>>(new Set());
  const [verified, setVerified] = useState(false);
  const [reviewerNote, setReviewerNote] = useState('');
  const [showRejectForm, setShowRejectForm] = useState(false);
  const [rejectionReason, setRejectionReason] = useState('');

  const listQuery = useQuery({
    queryKey: LIST_KEY,
    queryFn: notificationService.list,
  });

  useEffect(() => {
    const items = listQuery.data?.notifications ?? [];
    if (items.length > 0 && !items.some((item) => item.id === selectedId)) {
      setSelectedId(items[0]?.id ?? null);
    }
  }, [listQuery.data, selectedId]);

  const invalidateAll = () => {
    void queryClient.invalidateQueries({ queryKey: LIST_KEY });
    if (selectedId) {
      void queryClient.invalidateQueries({
        queryKey: ['admin', 'notifications', selectedId, 'preview'],
      });
    }
  };

  const uploadMutation = useMutation({
    mutationFn: (variables: { file: File; revisionOfId: string | null }) =>
      notificationService.upload(variables.file, variables.revisionOfId),
    onSuccess: (notification) => {
      setUploadFile(null);
      setRevisionOfId('');
      setSelectedId(notification.id);
      void queryClient.invalidateQueries({ queryKey: LIST_KEY });
    },
  });

  const extractMutation = useMutation({
    mutationFn: notificationService.extract,
    onSettled: invalidateAll,
  });

  const saveMutation = useMutation({
    mutationFn: (variables: { id: string; payload: SyllabusEditRequest }) =>
      notificationService.saveSyllabus(variables.id, variables.payload),
    onSettled: invalidateAll,
  });

  const approveMutation = useMutation({
    mutationFn: (variables: { id: string; payload: ApprovalRequest }) =>
      notificationService.approve(variables.id, variables.payload),
    onSuccess: () => {
      setVerified(false);
      setReviewerNote('');
      invalidateAll();
    },
    onSettled: invalidateAll,
  });

  const rejectMutation = useMutation({
    mutationFn: (variables: { id: string; reason: string }) =>
      notificationService.reject(variables.id, variables.reason),
    onSuccess: () => {
      setRejectionReason('');
      setShowRejectForm(false);
      invalidateAll();
    },
  });

  const previewQuery = useQuery({
    queryKey: ['admin', 'notifications', selectedId, 'preview'],
    queryFn: () => {
      if (!selectedId) throw new Error('Select a notification before loading its preview.');
      return notificationService.getPreview(selectedId);
    },
    enabled: Boolean(selectedId),
    refetchInterval: extractMutation.isPending ? 1000 : false,
  });

  useEffect(() => {
    setAcknowledgedIds(new Set());
    setVerified(false);
    setSelectedNodeId(null);
    setSelectedPage(null);
    setPageTranscriptions({});
  }, [selectedId]);

  const notifications = listQuery.data?.notifications ?? [];
  const versions = listQuery.data?.versions ?? [];
  const preview = previewQuery.data;
  const warnings = preview?.warnings ?? [];
  const activeRun = preview?.extraction_runs[0];
  const unresolvedWarnings = warnings.filter((w) => !w.is_resolved).length;
  const pendingAcks = warnings.filter(
    (w) => !w.is_resolved && !acknowledgedIds.has(w.id),
  ).length;
  const canApprove =
    preview !== undefined &&
    preview.notification.status !== 'approved' &&
    preview.notification.status !== 'rejected' &&
    preview.nodes.length > 0 &&
    unresolvedWarnings === 0 &&
    pendingAcks === 0 &&
    verified;

  const toggleAcknowledge = (warningId: string) => {
    setAcknowledgedIds((current) => {
      const next = new Set(current);
      if (next.has(warningId)) next.delete(warningId);
      else next.add(warningId);
      return next;
    });
  };

  const handleUpload = (event: FormEvent) => {
    event.preventDefault();
    if (!uploadFile) return;
    uploadMutation.mutate({ file: uploadFile, revisionOfId: revisionOfId || null });
  };

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-bold text-slate-900">Official APPSC syllabus management</h1>
        <p className="mt-1 text-sm text-slate-600">
          Upload the official notification PDF, extract and verify every syllabus clause against its
          source page, then publish a new version. No extracted syllabus goes live without human
          verification.
        </p>
      </header>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
          <FileUp className="h-4 w-4 text-brand-600" aria-hidden="true" />
          Upload official notification
        </div>
        <form onSubmit={handleUpload} className="mt-3 flex flex-wrap items-end gap-3">
          <label className="min-w-[240px] flex-1 text-xs font-medium text-slate-700">
            Notification PDF
            <input
              type="file"
              accept="application/pdf,.pdf"
              onChange={(event) => { setUploadFile(event.target.files?.[0] ?? null); }}
              className="mt-1 block w-full text-xs text-slate-700 file:mr-3 file:rounded-md file:border-0 file:bg-slate-100 file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-slate-700 hover:file:bg-slate-200"
            />
          </label>
          <label className="min-w-[200px] text-xs font-medium text-slate-700">
            Revision of (optional)
            <select
              value={revisionOfId}
              onChange={(event) => { setRevisionOfId(event.target.value); }}
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2 py-1.5 text-xs text-slate-900"
            >
              <option value="">None — new notification</option>
              {notifications
                .filter((item) => item.status === 'approved')
                .map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.notification_number ?? item.title}
                  </option>
                ))}
            </select>
          </label>
          <button
            type="submit"
            disabled={!uploadFile || uploadMutation.isPending}
            className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-xs font-semibold text-white hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {uploadMutation.isPending ? (
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            ) : (
              <UploadCloud className="h-4 w-4" aria-hidden="true" />
            )}
            Upload PDF
          </button>
        </form>
        {uploadMutation.isError && (
          <p role="alert" className="mt-3 text-xs text-red-700">
            {uploadMutation.error.message}
          </p>
        )}
      </section>

      {listQuery.isPending ? (
        <LoadingState label="Loading official notifications…" />
      ) : listQuery.isError ? (
        <ErrorState
          title="Unable to load notifications"
          message={listQuery.error.message}
          onRetry={() => void listQuery.refetch()}
        />
      ) : notifications.length === 0 ? (
        <EmptyState
          title="No notifications yet"
          description="Upload an official APPSC Group 2 notification PDF to begin extraction."
        />
      ) : (
        <div className="grid gap-6 xl:grid-cols-[280px_minmax(0,1fr)]">
          <aside className="space-y-4">
            <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <h2 className="text-sm font-semibold text-slate-900">Notifications</h2>
              <ul className="mt-3 space-y-2">
                {notifications.map((item) => (
                  <li key={item.id}>
                    <button
                      type="button"
                      onClick={() => { setSelectedId(item.id); }}
                      className={clsx(
                        'w-full rounded-lg border p-3 text-left transition-colors',
                        selectedId === item.id
                          ? 'border-brand-500 bg-brand-50/60'
                          : 'border-slate-200 hover:bg-slate-50',
                      )}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate text-xs font-semibold text-slate-900">
                          {item.notification_number ?? item.title}
                        </span>
                        <span
                          className={clsx(
                            'shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold capitalize',
                            STATUS_STYLES[item.status],
                          )}
                        >
                          {item.status.replace('_', ' ')}
                        </span>
                      </div>
                      <p className="mt-1 truncate text-[11px] text-slate-500">
                        {item.original_filename} · {item.page_count} pp ·{' '}
                        {formatBytes(item.file_size_bytes)}
                      </p>
                    </button>
                  </li>
                ))}
              </ul>
            </section>

            <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                <History className="h-4 w-4 text-brand-600" aria-hidden="true" />
                Version history
              </div>
              {versions.length === 0 ? (
                <p className="mt-3 text-xs text-slate-500">No approved versions yet.</p>
              ) : (
                <ul className="mt-3 space-y-2">
                  {versions.map((version) => (
                    <li
                      key={version.id}
                      className="rounded-lg border border-slate-200 p-2.5 text-xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono font-semibold text-slate-800">
                          {version.version_code}
                        </span>
                        {version.is_current && (
                          <span className="rounded bg-emerald-100 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-800">
                            Active
                          </span>
                        )}
                      </div>
                      <p className="mt-1 text-[11px] text-slate-500">
                        {version.notification_number ?? version.title}
                        {version.approved_at && ` · ${version.approved_at.slice(0, 10)}`}
                      </p>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </aside>

          <div className="min-w-0 space-y-6">
            {previewQuery.isPending ? (
              <LoadingState label="Loading extraction preview…" />
            ) : previewQuery.isError ? (
              <ErrorState
                title="Unable to load preview"
                message={previewQuery.error.message}
                onRetry={() => void previewQuery.refetch()}
              />
            ) : preview ? (
              <>
                <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <h2 className="text-lg font-bold text-slate-900">
                        {preview.notification.notification_number ?? preview.notification.title}
                      </h2>
                      <p className="mt-0.5 text-xs text-slate-500">
                        {preview.notification.examination_name ?? 'APPSC Group 2'} ·{' '}
                        {preview.notification.page_count} pages · SHA-256{' '}
                        <span className="font-mono">{preview.notification.file_sha256.slice(0, 12)}…</span>
                      </p>
                      {preview.notification.rejection_reason && (
                        <p className="mt-2 text-xs text-red-700">
                          Rejection reason: {preview.notification.rejection_reason}
                        </p>
                      )}
                    </div>
                    <button
                      type="button"
                      onClick={() => { extractMutation.mutate(preview.notification.id); }}
                      disabled={
                        extractMutation.isPending || preview.notification.status === 'approved'
                      }
                      className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-xs font-semibold text-white hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      {extractMutation.isPending ? (
                        <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                      ) : (
                        <Play className="h-4 w-4" aria-hidden="true" />
                      )}
                      {preview.nodes.length > 0 ? 'Re-extract PDF' : 'Extract syllabus'}
                    </button>
                  </div>

                  {extractMutation.isPending && (
                    <div
                      role="status"
                      aria-live="polite"
                      className="mt-4 rounded-lg border border-sky-200 bg-sky-50 p-4"
                    >
                      <div className="flex items-center gap-2 text-xs font-semibold text-sky-900">
                        <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                        Extraction in progress
                      </div>
                      <p className="mt-2 text-xs text-sky-800">
                        {activeRun?.stage ?? 'Starting…'} · {activeRun?.progress_percent ?? 0}%
                      </p>
                      <div
                        role="progressbar"
                        aria-label="Syllabus extraction progress"
                        aria-valuemin={0}
                        aria-valuemax={100}
                        aria-valuenow={activeRun?.progress_percent ?? 0}
                        className="mt-2 h-1.5 w-full rounded-full bg-sky-200"
                      >
                        <div
                          className="h-full rounded-full bg-brand-600 transition-all"
                          style={{ width: `${String(activeRun?.progress_percent ?? 0)}%` }}
                        />
                      </div>
                      <ol className="mt-2 flex flex-wrap gap-2">
                        {EXTRACTION_STAGES.map((stage) => (
                          <li
                            key={stage}
                            className="rounded bg-white px-2 py-1 font-mono text-[10px] text-sky-800"
                          >
                            {stage}
                          </li>
                        ))}
                      </ol>
                    </div>
                  )}

                  {extractMutation.isError && (
                    <p role="alert" className="mt-3 rounded-lg bg-red-50 px-3 py-2 text-xs text-red-800">
                      {extractMutation.error.message}
                    </p>
                  )}

                  {preview.extraction_runs.length > 0 && (
                    <div className="mt-4 rounded-lg border border-slate-200 bg-slate-50 p-3">
                      <h3 className="text-xs font-semibold text-slate-700">Extraction runs</h3>
                      <ul className="mt-2 space-y-2">
                        {preview.extraction_runs.map((run) => (
                          <li key={run.id} className="text-[11px] text-slate-600">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="font-semibold capitalize text-slate-800">
                                {run.status}
                              </span>
                              <span className="font-mono">{run.stage}</span>
                              <span>{run.progress_percent}%</span>
                              <span>{run.pages_processed} pages processed</span>
                              {run.classifier_model && <span>{run.classifier_model}</span>}
                            </div>
                            <div className="mt-1 h-1.5 w-full rounded-full bg-slate-200">
                              <div
                                className="h-full rounded-full bg-brand-600"
                                style={{ width: `${String(run.progress_percent)}%` }}
                              />
                            </div>
                            {run.error_message && (
                              <p className="mt-1 text-red-700">{run.error_message}</p>
                            )}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </section>

                <div className="grid gap-6 lg:grid-cols-2">
                  <DocumentPreview
                    notificationId={preview.notification.id}
                    filename={preview.notification.original_filename}
                    pages={preview.pages}
                    selectedPage={selectedPage}
                    manualTranscriptions={pageTranscriptions}
                    onSelectPage={setSelectedPage}
                    onTranscribePage={(pageNumber, text) => {
                      setPageTranscriptions((current) => ({ ...current, [pageNumber]: text }));
                    }}
                  />
                  <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                    <h2 className="text-sm font-semibold text-slate-900">
                      Extracted syllabus preview
                    </h2>
                    <p className="mt-0.5 text-xs text-slate-500">
                      {preview.nodes.length} nodes with source page provenance
                    </p>
                    <div className="mt-4 max-h-[620px] overflow-auto pr-1">
                      <SyllabusTree
                        nodes={preview.hierarchy}
                        selectedNodeId={selectedNodeId}
                        onSelectNode={setSelectedNodeId}
                      />
                    </div>
                  </section>
                </div>

                <WarningPanel
                  warnings={warnings}
                  acknowledgedIds={acknowledgedIds}
                  onToggleAcknowledge={toggleAcknowledge}
                  onSelectNode={(nodeId) => { setSelectedNodeId(nodeId); }}
                />

                <SyllabusEditor
                  key={`${preview.notification.id}-${preview.notification.updated_at ?? ''}-${preview.extraction_runs[0]?.id ?? ''}`}
                  nodes={preview.nodes}
                  hierarchy={preview.hierarchy}
                  notification={preview.notification}
                  pageCount={preview.notification.page_count}
                  saving={saveMutation.isPending}
                  saveError={saveMutation.isError ? saveMutation.error.message : null}
                  selectedNodeId={selectedNodeId}
                  onSelectNode={setSelectedNodeId}
                  onSelectPage={setSelectedPage}
                  onSave={async ({ nodes, metadata }) => {
                    await saveMutation.mutateAsync({
                      id: preview.notification.id,
                      payload: {
                        nodes,
                        notification_number: metadata.notification_number || null,
                        notification_date: metadata.notification_date || null,
                        examination_name: metadata.examination_name || null,
                        exam_year: metadata.exam_year ? Number(metadata.exam_year) : null,
                        acknowledge_warning_ids: [...acknowledgedIds],
                        manual_transcriptions: Object.entries(pageTranscriptions).map(
                          ([pageNumber, text]) => ({ page_number: Number(pageNumber), text }),
                        ),
                      },
                    });
                    setAcknowledgedIds(new Set());
                    setPageTranscriptions({});
                  }}
                />

                <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                  <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                    <ClipboardCheck className="h-4 w-4 text-brand-600" aria-hidden="true" />
                    Human verification & publication
                  </div>
                  <p className="mt-1 text-xs text-slate-600">
                    Publication requires a verified review and zero unresolved warnings. Approving
                    creates a new immutable syllabus version and archives the previous active one.
                  </p>

                  <div className="mt-4 space-y-3">
                    <label className="flex cursor-pointer items-start gap-2 text-xs font-medium text-slate-800">
                      <input
                        type="checkbox"
                        checked={verified}
                        onChange={(event) => { setVerified(event.target.checked); }}
                        disabled={preview.notification.status === 'approved'}
                        className="mt-0.5 h-4 w-4 rounded border-slate-400"
                      />
                      I have compared every extracted clause, page reference, and exam rule against
                      the official PDF.
                    </label>
                    <input
                      type="text"
                      aria-label="Reviewer note"
                      placeholder="Optional reviewer note"
                      value={reviewerNote}
                      onChange={(event) => { setReviewerNote(event.target.value); }}
                      className="w-full rounded-md border border-slate-300 px-3 py-2 text-xs text-slate-900"
                    />
                    {unresolvedWarnings > 0 && (
                      <p className="flex items-center gap-1.5 text-xs text-amber-800">
                        <ShieldAlert className="h-4 w-4" aria-hidden="true" />
                        {unresolvedWarnings} unresolved warning(s). Acknowledge and save the draft
                        before approval.
                      </p>
                    )}
                    {approveMutation.isError && (
                      <p role="alert" className="text-xs text-red-700">
                        {approveMutation.error.message}
                      </p>
                    )}
                    <div className="flex flex-wrap items-center gap-3">
                      <button
                        type="button"
                        disabled={!canApprove || approveMutation.isPending}
                        onClick={() => { approveMutation.mutate({
                            id: preview.notification.id,
                            payload: {
                              verified: true,
                              reviewer_note: reviewerNote || null,
                            },
                          }); }
                        }
                        className="inline-flex items-center gap-2 rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-50"
                      >
                        {approveMutation.isPending ? (
                          <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                        ) : (
                          <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                        )}
                        Approve & publish version
                      </button>
                      {preview.notification.status !== 'approved' && (
                        <button
                          type="button"
                          onClick={() => { setShowRejectForm((value) => !value); }}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-red-300 px-3 py-2 text-xs font-semibold text-red-700 hover:bg-red-50"
                        >
                          <XCircle className="h-4 w-4" aria-hidden="true" />
                          Reject extraction
                        </button>
                      )}
                    </div>

                    {showRejectForm && (
                      <div className="rounded-lg border border-red-200 bg-red-50 p-3">
                        <label className="block text-xs font-medium text-red-900">
                          Reason for rejection
                          <textarea
                            rows={2}
                            value={rejectionReason}
                            onChange={(event) => { setRejectionReason(event.target.value); }}
                            className="mt-1 w-full rounded-md border border-red-300 bg-white px-2 py-1.5 text-xs text-slate-900"
                          />
                        </label>
                        {rejectMutation.isError && (
                          <p role="alert" className="mt-2 text-xs text-red-800">
                            {rejectMutation.error.message}
                          </p>
                        )}
                        <button
                          type="button"
                          disabled={rejectionReason.trim().length < 3 || rejectMutation.isPending}
                          onClick={() => { rejectMutation.mutate({
                              id: preview.notification.id,
                              reason: rejectionReason.trim(),
                            }); }
                          }
                          className="mt-2 rounded-md bg-red-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-red-700 disabled:opacity-50"
                        >
                          Confirm rejection
                        </button>
                      </div>
                    )}
                  </div>
                </section>
              </>
            ) : (
              <EmptyState
                title="Select a notification"
                description="Choose an uploaded notification to inspect its extraction."
              />
            )}
          </div>
        </div>
      )}
    </div>
  );
}

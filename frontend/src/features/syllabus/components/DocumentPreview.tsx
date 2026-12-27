import { useEffect, useState } from 'react';
import { AlertTriangle, ExternalLink, FileText, Loader2 } from 'lucide-react';
import { clsx } from 'clsx';
import { notificationService } from '@/services';
import type { ExtractionPage } from '@/types';
import { ErrorState } from '@/components/ui';

interface DocumentPreviewProps {
  notificationId: string;
  filename: string;
  pages: ExtractionPage[];
  selectedPage: number | null;
  manualTranscriptions: Record<number, string>;
  onSelectPage: (pageNumber: number) => void;
  onTranscribePage: (pageNumber: number, text: string) => void;
}

export function DocumentPreview({
  notificationId,
  filename,
  pages,
  selectedPage,
  manualTranscriptions,
  onSelectPage,
  onTranscribePage,
}: DocumentPreviewProps) {
  const [objectUrl, setObjectUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    let createdUrl: string | null = null;
    setLoading(true);
    setError(null);
    setObjectUrl(null);

    void (async () => {
      try {
        const blob = await notificationService.fetchDocumentBlob(notificationId);
        createdUrl = URL.createObjectURL(blob);
        if (cancelled) {
          URL.revokeObjectURL(createdUrl);
          return;
        }
        setObjectUrl(createdUrl);
      } catch (caught) {
        if (!cancelled) {
          setError(caught instanceof Error ? caught.message : 'Unable to load the original PDF.');
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();

    return () => {
      cancelled = true;
      if (createdUrl) URL.revokeObjectURL(createdUrl);
    };
  }, [notificationId]);

  const activePage = pages.find((page) => page.page_number === selectedPage) ?? pages[0] ?? null;
  const iframeSrc = objectUrl
    ? `${objectUrl}${activePage ? `#page=${String(activePage.page_number)}` : ''}`
    : '';

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">Original notification PDF</h2>
          <p className="mt-0.5 text-xs text-slate-500">{filename}</p>
        </div>
        {objectUrl && (
          <a
            href={objectUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
            Open PDF
          </a>
        )}
      </div>

      {loading ? (
        <div className="mt-4 flex items-center gap-2 text-sm text-slate-500">
          <Loader2 className="h-4 w-4 animate-spin text-brand-600" aria-hidden="true" />
          Loading private document…
        </div>
      ) : error ? (
        <div className="mt-4">
          <ErrorState title="PDF unavailable" message={error} />
        </div>
      ) : (
        <iframe
          title={`Original PDF preview: ${filename}`}
          src={iframeSrc}
          className="mt-4 h-[460px] w-full rounded-lg border border-slate-200 bg-slate-50"
        />
      )}

      {pages.length > 0 && (
        <div className="mt-4">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-600">
            Extracted page text
          </h3>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {pages.map((page) => (
              <button
                key={page.page_number}
                type="button"
                onClick={() => { onSelectPage(page.page_number); }}
                className={clsx(
                  'inline-flex items-center gap-1 rounded-md border px-2 py-1 text-xs font-medium',
                  activePage?.page_number === page.page_number
                    ? 'border-brand-500 bg-brand-50 text-brand-800'
                    : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50',
                )}
              >
                <FileText className="h-3 w-3" aria-hidden="true" />
                Page {page.page_number}
                {!page.is_readable && (
                  <AlertTriangle className="h-3 w-3 text-amber-600" aria-hidden="true" />
                )}
              </button>
            ))}
          </div>
          {activePage && (
            <div className="mt-3 rounded-lg border border-slate-200 bg-slate-50 p-3">
              <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-500">
                <span>Method: {activePage.extraction_method}</span>
                <span>{activePage.char_count} characters</span>
                {!activePage.is_readable && (
                  <span className="font-medium text-amber-700">Unreadable — manual transcription required</span>
                )}
              </div>
              <pre className="mt-2 max-h-56 overflow-auto whitespace-pre-wrap font-mono text-[11px] leading-relaxed text-slate-800">
                {activePage.text || '(No selectable text on this page)'}
              </pre>
              <label className="mt-3 block text-[11px] font-medium text-slate-700">
                Verified page transcription (correct OCR or transcribe unreadable text)
                <textarea
                  rows={5}
                  value={manualTranscriptions[activePage.page_number] ?? activePage.text}
                  onChange={(event) => {
                    onTranscribePage(activePage.page_number, event.target.value);
                  }}
                  className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2 py-1.5 font-mono text-[11px] text-slate-900"
                />
                <span className="mt-1 block font-normal text-slate-500">
                  Saving verified text keeps the original PDF and extracted text unchanged.
                </span>
              </label>
            </div>
          )}
        </div>
      )}
    </section>
  );
}

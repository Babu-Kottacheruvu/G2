import { useMemo, useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2, FilePlus2, Sparkles } from 'lucide-react';
import { ErrorState, LoadingState } from '@/components/ui';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { currentAffairsService, type CurrentAffairPayload } from '../api/currentAffairsService';
import type { CurrentAffairEntry, CurrentAffairQuestion } from '../types';

const categories = [
  'andhra_pradesh',
  'national',
  'international',
  'economy',
  'science_technology',
  'environment',
  'government_schemes',
  'appointments',
  'awards',
  'sports',
];

function today() {
  const now = new Date();
  return `${String(now.getFullYear())}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
}

function editableQuestion({
  question,
  question_te,
  options,
  correct_option_id,
  explanation_en,
  explanation_te,
}: CurrentAffairQuestion): Omit<CurrentAffairQuestion, 'id'> {
  return {
    question,
    question_te,
    options,
    ...(correct_option_id ? { correct_option_id } : {}),
    ...(explanation_en !== undefined ? { explanation_en } : {}),
    ...(explanation_te !== undefined ? { explanation_te } : {}),
  };
}

export function AdminCurrentAffairsPage() {
  useDocumentTitle('Current-affairs management');
  const queryClient = useQueryClient();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [filterState, setFilterState] = useState('');
  const [search, setSearch] = useState('');
  const [formError, setFormError] = useState('');
  const [sourceMaterial, setSourceMaterial] = useState('');
  const [form, setForm] = useState({
    title: '',
    title_te: '',
    published_on: today(),
    category: 'andhra_pradesh',
    summary: '',
    summary_te: '',
    content: '',
    content_te: '',
    appsc_relevance: '',
    source_published_on: today(),
    publication_name: '',
    original_url: '',
    subject_id: '',
    topic_id: '',
    questions: '[]',
  });
  const listQuery = useQuery({
    queryKey: ['admin', 'current-affairs', filterState, search],
    queryFn: () =>
      currentAffairsService.listAdmin({
        ...(filterState ? { state: filterState } : {}),
        ...(search.trim() ? { q: search.trim() } : {}),
      }),
  });
  const syllabusOptionsQuery = useQuery({
    queryKey: ['admin', 'current-affairs', 'syllabus-options'],
    queryFn: currentAffairsService.syllabusOptions,
  });
  const historyQuery = useQuery({
    queryKey: ['admin', 'current-affairs', selectedId, 'history'],
    queryFn: () => currentAffairsService.history(selectedId ?? ''),
    enabled: Boolean(selectedId),
  });
  const entry = useMemo(
    () => listQuery.data?.entries.find((item) => item.id === selectedId) ?? null,
    [listQuery.data?.entries, selectedId],
  );
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ['admin', 'current-affairs'] });
    void queryClient.invalidateQueries({ queryKey: ['current-affairs'] });
  };
  const saveMutation = useMutation({
    mutationFn: (payload: CurrentAffairPayload) =>
      selectedId
        ? currentAffairsService.update(selectedId, payload)
        : currentAffairsService.create(payload),
    onSuccess: (saved) => {
      setSelectedId(saved.id);
      setFormError('');
      refresh();
    },
  });
  const generateMutation = useMutation({
    mutationFn: () => {
      if (!selectedId) throw new Error('Save the manual draft before requesting AI preparation.');
      if (sourceMaterial.trim().length < 20) {
        throw new Error('Provide at least 20 characters of original source text.');
      }
      return currentAffairsService.generate(selectedId, sourceMaterial);
    },
    onSuccess: (saved) => {
      setForm((previous) => ({
        ...previous,
        title: saved.title,
        title_te: saved.title_te ?? '',
        summary: saved.summary,
        summary_te: saved.summary_te ?? '',
        content: saved.content ?? '',
        content_te: saved.content_te ?? '',
        appsc_relevance: saved.appsc_relevance,
        questions: JSON.stringify(
          saved.questions.map(editableQuestion),
          null,
          2,
        ),
      }));
      refresh();
    },
  });
  const transitionMutation = useMutation({
    mutationFn: (action: 'submit' | 'verify' | 'publish' | 'archive') => {
      if (!selectedId) throw new Error('Select an entry first.');
      return currentAffairsService.transition(selectedId, action);
    },
    onSuccess: refresh,
  });

  function startNew() {
    setSelectedId(null);
    setFormError('');
    setSourceMaterial('');
    setForm({
      title: '',
      title_te: '',
      published_on: today(),
      category: 'andhra_pradesh',
      summary: '',
      summary_te: '',
      content: '',
      content_te: '',
      appsc_relevance: '',
      source_published_on: today(),
      publication_name: '',
      original_url: '',
      subject_id: '',
      topic_id: '',
      questions: '[]',
    });
  }

  function editEntry(item: CurrentAffairEntry) {
    setSelectedId(item.id);
    setFormError('');
    const firstSource = item.sources[0];
    setSourceMaterial(firstSource?.source_excerpt ?? '');
    setForm({
      title: item.title,
      title_te: item.title_te ?? '',
      published_on: item.published_on,
      category: item.category,
      summary: item.summary,
      summary_te: item.summary_te ?? '',
      content: item.content ?? '',
      content_te: item.content_te ?? '',
      appsc_relevance: item.appsc_relevance,
      source_published_on: firstSource?.source_published_on ?? item.source_published_on ?? today(),
      publication_name: firstSource?.publication_name ?? '',
      original_url: firstSource?.original_url ?? '',
      subject_id: item.subject_id ?? '',
      topic_id: item.topic_id ?? '',
      questions: JSON.stringify(
        item.questions.map(editableQuestion),
        null,
        2,
      ),
    });
  }

  function save(event: FormEvent) {
    event.preventDefault();
    setFormError('');
    try {
      const questions = JSON.parse(form.questions) as CurrentAffairPayload['questions'];
      const payload: CurrentAffairPayload = {
        title: form.title,
        title_te: form.title_te,
        published_on: form.published_on,
        category: form.category,
        summary: form.summary,
        summary_te: form.summary_te,
        content: form.content,
        content_te: form.content_te,
        appsc_relevance: form.appsc_relevance,
        source_published_on: form.source_published_on,
        sources: [
          {
            publication_name: form.publication_name,
            original_url: form.original_url,
            source_published_on: form.source_published_on,
          },
        ],
        subject_id: form.subject_id || null,
        topic_id: form.topic_id || null,
        questions,
      };
      saveMutation.mutate(payload);
    } catch (error) {
      setFormError(
        error instanceof Error ? `Practice questions must be valid JSON: ${error.message}` : 'Invalid question JSON.',
      );
    }
  }

  function setField(name: keyof typeof form, value: string) {
    setForm((previous) => ({ ...previous, [name]: value }));
  }

  const action =
    entry?.workflow_state === 'DRAFT' || entry?.workflow_state === 'AI_GENERATED'
      ? 'submit'
      : entry?.workflow_state === 'UNDER_REVIEW'
        ? 'verify'
        : entry?.workflow_state === 'VERIFIED'
          ? 'publish'
          : entry?.workflow_state === 'PUBLISHED'
            ? 'archive'
            : null;

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.16em] text-violet-700">
            Human-verified publication
          </p>
          <h1 className="mt-2 text-3xl font-semibold tracking-tight text-slate-950">
            Daily current affairs
          </h1>
          <p className="mt-2 text-sm text-slate-600">
            AI assists with drafts only; source verification and publication remain administrator actions.
          </p>
        </div>
        <button
          type="button"
          onClick={startNew}
          className="inline-flex min-h-10 items-center gap-2 rounded-md bg-violet-700 px-4 text-sm font-semibold text-white"
        >
          <FilePlus2 className="h-4 w-4" aria-hidden="true" /> New draft
        </button>
      </header>

      <div className="grid gap-5 xl:grid-cols-[minmax(280px,0.75fr)_minmax(0,1.25fr)]">
        <section className="space-y-3">
          <label className="sr-only" htmlFor="ca-admin-search">Search editorial entries</label>
          <input
            id="ca-admin-search"
            value={search}
            onChange={(event) => { setSearch(event.target.value); }}
            placeholder="Search drafts and published articles"
            className="min-h-10 w-full rounded-md border border-slate-300 bg-white px-3 text-sm"
          />
          <label className="sr-only" htmlFor="ca-workflow-filter">Filter by workflow status</label>
          <select
            id="ca-workflow-filter"
            value={filterState}
            onChange={(event) => { setFilterState(event.target.value); }}
            className="min-h-10 w-full rounded-md border border-slate-300 bg-white px-3 text-sm"
          >
            <option value="">All workflow states</option>
            {['DRAFT', 'AI_GENERATED', 'UNDER_REVIEW', 'VERIFIED', 'PUBLISHED', 'ARCHIVED'].map((state) => (
              <option key={state} value={state}>{state.replace('_', ' ')}</option>
            ))}
          </select>
          {listQuery.isPending ? <LoadingState label="Loading editorial queue..." /> : null}
          {listQuery.isError ? (
            <ErrorState
              title="Editorial queue unavailable"
              message={listQuery.error.message}
              onRetry={() => void listQuery.refetch()}
            />
          ) : null}
          {listQuery.data?.entries.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => { editEntry(item); }}
              className={`w-full rounded-lg border bg-white p-4 text-left ${
                selectedId === item.id ? 'border-violet-500 ring-1 ring-violet-200' : 'border-slate-200'
              }`}
            >
              <span className="text-xs font-bold uppercase tracking-wide text-violet-700">
                {item.workflow_state.replace('_', ' ')}
              </span>
              <span className="mt-1 block font-semibold text-slate-900">{item.title}</span>
              <span className="mt-1 block text-xs text-slate-500">
                {item.category} · {item.published_on}
              </span>
            </button>
          ))}
        </section>

        <section className="space-y-5 rounded-xl border border-slate-200 bg-white p-4 sm:p-6">
          <form onSubmit={save} className="space-y-4">
            <div className="grid gap-3 md:grid-cols-2">
              <Field label="Headline (English)" value={form.title} onChange={(v) => { setField('title', v); }} required />
              <Field label="Headline (Telugu)" value={form.title_te} onChange={(v) => { setField('title_te', v); }} required />
              <Field label="Publication date" type="date" value={form.published_on} onChange={(v) => { setField('published_on', v); }} required />
              <label className="grid gap-1 text-xs font-semibold text-slate-700">
                Category
                <select
                  value={form.category}
                  onChange={(event) => { setField('category', event.target.value); }}
                  className="min-h-10 rounded-md border border-slate-300 px-3 text-sm font-normal"
                >
                  {categories.map((category) => <option key={category} value={category}>{category.replaceAll('_', ' ')}</option>)}
                </select>
              </label>
              <Field label="Source publication" value={form.publication_name} onChange={(v) => { setField('publication_name', v); }} required />
              <Field label="Original source URL" type="url" value={form.original_url} onChange={(v) => { setField('original_url', v); }} required />
              <Field label="Source publication date" type="date" value={form.source_published_on} onChange={(v) => { setField('source_published_on', v); }} required />
              <label className="grid gap-1 text-xs font-semibold text-slate-700">
                Related syllabus subject
                <select
                  value={form.subject_id}
                  onChange={(event) => {
                    setField('subject_id', event.target.value);
                    setField('topic_id', '');
                  }}
                  className="min-h-10 rounded-md border border-slate-300 px-3 text-sm font-normal"
                >
                  <option value="">Not linked</option>
                  {syllabusOptionsQuery.data?.subjects.map((subject) => (
                    <option key={subject.id} value={subject.id}>{subject.title}</option>
                  ))}
                </select>
              </label>
              <label className="grid gap-1 text-xs font-semibold text-slate-700">
                Related syllabus topic
                <select
                  value={form.topic_id}
                  onChange={(event) => { setField('topic_id', event.target.value); }}
                  className="min-h-10 rounded-md border border-slate-300 px-3 text-sm font-normal"
                >
                  <option value="">Not linked</option>
                  {syllabusOptionsQuery.data?.topics
                    .filter((topic) => !form.subject_id || topic.subject_id === form.subject_id)
                    .map((topic) => <option key={topic.id} value={topic.id}>{topic.title}</option>)}
                </select>
              </label>
            </div>
            <TextField label="Short summary (English)" value={form.summary} onChange={(v) => { setField('summary', v); }} />
            <TextField label="Short summary (Telugu)" value={form.summary_te} onChange={(v) => { setField('summary_te', v); }} />
            <TextField label="Detailed explanation (English)" value={form.content} onChange={(v) => { setField('content', v); }} rows={5} />
            <TextField label="వివరణ (తెలుగు)" value={form.content_te} onChange={(v) => { setField('content_te', v); }} rows={5} />
            <TextField label="APPSC examination relevance" value={form.appsc_relevance} onChange={(v) => { setField('appsc_relevance', v); }} rows={3} />
            <TextField
              label="Practice MCQs (JSON array with question, question_te, options A-D, correct_option_id, explanation_en, explanation_te)"
              value={form.questions}
              onChange={(v) => { setField('questions', v); }}
              rows={6}
            />
            {formError ? <p role="alert" className="text-sm text-red-700">{formError}</p> : null}
            {saveMutation.isError ? <p role="alert" className="text-sm text-red-700">{saveMutation.error.message}</p> : null}
            <button
              type="submit"
              disabled={saveMutation.isPending || entry?.workflow_state === 'VERIFIED' || entry?.workflow_state === 'PUBLISHED' || entry?.workflow_state === 'ARCHIVED'}
              className="min-h-10 rounded-md bg-slate-900 px-4 text-sm font-semibold text-white disabled:opacity-50"
            >
              {saveMutation.isPending ? 'Saving…' : selectedId ? 'Save draft version' : 'Create draft'}
            </button>
          </form>

          {selectedId && (entry?.workflow_state === 'DRAFT' || entry?.workflow_state === 'AI_GENERATED') ? (
            <section className="space-y-3 border-t border-slate-200 pt-4">
              <label className="grid gap-1 text-xs font-semibold text-slate-700">
                Original source material for AI draft preparation
                <textarea
                  rows={5}
                  value={sourceMaterial}
                  onChange={(event) => { setSourceMaterial(event.target.value); }}
                  className="rounded-md border border-slate-300 p-3 text-sm font-normal"
                  placeholder="Paste text from the source above. AI will not fetch or create source links."
                />
              </label>
              {generateMutation.isError ? <p role="alert" className="text-sm text-red-700">{generateMutation.error.message}</p> : null}
              <button
                type="button"
                onClick={() => { generateMutation.mutate(); }}
                disabled={generateMutation.isPending}
                className="inline-flex min-h-10 items-center gap-2 rounded-md border border-violet-300 px-4 text-sm font-semibold text-violet-900 disabled:opacity-50"
              >
                <Sparkles className="h-4 w-4" aria-hidden="true" />
                {generateMutation.isPending ? 'Preparing…' : 'Prepare with AI'}
              </button>
            </section>
          ) : null}

          {entry ? (
            <section className="space-y-3 border-t border-slate-200 pt-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 className="font-semibold text-slate-900">
                  Workflow: {entry.workflow_state.replace('_', ' ')}
                </h2>
                {action ? (
                  <button
                    type="button"
                    onClick={() => { transitionMutation.mutate(action); }}
                    disabled={transitionMutation.isPending}
                    className="inline-flex min-h-10 items-center gap-2 rounded-md bg-emerald-700 px-4 text-sm font-semibold text-white disabled:opacity-50"
                  >
                    <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                    {transitionMutation.isPending ? 'Saving…' : `Move to ${action === 'submit' ? 'review' : action}`}
                  </button>
                ) : null}
              </div>
              {entry.workflow_state === 'UNDER_REVIEW' ? (
                <p className="text-xs leading-5 text-amber-800">
                  Verification confirms that source URLs, dates, and bilingual content have been checked.
                </p>
              ) : null}
              {transitionMutation.isError ? <p role="alert" className="text-sm text-red-700">{transitionMutation.error.message}</p> : null}
              {historyQuery.isPending ? <p className="text-xs text-slate-500">Loading version history…</p> : null}
              {historyQuery.isError ? <p role="alert" className="text-xs text-red-700">{historyQuery.error.message}</p> : null}
              <ol className="space-y-1 text-xs text-slate-600">
                {historyQuery.data?.versions.map((version) => (
                  <li key={version.version}>
                    v{version.version} · {version.action} · {version.workflow_state} · {version.created_at}
                  </li>
                ))}
              </ol>
            </section>
          ) : null}
        </section>
      </div>
    </div>
  );
}

function Field({
  label,
  value,
  onChange,
  type = 'text',
  required = false,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  type?: string;
  required?: boolean;
}) {
  return (
    <label className="grid gap-1 text-xs font-semibold text-slate-700">
      {label}
      <input
        type={type}
        value={value}
        required={required}
        onChange={(event) => { onChange(event.target.value); }}
        className="min-h-10 rounded-md border border-slate-300 px-3 text-sm font-normal"
      />
    </label>
  );
}

function TextField({
  label,
  value,
  onChange,
  rows = 3,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  rows?: number;
}) {
  return (
    <label className="grid gap-1 text-xs font-semibold text-slate-700">
      {label}
      <textarea
        rows={rows}
        value={value}
        onChange={(event) => { onChange(event.target.value); }}
        className="rounded-md border border-slate-300 p-3 text-sm font-normal leading-6"
      />
    </label>
  );
}

import { useEffect, useMemo, useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Check, CircleAlert, FilePlus2, Sparkles } from 'lucide-react';
import { EmptyState, ErrorState, LoadingState } from '@/components/ui';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { notificationService } from '@/services';
import type { SyllabusTreeNode } from '@/types';
import { lessonService } from '@/features/lessons/api/lessonService';
import { quizService } from '../api/quizService';
import {
  filterApprovedReferences,
  getCurrentQuestionVersions,
  getQuestionTypeLabel,
} from '../utils';
import {
  QUESTION_TYPE_OPTIONS,
  type AdminQuestion,
  type Difficulty,
  type OptionId,
  type QuestionDraft,
  type VerificationStatus,
} from '../types';

const optionIds: OptionId[] = ['A', 'B', 'C', 'D'];
const statuses: { value: VerificationStatus | 'all'; label: string }[] = [
  { value: 'all', label: 'All statuses' },
  { value: 'draft', label: 'Draft' },
  { value: 'pending_review', label: 'Pending review' },
  { value: 'verified', label: 'Verified' },
  { value: 'rejected', label: 'Rejected' },
];

function flattenNodes(nodes: SyllabusTreeNode[]): SyllabusTreeNode[] {
  return nodes.flatMap((node) => [node, ...flattenNodes(node.children)]);
}

function createBlankDraft(versionId = ''): QuestionDraft {
  return {
    syllabus_version_id: versionId,
    stage_node_id: null,
    paper_node_id: null,
    subject_node_id: '',
    unit_node_id: '',
    topic_node_id: '',
    question_type: 'single_choice',
    difficulty: 'medium',
    prompt_en: '',
    prompt_te: '',
    options: optionIds.map((option_id) => ({ option_id, text_en: '', text_te: '' })),
    correct_option_id: 'A',
    explanation_en: '',
    explanation_te: '',
    option_explanations_en: { A: '', B: '', C: '', D: '' },
    option_explanations_te: { A: '', B: '', C: '', D: '' },
    source_title: '',
    source_reference_ids: [],
    source_url: null,
    source_pages: [],
    source_excerpt: '',
  };
}

function toDraft(question: AdminQuestion): QuestionDraft {
  return {
    syllabus_version_id: question.syllabus_version_id,
    stage_node_id: question.stage_node_id,
    paper_node_id: question.paper_node_id,
    subject_node_id: question.subject_node_id,
    unit_node_id: question.unit_node_id,
    topic_node_id: question.topic_node_id,
    question_type: question.question_type,
    difficulty: question.difficulty,
    prompt_en: question.prompt_en,
    prompt_te: question.prompt_te,
    options: question.options,
    correct_option_id: question.correct_option_id,
    explanation_en: question.explanations.en,
    explanation_te: question.explanations.te,
    option_explanations_en: question.explanations.options_en,
    option_explanations_te: question.explanations.options_te,
    source_title: question.source.title,
    source_reference_ids: question.source.reference_ids,
    source_url: question.source.url,
    source_pages: question.source.pages,
    source_excerpt: question.source.excerpt,
  };
}

function NodeSelect({
  label,
  value,
  nodes,
  onChange,
  required = false,
  disabled = false,
}: {
  label: string;
  value: string;
  nodes: SyllabusTreeNode[];
  onChange: (value: string) => void;
  required?: boolean;
  disabled?: boolean;
}) {
  return (
    <label className="block text-sm font-medium text-slate-700">
      {label}
      <select
        required={required}
        disabled={disabled}
        value={value}
        onChange={(event) => {
          onChange(event.target.value);
        }}
        className="mt-1.5 min-h-11 w-full border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-violet-600 focus:outline-none focus:ring-2 focus:ring-violet-100 disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-500"
      >
        <option value="">Select syllabus item</option>
        {nodes.map((node) => (
          <option key={node.id} value={node.id}>
            {node.code ? `${node.code} · ` : ''}
            {node.title}
          </option>
        ))}
      </select>
    </label>
  );
}

export function QuestionBankPage() {
  useDocumentTitle('Question bank');
  const queryClient = useQueryClient();
  const syllabusQuery = useQuery({
    queryKey: ['syllabus', 'active'],
    queryFn: notificationService.getActiveSyllabus,
  });
  const [status, setStatus] = useState<VerificationStatus | 'all'>('all');
  const [draft, setDraft] = useState<QuestionDraft>(createBlankDraft());
  const [editingId, setEditingId] = useState<string | null>(null);
  const [reviewNote, setReviewNote] = useState('');
  const [approvedReferenceIds, setApprovedReferenceIds] = useState<string[]>([]);
  const [message, setMessage] = useState<string | null>(null);
  const syllabusVersion = syllabusQuery.data?.version?.id ?? '';
  const questionQuery = useQuery({
    queryKey: ['quizzes', 'admin', 'questions', syllabusVersion],
    queryFn: () => quizService.listQuestions({ syllabus_version_id: syllabusVersion, limit: 200 }),
    enabled: Boolean(syllabusVersion),
  });
  const referencesQuery = useQuery({
    queryKey: ['lessons', 'references'],
    queryFn: lessonService.listReferences,
  });
  const approvedReferences = filterApprovedReferences(referencesQuery.data ?? []);
  const approvedReferenceIdSet = new Set(approvedReferences.map((reference) => reference.id));
  const selectedApprovedReferenceIds = approvedReferenceIds.filter((id) =>
    approvedReferenceIdSet.has(id),
  );
  const nodes = useMemo(
    () => flattenNodes(syllabusQuery.data?.hierarchy ?? []),
    [syllabusQuery.data?.hierarchy],
  );
  const stages = nodes.filter((node) => node.node_type === 'stage');
  const papers = nodes.filter((node) => node.node_type === 'paper');
  const subjects = nodes.filter((node) => node.node_type === 'subject');
  const units = nodes.filter((node) => node.node_type === 'unit');
  const topics = nodes.filter((node) => node.node_type === 'topic');
  const scopedUnits = units.filter((node) => node.parent_id === draft.subject_node_id);
  const scopedTopics = topics.filter((node) => node.parent_id === draft.unit_node_id);

  useEffect(() => {
    if (syllabusVersion && !draft.syllabus_version_id) {
      setDraft((current) => ({ ...current, syllabus_version_id: syllabusVersion }));
    }
  }, [draft.syllabus_version_id, syllabusVersion]);

  const refresh = async () => {
    await queryClient.invalidateQueries({ queryKey: ['quizzes', 'admin', 'questions'] });
  };
  const saveMutation = useMutation({
    mutationFn: () =>
      editingId ? quizService.updateQuestion(editingId, draft) : quizService.createQuestion(draft),
    onSuccess: async () => {
      setMessage(
        editingId
          ? 'A new unverified version was saved.'
          : 'Question saved as an unverified draft.',
      );
      setEditingId(null);
      setDraft(createBlankDraft(syllabusVersion));
      await refresh();
    },
  });
  const generateMutation = useMutation({
    mutationFn: () =>
      quizService.generateQuestion({
        syllabus_version_id: draft.syllabus_version_id,
        stage_node_id: draft.stage_node_id,
        paper_node_id: draft.paper_node_id,
        subject_node_id: draft.subject_node_id,
        unit_node_id: draft.unit_node_id,
        topic_node_id: draft.topic_node_id,
        question_type: draft.question_type,
        difficulty: draft.difficulty,
        approved_reference_ids: selectedApprovedReferenceIds,
      }),
    onSuccess: async (question) => {
      setDraft(toDraft(question));
      setEditingId(question.id);
      setMessage(
        'AI draft generated and saved as pending review. Edit the new version if needed, then verify the source and answer key.',
      );
      await refresh();
    },
  });
  const reviewMutation = useMutation({
    mutationFn: ({ id, verified }: { id: string; verified: boolean }) =>
      quizService.reviewQuestion(id, verified, reviewNote.trim() || null),
    onSuccess: async (_question, variables) => {
      setMessage(
        variables.verified
          ? 'Question verified. It can now be considered for published assessments.'
          : 'Question rejected and removed from the eligible pool.',
      );
      setReviewNote('');
      await refresh();
    },
  });

  if (syllabusQuery.isPending) return <LoadingState label="Loading the active syllabus..." />;
  if (syllabusQuery.isError)
    return (
      <ErrorState
        title="Active syllabus unavailable"
        message="Question authoring requires the approved active syllabus."
        onRetry={() => void syllabusQuery.refetch()}
      />
    );
  if (!syllabusQuery.data.version)
    return (
      <EmptyState
        title="No approved syllabus version"
        description="Approve and activate a syllabus before building the question bank."
      />
    );
  if (questionQuery.isPending) return <LoadingState label="Loading the question bank..." />;
  if (questionQuery.isError)
    return (
      <ErrorState
        title="Could not load question bank"
        message="Administrator access is required to review and edit questions."
        onRetry={() => void questionQuery.refetch()}
      />
    );

  const setField = <K extends keyof QuestionDraft>(field: K, value: QuestionDraft[K]) => {
    setDraft((current) => ({ ...current, [field]: value }));
  };
  const handleSave = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setMessage(null);
    saveMutation.mutate();
  };
  const loadForEdit = (question: AdminQuestion) => {
    setEditingId(question.id);
    setDraft(toDraft(question));
    window.scrollTo({
      top: 0,
      behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth',
    });
  };
  const allQuestions = getCurrentQuestionVersions(questionQuery.data.questions ?? []);
  const visibleQuestions =
    status === 'all'
      ? allQuestions
      : allQuestions.filter((question) => question.verification_status === status);
  const verificationCounts = allQuestions.reduce<Record<VerificationStatus, number>>(
    (counts, question) => {
      counts[question.verification_status] += 1;
      return counts;
    },
    { draft: 0, pending_review: 0, verified: 0, rejected: 0 },
  );

  return (
    <div className="space-y-7">
      <header className="flex flex-wrap items-end justify-between gap-4 border-b border-slate-200 pb-5">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.17em] text-violet-700">
            Administrator workspace
          </p>
          <h1 className="mt-2 text-3xl font-semibold tracking-tight text-slate-950">
            Question bank
          </h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-600">
            Create bilingual four-option questions, preserve their source trail, and verify every
            current version before it enters the assessment pool.
          </p>
        </div>
        <span className="border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs font-semibold text-emerald-900">
          Active syllabus · {syllabusQuery.data.version.version_code}
        </span>
      </header>

      <section
        className="grid gap-px border border-slate-200 bg-slate-200 sm:grid-cols-4"
        aria-label="Question verification counts"
      >
        {(
          [
            ['Draft', verificationCounts.draft, 'text-slate-900'],
            ['Pending review', verificationCounts.pending_review, 'text-amber-800'],
            ['Verified', verificationCounts.verified, 'text-emerald-800'],
            ['Rejected', verificationCounts.rejected, 'text-rose-800'],
          ] as const
        ).map(([label, count, color]) => (
          <div key={label} className="bg-white p-4">
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">{label}</p>
            <p className={`mt-2 text-2xl font-bold tabular-nums ${color}`}>{count}</p>
          </div>
        ))}
      </section>

      {message && (
        <p
          role="status"
          className="border border-emerald-300 bg-emerald-50 px-4 py-3 text-sm font-medium text-emerald-900"
        >
          {message}
        </p>
      )}

      <section className="border border-slate-200 bg-white">
        <div className="flex items-center justify-between border-b border-slate-200 px-4 py-4 sm:px-6">
          <div>
            <p className="text-xs font-bold uppercase tracking-wide text-violet-700">
              {editingId ? 'Versioned edit' : 'Question authoring'}
            </p>
            <h2 className="mt-1 text-lg font-semibold text-slate-950">
              {editingId ? 'Edit current question' : 'Create a question'}
            </h2>
          </div>
          {editingId && (
            <button
              type="button"
              onClick={() => {
                setEditingId(null);
                setDraft(createBlankDraft(syllabusVersion));
              }}
              className="min-h-9 border border-slate-300 px-3 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              Cancel edit
            </button>
          )}
        </div>
        <form onSubmit={handleSave} className="space-y-6 p-4 sm:p-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <NodeSelect
              label="Stage (optional)"
              value={draft.stage_node_id ?? ''}
              nodes={stages}
              onChange={(value) => {
                setField('stage_node_id', value || null);
              }}
            />
            <NodeSelect
              label="Paper (optional)"
              value={draft.paper_node_id ?? ''}
              nodes={papers}
              onChange={(value) => {
                setField('paper_node_id', value || null);
              }}
            />
            <label className="block text-sm font-medium text-slate-700">
              Difficulty
              <select
                value={draft.difficulty}
                onChange={(event) => {
                  setField('difficulty', event.target.value as Difficulty);
                }}
                className="mt-1.5 min-h-11 w-full border border-slate-300 bg-white px-3 text-sm focus:border-violet-600 focus:outline-none focus:ring-2 focus:ring-violet-100"
              >
                <option value="easy">Easy</option>
                <option value="medium">Medium</option>
                <option value="hard">Hard</option>
              </select>
            </label>
            <NodeSelect
              label="Subject"
              value={draft.subject_node_id}
              nodes={subjects}
              onChange={(value) => {
                setDraft((current) => ({
                  ...current,
                  subject_node_id: value,
                  unit_node_id: '',
                  topic_node_id: '',
                }));
              }}
              required
            />
            <NodeSelect
              label="Unit"
              value={draft.unit_node_id}
              nodes={scopedUnits}
              disabled={!draft.subject_node_id}
              onChange={(value) => {
                setDraft((current) => ({ ...current, unit_node_id: value, topic_node_id: '' }));
              }}
              required
            />
            <NodeSelect
              label="Topic"
              value={draft.topic_node_id}
              nodes={scopedTopics}
              disabled={!draft.unit_node_id}
              onChange={(value) => {
                setField('topic_node_id', value);
              }}
              required
            />
            <label className="block text-sm font-medium text-slate-700">
              Question format
              <select
                value={draft.question_type}
                onChange={(event) => {
                  setField('question_type', event.target.value as QuestionDraft['question_type']);
                }}
                className="mt-1.5 min-h-11 w-full border border-slate-300 bg-white px-3 text-sm focus:border-violet-600 focus:outline-none focus:ring-2 focus:ring-violet-100"
              >
                {QUESTION_TYPE_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <label className="block text-sm font-medium text-slate-700">
              Question · English
              <textarea
                required
                minLength={1}
                value={draft.prompt_en}
                onChange={(event) => {
                  setField('prompt_en', event.target.value);
                }}
                rows={4}
                className="mt-1.5 w-full border border-slate-300 p-3 text-sm leading-6 focus:border-violet-600 focus:outline-none focus:ring-2 focus:ring-violet-100"
              />
            </label>
            <label className="block text-sm font-medium text-slate-700">
              ప్రశ్న · తెలుగు
              <textarea
                required
                minLength={1}
                value={draft.prompt_te}
                onChange={(event) => {
                  setField('prompt_te', event.target.value);
                }}
                rows={4}
                lang="te"
                className="mt-1.5 w-full border border-slate-300 p-3 text-sm leading-6 focus:border-violet-600 focus:outline-none focus:ring-2 focus:ring-violet-100"
              />
            </label>
          </div>
          <fieldset>
            <legend className="mb-3 text-sm font-semibold text-slate-800">
              Four single-select options{' '}
              <span className="font-normal text-slate-500">· mark the answer key</span>
            </legend>
            <div className="space-y-3">
              {optionIds.map((optionId) => {
                const option = draft.options.find((item) => item.option_id === optionId);
                return (
                  <div
                    key={optionId}
                    className="grid gap-2 border border-slate-200 p-3 sm:grid-cols-[40px_1fr_1fr]"
                  >
                    <label className="flex items-center gap-2 text-sm font-bold text-slate-700">
                      <input
                        type="radio"
                        name="correct-option"
                        checked={draft.correct_option_id === optionId}
                        onChange={() => {
                          setField('correct_option_id', optionId);
                        }}
                        className="accent-emerald-700"
                        aria-label={`Set option ${optionId} as correct`}
                      />
                      {optionId}
                    </label>
                    <input
                      required
                      aria-label={`Option ${optionId} English`}
                      placeholder={`Option ${optionId} · English`}
                      value={option?.text_en ?? ''}
                      onChange={(event) => {
                        setField(
                          'options',
                          draft.options.map((item) =>
                            item.option_id === optionId
                              ? { ...item, text_en: event.target.value }
                              : item,
                          ),
                        );
                      }}
                      className="min-h-10 border border-slate-300 px-3 text-sm focus:border-violet-600 focus:outline-none focus:ring-2 focus:ring-violet-100"
                    />
                    <input
                      required
                      aria-label={`Option ${optionId} Telugu`}
                      placeholder={`Option ${optionId} · తెలుగు`}
                      lang="te"
                      value={option?.text_te ?? ''}
                      onChange={(event) => {
                        setField(
                          'options',
                          draft.options.map((item) =>
                            item.option_id === optionId
                              ? { ...item, text_te: event.target.value }
                              : item,
                          ),
                        );
                      }}
                      className="min-h-10 border border-slate-300 px-3 text-sm focus:border-violet-600 focus:outline-none focus:ring-2 focus:ring-violet-100"
                    />
                    <div className="grid gap-2 sm:col-span-3 sm:grid-cols-2 sm:pl-10">
                      <input
                        required
                        aria-label={`Option ${optionId} explanation English`}
                        placeholder={`Why option ${optionId} is right or wrong · English`}
                        value={draft.option_explanations_en[optionId]}
                        onChange={(event) => {
                          setField('option_explanations_en', {
                            ...draft.option_explanations_en,
                            [optionId]: event.target.value,
                          });
                        }}
                        className="min-h-10 border border-slate-300 px-3 text-xs focus:border-violet-600 focus:outline-none focus:ring-2 focus:ring-violet-100"
                      />
                      <input
                        required
                        aria-label={`Option ${optionId} explanation Telugu`}
                        placeholder={`ఎంపిక ${optionId} వివరణ · తెలుగు`}
                        lang="te"
                        value={draft.option_explanations_te[optionId]}
                        onChange={(event) => {
                          setField('option_explanations_te', {
                            ...draft.option_explanations_te,
                            [optionId]: event.target.value,
                          });
                        }}
                        className="min-h-10 border border-slate-300 px-3 text-xs focus:border-violet-600 focus:outline-none focus:ring-2 focus:ring-violet-100"
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          </fieldset>
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="block text-sm font-medium text-slate-700">
              Explanation · English
              <textarea
                required
                value={draft.explanation_en}
                onChange={(event) => {
                  setField('explanation_en', event.target.value);
                }}
                rows={3}
                className="mt-1.5 w-full border border-slate-300 p-3 text-sm leading-6 focus:border-violet-600 focus:outline-none focus:ring-2 focus:ring-violet-100"
              />
            </label>
            <label className="block text-sm font-medium text-slate-700">
              వివరణ · తెలుగు
              <textarea
                required
                value={draft.explanation_te}
                onChange={(event) => {
                  setField('explanation_te', event.target.value);
                }}
                rows={3}
                lang="te"
                className="mt-1.5 w-full border border-slate-300 p-3 text-sm leading-6 focus:border-violet-600 focus:outline-none focus:ring-2 focus:ring-violet-100"
              />
            </label>
          </div>
          <div className="border-t border-slate-200 pt-5">
            <h3 className="text-sm font-semibold text-slate-900">Source and provenance</h3>
            <p className="mt-1 text-xs leading-5 text-slate-500">
              Required evidence stays attached to every saved version. Use approved source IDs to
              generate a draft.
            </p>
            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              <label className="block text-sm font-medium text-slate-700">
                Source title
                <input
                  required
                  value={draft.source_title}
                  onChange={(event) => {
                    setField('source_title', event.target.value);
                  }}
                  className="mt-1.5 min-h-11 w-full border border-slate-300 px-3 text-sm focus:border-violet-600 focus:outline-none focus:ring-2 focus:ring-violet-100"
                />
              </label>
              <label className="block text-sm font-medium text-slate-700">
                Source URL (optional)
                <input
                  type="url"
                  value={draft.source_url ?? ''}
                  onChange={(event) => {
                    setField('source_url', event.target.value || null);
                  }}
                  className="mt-1.5 min-h-11 w-full border border-slate-300 px-3 text-sm focus:border-violet-600 focus:outline-none focus:ring-2 focus:ring-violet-100"
                />
              </label>
              <label className="block text-sm font-medium text-slate-700 sm:col-span-2">
                Source excerpt
                <textarea
                  required
                  value={draft.source_excerpt}
                  onChange={(event) => {
                    setField('source_excerpt', event.target.value);
                  }}
                  rows={3}
                  className="mt-1.5 w-full border border-slate-300 p-3 text-sm leading-6 focus:border-violet-600 focus:outline-none focus:ring-2 focus:ring-violet-100"
                />
              </label>
              <label className="block text-sm font-medium text-slate-700">
                Page numbers
                <input
                  inputMode="numeric"
                  placeholder="e.g. 12, 14"
                  value={draft.source_pages.join(', ')}
                  onChange={(event) => {
                    setField(
                      'source_pages',
                      event.target.value
                        .split(',')
                        .map((part) => Number(part.trim()))
                        .filter((page) => Number.isInteger(page) && page > 0),
                    );
                  }}
                  className="mt-1.5 min-h-11 w-full border border-slate-300 px-3 text-sm focus:border-violet-600 focus:outline-none focus:ring-2 focus:ring-violet-100"
                />
              </label>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-3 border-t border-slate-200 pt-5">
            <button
              type="submit"
              disabled={saveMutation.isPending}
              className="inline-flex min-h-11 items-center gap-2 bg-violet-800 px-4 text-sm font-semibold text-white hover:bg-violet-900 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-violet-700 disabled:opacity-50"
            >
              <FilePlus2 className="h-4 w-4" aria-hidden="true" />
              {saveMutation.isPending
                ? 'Saving…'
                : editingId
                  ? 'Save new version'
                  : 'Save as draft'}
            </button>
            <span className="text-xs text-slate-500">
              Every manual edit returns to an unverified status.
            </span>
          </div>
          {saveMutation.isError && (
            <p role="alert" className="text-sm text-rose-700">
              Question could not be saved. Check syllabus item IDs and required source details.
            </p>
          )}
        </form>
      </section>

      <section className="border border-violet-200 bg-violet-50/60 p-4 sm:p-5">
        <div className="flex items-start gap-3">
          <Sparkles className="mt-0.5 h-5 w-5 shrink-0 text-violet-800" aria-hidden="true" />
          <div className="min-w-0 flex-1">
            <h2 className="font-semibold text-violet-950">Generate a source-grounded draft</h2>
            <p className="mt-1 text-sm leading-5 text-violet-900">
              Only administrator-approved lesson references are accepted. Generated content enters
              the pending-review queue and is never published automatically.
            </p>
            <fieldset className="mt-3">
              <legend className="text-sm font-semibold text-violet-950">
                Choose approved references
              </legend>
              {referencesQuery.isPending && (
                <p role="status" className="mt-2 text-sm text-violet-900">
                  Loading approved references…
                </p>
              )}
              {referencesQuery.isError && (
                <div className="mt-2 flex flex-wrap items-center gap-3 text-sm text-rose-800">
                  <p role="alert">
                    Approved references could not be loaded. Generation is unavailable until the
                    library can be checked.
                  </p>
                  <button
                    type="button"
                    onClick={() => {
                      void referencesQuery.refetch();
                    }}
                    className="min-h-9 border border-rose-400 px-3 font-semibold hover:bg-rose-50"
                  >
                    Retry
                  </button>
                </div>
              )}
              {!referencesQuery.isPending &&
                !referencesQuery.isError &&
                approvedReferences.length === 0 && (
                  <p className="mt-2 text-sm text-violet-900">
                    No approved references are available. An administrator must approve a source
                    before it can be used for generation.
                  </p>
                )}
              {!referencesQuery.isPending &&
                !referencesQuery.isError &&
                approvedReferences.length > 0 && (
                  <div className="mt-2 grid gap-2 sm:grid-cols-2">
                    {approvedReferences.map((reference) => (
                      <label
                        key={reference.id}
                        className="flex min-h-11 cursor-pointer items-start gap-2 border border-violet-200 bg-white p-3 text-sm text-slate-800"
                      >
                        <input
                          type="checkbox"
                          checked={selectedApprovedReferenceIds.includes(reference.id)}
                          onChange={(event) => {
                            setApprovedReferenceIds((current) =>
                              event.target.checked
                                ? [...new Set([...current, reference.id])]
                                : current.filter((id) => id !== reference.id),
                            );
                          }}
                          className="mt-0.5 h-4 w-4 accent-violet-800"
                        />
                        <span className="min-w-0">
                          <span className="block font-semibold">{reference.title}</span>
                          <span className="block text-xs text-slate-500">
                            {reference.source_type}
                            {reference.authors ? ` · ${reference.authors}` : ''}
                          </span>
                        </span>
                      </label>
                    ))}
                  </div>
                )}
            </fieldset>
            <button
              type="button"
              disabled={
                generateMutation.isPending ||
                referencesQuery.isPending ||
                referencesQuery.isError ||
                selectedApprovedReferenceIds.length === 0 ||
                !draft.subject_node_id ||
                !draft.unit_node_id ||
                !draft.topic_node_id
              }
              onClick={() => {
                generateMutation.mutate();
              }}
              className="mt-3 inline-flex min-h-10 items-center gap-2 border border-violet-800 px-3 text-sm font-semibold text-violet-900 hover:bg-violet-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-violet-700 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <Sparkles className="h-4 w-4" aria-hidden="true" />
              {generateMutation.isPending ? 'Generating…' : 'Generate from approved source'}
            </button>
            {generateMutation.isError && (
              <p role="alert" className="mt-2 text-sm text-rose-800">
                Draft generation failed. Confirm the references are approved and the active syllabus
                scope is selected.
              </p>
            )}
          </div>
        </div>
      </section>

      <section className="border border-slate-200 bg-white">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-4 py-4 sm:px-6">
          <div>
            <h2 className="text-lg font-semibold text-slate-950">Current question versions</h2>
            <p className="mt-1 text-xs text-slate-500">
              Answer keys are visible to administrators only.
            </p>
          </div>
          <label className="text-xs font-semibold text-slate-600">
            Filter
            <select
              value={status}
              onChange={(event) => {
                setStatus(event.target.value as VerificationStatus | 'all');
              }}
              className="ml-2 min-h-9 border border-slate-300 bg-white px-2 text-sm text-slate-800 focus:outline-none focus:ring-2 focus:ring-violet-200"
            >
              {statuses.map((item) => (
                <option key={item.value} value={item.value}>
                  {item.label}
                </option>
              ))}
            </select>
          </label>
        </div>
        <label className="block border-b border-slate-200 px-4 py-3 text-sm font-medium text-slate-700 sm:px-6">
          Reviewer note{' '}
          <span className="font-normal text-slate-500">
            (optional; attached to the next verification decision)
          </span>
          <input
            value={reviewNote}
            onChange={(event) => {
              setReviewNote(event.target.value);
            }}
            maxLength={2000}
            className="mt-1.5 min-h-10 w-full border border-slate-300 px-3 text-sm focus:border-violet-600 focus:outline-none focus:ring-2 focus:ring-violet-100"
          />
        </label>
        {visibleQuestions.length === 0 ? (
          <EmptyState
            title="No questions in this view"
            description="Create a source-backed question above or choose another verification status."
          />
        ) : (
          <div className="divide-y divide-slate-200">
            {visibleQuestions.map((question) => (
              <article key={question.version_id} className="p-4 sm:p-5">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`border px-2 py-1 text-[10px] font-bold uppercase tracking-wide ${question.verification_status === 'verified' ? 'border-emerald-200 bg-emerald-50 text-emerald-800' : question.verification_status === 'rejected' ? 'border-rose-200 bg-rose-50 text-rose-800' : 'border-amber-200 bg-amber-50 text-amber-900'}`}
                  >
                    {question.verification_status.replace('_', ' ')}
                  </span>
                  <span className="text-xs font-semibold text-slate-500">
                    v{question.version_number}
                  </span>
                  {question.is_ai_generated && (
                    <span className="inline-flex items-center gap-1 text-xs font-semibold text-violet-800">
                      <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                      AI generated
                    </span>
                  )}
                  <span className="ml-auto text-xs text-slate-500">
                    {question.topic_title} · {question.difficulty} ·{' '}
                    {getQuestionTypeLabel(question.question_type)}
                  </span>
                </div>
                <p className="mt-3 text-sm font-semibold leading-6 text-slate-900">
                  {question.prompt_en}
                </p>
                <p className="mt-1 text-sm leading-6 text-slate-700" lang="te">
                  {question.prompt_te}
                </p>
                <div className="mt-3 grid gap-2 sm:grid-cols-2">
                  {question.options.map((option) => (
                    <div
                      key={option.option_id}
                      className={`border p-2.5 text-xs leading-5 ${option.option_id === question.correct_option_id ? 'border-emerald-300 bg-emerald-50' : 'border-slate-200'}`}
                    >
                      <span className="mr-2 font-bold">
                        {option.option_id}
                        {option.option_id === question.correct_option_id ? ' · Key' : ''}
                      </span>
                      {option.text_en}
                      <p className="mt-0.5 text-slate-600" lang="te">
                        {option.text_te}
                      </p>
                    </div>
                  ))}
                </div>
                <details className="mt-3 border border-slate-200 bg-slate-50 px-3 py-2">
                  <summary className="cursor-pointer text-xs font-semibold text-slate-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-violet-700">
                    Review bilingual answer explanations
                  </summary>
                  <div className="mt-3 grid gap-3 text-xs leading-5 sm:grid-cols-2">
                    <p>
                      <span className="font-semibold text-slate-800">English:</span>{' '}
                      {question.explanations.en}
                    </p>
                    <p lang="te">
                      <span className="font-semibold text-slate-800">తెలుగు:</span>{' '}
                      {question.explanations.te}
                    </p>
                    {optionIds.map((optionId) => (
                      <div key={optionId} className="border-t border-slate-200 pt-2">
                        <p className="font-semibold text-slate-700">Option {optionId} · English</p>
                        <p>{question.explanations.options_en[optionId]}</p>
                        <p className="mt-1 font-semibold text-slate-700">
                          వికల్పం {optionId} · తెలుగు
                        </p>
                        <p lang="te">{question.explanations.options_te[optionId]}</p>
                      </div>
                    ))}
                  </div>
                </details>
                <div className="mt-3 flex flex-wrap items-start justify-between gap-3 border-t border-slate-100 pt-3">
                  <div className="max-w-2xl text-xs leading-5 text-slate-600">
                    <span className="font-semibold text-slate-800">Source:</span>{' '}
                    {question.source.title}
                    {question.source.pages.length
                      ? ` · p. ${question.source.pages.join(', ')}`
                      : ''}
                    <span className="mt-1 block break-all text-slate-500">
                      Stable ID {question.id} · version {question.version_number} · record{' '}
                      {question.version_id}
                    </span>
                    {question.prior_version_id && (
                      <span className="block break-all text-slate-500">
                        Previous version record: {question.prior_version_id}
                      </span>
                    )}
                    <span className="block text-slate-500">
                      Created {question.created_at.slice(0, 10)}
                    </span>
                    {question.source.reference_ids.length > 0 && (
                      <span className="block text-slate-500">
                        Reference IDs: {question.source.reference_ids.join(', ')}
                      </span>
                    )}
                    {question.source.url && (
                      <a
                        href={question.source.url}
                        target="_blank"
                        rel="noreferrer"
                        className="block break-all text-violet-800 underline"
                      >
                        Open source material
                      </a>
                    )}
                    {question.source.excerpt && (
                      <span className="mt-1 block line-clamp-2 text-slate-600">
                        “{question.source.excerpt}”
                      </span>
                    )}
                    {question.reviewer_note && (
                      <span className="mt-1 block text-rose-800">
                        Review note: {question.reviewer_note}
                      </span>
                    )}
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {question.verification_status !== 'verified' && (
                      <button
                        type="button"
                        onClick={() => {
                          reviewMutation.mutate({ id: question.id, verified: true });
                        }}
                        disabled={reviewMutation.isPending}
                        className="inline-flex min-h-9 items-center gap-1.5 border border-emerald-300 px-3 text-xs font-semibold text-emerald-900 hover:bg-emerald-50 disabled:opacity-50"
                      >
                        <Check className="h-3.5 w-3.5" aria-hidden="true" />
                        Verify
                      </button>
                    )}
                    {question.verification_status !== 'rejected' &&
                      question.verification_status !== 'verified' && (
                        <button
                          type="button"
                          onClick={() => {
                            reviewMutation.mutate({ id: question.id, verified: false });
                          }}
                          disabled={reviewMutation.isPending}
                          className="inline-flex min-h-9 items-center gap-1.5 border border-rose-300 px-3 text-xs font-semibold text-rose-900 hover:bg-rose-50 disabled:opacity-50"
                        >
                          <CircleAlert className="h-3.5 w-3.5" aria-hidden="true" />
                          Reject
                        </button>
                      )}
                    {question.verification_status !== 'verified' && (
                      <button
                        type="button"
                        onClick={() => {
                          loadForEdit(question);
                        }}
                        className="min-h-9 border border-slate-300 px-3 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                      >
                        Edit version
                      </button>
                    )}
                  </div>
                </div>
              </article>
            ))}
          </div>
        )}
        {reviewMutation.isError && (
          <p role="alert" className="border-t border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">
            Review decision could not be saved. Only current unverified versions can be reviewed.
          </p>
        )}
      </section>
      <div className="sr-only" aria-live="polite">
        {message ?? ''}
      </div>
    </div>
  );
}

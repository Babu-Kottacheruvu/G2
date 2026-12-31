import { useMemo, useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, CheckCircle2, CircleHelp, Send } from 'lucide-react';
import { EmptyState, ErrorState, LoadingState } from '@/components/ui';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { useAuthStore } from '@/stores/authStore';
import { notificationService } from '@/services';
import type { SyllabusTreeNode } from '@/types';
import { quizService } from '../api/quizService';
import {
  countQuestionsByConfiguredTypes,
  getCurrentQuestionVersions,
  getQuestionTypeLabel,
  isMarkingConfigurationComplete,
  type MarkingRuleSelection,
} from '../utils';
import {
  QUESTION_TYPE_OPTIONS,
  type Assessment,
  type AssessmentCreatePayload,
  type AssessmentKind,
  type Difficulty,
  type QuestionType,
} from '../types';

const kinds: { value: AssessmentKind; label: string }[] = [
  { value: 'topic', label: 'Topic practice' },
  { value: 'unit', label: 'Unit test' },
  { value: 'subject', label: 'Subject test' },
  { value: 'cumulative', label: 'Cumulative practice' },
  { value: 'screening', label: 'Screening mock' },
  { value: 'mains_paper_i', label: 'Mains Paper I' },
  { value: 'mains_paper_ii', label: 'Mains Paper II' },
];

function flattenNodes(nodes: SyllabusTreeNode[]): SyllabusTreeNode[] {
  return nodes.flatMap((node) => [node, ...flattenNodes(node.children)]);
}

function scopeLabel(kind: AssessmentKind): string | null {
  if (kind === 'topic') return 'topic';
  if (kind === 'unit') return 'unit';
  if (kind === 'subject') return 'subject';
  if (kind === 'screening') return 'stage';
  if (kind === 'mains_paper_i' || kind === 'mains_paper_ii') return 'paper';
  return null;
}

function assessmentKindLabel(kind: AssessmentKind): string {
  return kinds.find((item) => item.value === kind)?.label ?? kind;
}

export function AdminAssessmentsPage() {
  useDocumentTitle('Assessment configuration');
  const queryClient = useQueryClient();
  const currentUserId = useAuthStore((state) => state.user?.id);
  const syllabusQuery = useQuery({
    queryKey: ['syllabus', 'active'],
    queryFn: notificationService.getActiveSyllabus,
  });
  const versionId = syllabusQuery.data?.version?.id ?? '';
  const assessmentQuery = useQuery({
    queryKey: ['quizzes', 'admin', 'assessments'],
    queryFn: quizService.listAdminAssessments,
  });
  const verifiedQuery = useQuery({
    queryKey: ['quizzes', 'admin', 'assessment-pool', versionId],
    queryFn: () => quizService.listQuestions({ syllabus_version_id: versionId, limit: 200 }),
    enabled: Boolean(versionId),
  });
  const nodes = useMemo(
    () => flattenNodes(syllabusQuery.data?.hierarchy ?? []),
    [syllabusQuery.data?.hierarchy],
  );
  const [kind, setKind] = useState<AssessmentKind>('topic');
  const [scopeId, setScopeId] = useState('');
  const [title, setTitle] = useState('');
  const [titleTe, setTitleTe] = useState('');
  const [questionCount, setQuestionCount] = useState(10);
  const [duration, setDuration] = useState(30);
  const [marksPerQuestion, setMarksPerQuestion] = useState('');
  const [markingRule, setMarkingRule] = useState<MarkingRuleSelection>('unset');
  const [negativeNumerator, setNegativeNumerator] = useState('');
  const [negativeDenominator, setNegativeDenominator] = useState('');
  const [maxAttempts, setMaxAttempts] = useState(0);
  const [distribution, setDistribution] = useState<Record<Difficulty, number>>({
    easy: 30,
    medium: 50,
    hard: 20,
  });
  const [questionTypes, setQuestionTypes] = useState<QuestionType[]>(['single_choice']);
  const [bandCounts, setBandCounts] = useState([10, 20, 30, 50, 75]);
  const [message, setMessage] = useState<string | null>(null);
  const [reviewNotes, setReviewNotes] = useState<Record<string, string>>({});

  const createMutation = useMutation({
    mutationFn: (payload: AssessmentCreatePayload) => quizService.createAssessment(payload),
    onSuccess: async () => {
      setMessage(
        'Assessment saved as a draft. Publish stays gated until enough matching questions are verified.',
      );
      setTitle('');
      setTitleTe('');
      setScopeId('');
      setMarksPerQuestion('');
      setMarkingRule('unset');
      setNegativeNumerator('');
      setNegativeDenominator('');
      await queryClient.invalidateQueries({ queryKey: ['quizzes', 'admin', 'assessments'] });
    },
  });
  const publishMutation = useMutation({
    mutationFn: (assessmentId: string) => quizService.publishAssessment(assessmentId),
    onSuccess: async () => {
      setMessage('Assessment published. Students can now begin eligible attempts.');
      await queryClient.invalidateQueries({ queryKey: ['quizzes', 'admin', 'assessments'] });
      await queryClient.invalidateQueries({ queryKey: ['quizzes', 'assessments'] });
    },
  });
  const submitMutation = useMutation({
    mutationFn: (assessmentId: string) => quizService.submitAdminAssessment(assessmentId),
    onSuccess: async () => {
      setMessage('Assessment submitted for administrative review.');
      await queryClient.invalidateQueries({ queryKey: ['quizzes', 'admin', 'assessments'] });
    },
  });
  const reviewMutation = useMutation({
    mutationFn: ({
      assessmentId,
      approved,
    }: {
      assessmentId: string;
      approved: boolean;
    }) =>
      quizService.reviewAssessment(
        assessmentId,
        approved,
        reviewNotes[assessmentId]?.trim() || null,
      ),
    onSuccess: async (_assessment, variables) => {
      setMessage(
        variables.approved
          ? 'Assessment approved for publication.'
          : 'Revision requested from the author.',
      );
      await queryClient.invalidateQueries({ queryKey: ['quizzes', 'admin', 'assessments'] });
    },
  });

  if (syllabusQuery.isPending || assessmentQuery.isPending)
    return <LoadingState label="Loading assessment configuration..." />;
  if (syllabusQuery.isError || assessmentQuery.isError)
    return (
      <ErrorState
        title="Assessment configuration unavailable"
        message="Administrator access and a working assessment service are required."
        onRetry={() => {
          void syllabusQuery.refetch();
          void assessmentQuery.refetch();
        }}
      />
    );
  if (!syllabusQuery.data.version)
    return (
      <EmptyState
        title="No approved syllabus version"
        description="An active syllabus is required before configuring assessments."
      />
    );

  const handleCreate = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (
      !isMarkingConfigurationComplete(
        marksPerQuestion,
        markingRule,
        negativeNumerator,
        negativeDenominator,
      )
    )
      return;
    const selectedScope = nodes.find((node) => node.id === scopeId);
    const isCumulative = kind === 'cumulative';
    const bands = [
      { minimum_topics: 1, maximum_topics: 5, question_count: bandCounts[0] ?? 10 },
      { minimum_topics: 6, maximum_topics: 10, question_count: bandCounts[1] ?? 20 },
      { minimum_topics: 11, maximum_topics: 20, question_count: bandCounts[2] ?? 30 },
      { minimum_topics: 21, maximum_topics: 30, question_count: bandCounts[3] ?? 50 },
      { minimum_topics: 31, maximum_topics: null, question_count: bandCounts[4] ?? 75 },
    ];
    const payload: AssessmentCreatePayload = {
      syllabus_version_id: versionId,
      kind,
      title: title.trim(),
      title_te: titleTe.trim(),
      stage_node_id: kind === 'screening' ? (selectedScope?.id ?? null) : null,
      paper_node_id:
        kind === 'mains_paper_i' || kind === 'mains_paper_ii' ? (selectedScope?.id ?? null) : null,
      subject_node_id: kind === 'subject' ? (selectedScope?.id ?? null) : null,
      unit_node_id: kind === 'unit' ? (selectedScope?.id ?? null) : null,
      topic_node_id: kind === 'topic' ? (selectedScope?.id ?? null) : null,
      question_count: isCumulative ? 0 : questionCount,
      question_bands: isCumulative ? bands : [],
      duration_minutes: duration,
      marks_per_question: Number(marksPerQuestion),
      negative_marking_numerator: markingRule === 'no_penalty' ? 0 : Number(negativeNumerator),
      negative_marking_denominator: markingRule === 'no_penalty' ? 1 : Number(negativeDenominator),
      difficulty_distribution: distribution,
      question_types: questionTypes,
      max_attempts: maxAttempts,
    };
    createMutation.mutate(payload);
  };

  const verifiedQuestions = getCurrentQuestionVersions(verifiedQuery.data?.questions ?? []).filter(
    (question) => question.verification_status === 'verified',
  );
  const getEligibleCount = (assessment: Assessment) => {
    const scopedQuestions = verifiedQuestions.filter((question) => {
      if (question.syllabus_version_id !== assessment.syllabus_version_id) return false;
      for (const field of [
        'stage_node_id',
        'paper_node_id',
        'subject_node_id',
        'unit_node_id',
        'topic_node_id',
      ] as const) {
        const requiredId = assessment[field];
        if (requiredId && question[field] !== requiredId) return false;
      }
      if (
        (assessment.kind === 'mains_paper_i' || assessment.kind === 'mains_paper_ii') &&
        assessment.paper_node_id
      ) {
        const paper = nodes.find((node) => node.id === assessment.paper_node_id);
        if (paper?.parent_id && question.stage_node_id !== paper.parent_id) return false;
      }
      return true;
    });
    return countQuestionsByConfiguredTypes(assessment.question_types, scopedQuestions);
  };

  const filteredNodes = nodes.filter((node) => node.node_type === scopeLabel(kind));
  const assessmentItems = assessmentQuery.data.assessments;

  return (
    <div className="space-y-7">
      <header className="flex flex-wrap items-end justify-between gap-4 border-b border-slate-200 pb-5">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.17em] text-violet-700">
            Administrator workspace
          </p>
          <h1 className="mt-2 text-3xl font-semibold tracking-tight text-slate-950">
            Assessment configuration
          </h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-600">
            Define exam formats against the active syllabus, balance question difficulty, and
            publish only when the verified bank can fill the set.
          </p>
        </div>
        <span className="border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs font-semibold text-emerald-900">
          Active syllabus · {syllabusQuery.data.version.version_code}
        </span>
      </header>
      {message && (
        <p
          role="status"
          className="border border-emerald-300 bg-emerald-50 px-4 py-3 text-sm font-medium text-emerald-900"
        >
          {message}
        </p>
      )}

      <section className="border border-slate-200 bg-white">
        <div className="border-b border-slate-200 px-4 py-4 sm:px-6">
          <p className="text-xs font-bold uppercase tracking-wide text-violet-700">New draft</p>
          <h2 className="mt-1 text-lg font-semibold text-slate-950">Configure an assessment</h2>
        </div>
        <form onSubmit={handleCreate} className="space-y-6 p-4 sm:p-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <label className="block text-sm font-medium text-slate-700">
              Assessment format
              <select
                value={kind}
                onChange={(event) => {
                  setKind(event.target.value as AssessmentKind);
                  setScopeId('');
                }}
                className="mt-1.5 min-h-11 w-full border border-slate-300 bg-white px-3 focus:border-violet-600 focus:outline-none focus:ring-2 focus:ring-violet-100"
              >
                {kinds.map((item) => (
                  <option key={item.value} value={item.value}>
                    {item.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="block text-sm font-medium text-slate-700">
              Title · English
              <input
                required
                maxLength={255}
                value={title}
                onChange={(event) => {
                  setTitle(event.target.value);
                }}
                className="mt-1.5 min-h-11 w-full border border-slate-300 px-3 focus:border-violet-600 focus:outline-none focus:ring-2 focus:ring-violet-100"
              />
            </label>
            <label className="block text-sm font-medium text-slate-700">
              శీర్షిక · తెలుగు
              <input
                required
                maxLength={255}
                lang="te"
                value={titleTe}
                onChange={(event) => {
                  setTitleTe(event.target.value);
                }}
                className="mt-1.5 min-h-11 w-full border border-slate-300 px-3 focus:border-violet-600 focus:outline-none focus:ring-2 focus:ring-violet-100"
              />
            </label>
            {scopeLabel(kind) && (
              <label className="block text-sm font-medium text-slate-700">
                Syllabus {scopeLabel(kind)}
                <select
                  required
                  value={scopeId}
                  onChange={(event) => {
                    setScopeId(event.target.value);
                  }}
                  className="mt-1.5 min-h-11 w-full border border-slate-300 bg-white px-3 focus:border-violet-600 focus:outline-none focus:ring-2 focus:ring-violet-100"
                >
                  <option value="">Select a {scopeLabel(kind)}</option>
                  {filteredNodes.map((node) => (
                    <option key={node.id} value={node.id}>
                      {node.code ? `${node.code} · ` : ''}
                      {node.title}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <label className="block text-sm font-medium text-slate-700">
              Duration (minutes)
              <input
                required
                type="number"
                min={1}
                max={600}
                value={duration}
                onChange={(event) => {
                  setDuration(Number(event.target.value));
                }}
                className="mt-1.5 min-h-11 w-full border border-slate-300 px-3 focus:border-violet-600 focus:outline-none focus:ring-2 focus:ring-violet-100"
              />
            </label>
            {kind !== 'cumulative' && (
              <label className="block text-sm font-medium text-slate-700">
                Question count
                <input
                  required
                  type="number"
                  min={1}
                  max={200}
                  value={questionCount}
                  onChange={(event) => {
                    setQuestionCount(Number(event.target.value));
                  }}
                  className="mt-1.5 min-h-11 w-full border border-slate-300 px-3 focus:border-violet-600 focus:outline-none focus:ring-2 focus:ring-violet-100"
                />
              </label>
            )}
            <label className="block text-sm font-medium text-slate-700">
              Marks per question
              <input
                required
                type="number"
                min={0.1}
                max={100}
                step="0.1"
                value={marksPerQuestion}
                onChange={(event) => {
                  setMarksPerQuestion(event.target.value);
                }}
                className="mt-1.5 min-h-11 w-full border border-slate-300 px-3 focus:border-violet-600 focus:outline-none focus:ring-2 focus:ring-violet-100"
              />
            </label>
            <label className="block text-sm font-medium text-slate-700">
              Maximum attempts <span className="font-normal text-slate-500">(0 = unlimited)</span>
              <input
                required
                type="number"
                min={0}
                max={100}
                value={maxAttempts}
                onChange={(event) => {
                  setMaxAttempts(Number(event.target.value));
                }}
                className="mt-1.5 min-h-11 w-full border border-slate-300 px-3 focus:border-violet-600 focus:outline-none focus:ring-2 focus:ring-violet-100"
              />
            </label>
          </div>

          <fieldset className="border-t border-slate-200 pt-5">
            <legend className="text-sm font-semibold text-slate-900">
              Wrong-answer marking rule
            </legend>
            <p className="mt-1 max-w-3xl text-xs leading-5 text-slate-600">
              Enter values that match the verified exam notification or applicable exam pattern.
              Confirm the source before saving; the form does not assume a universal rule.
            </p>
            <div className="mt-3 flex flex-wrap gap-3">
              <label className="flex min-h-11 items-center gap-2 border border-slate-200 px-3 text-sm text-slate-700">
                <input
                  type="radio"
                  name="marking-rule"
                  value="no_penalty"
                  checked={markingRule === 'no_penalty'}
                  onChange={() => {
                    setMarkingRule('no_penalty');
                  }}
                  className="h-4 w-4 accent-violet-800"
                />
                No penalty for wrong answers
              </label>
              <label className="flex min-h-11 items-center gap-2 border border-slate-200 px-3 text-sm text-slate-700">
                <input
                  type="radio"
                  name="marking-rule"
                  value="penalty"
                  checked={markingRule === 'penalty'}
                  onChange={() => {
                    setMarkingRule('penalty');
                  }}
                  className="h-4 w-4 accent-violet-800"
                />
                Apply a negative-marking fraction
              </label>
            </div>
            {markingRule === 'no_penalty' && (
              <p className="mt-2 text-sm text-emerald-800">No-penalty rule selected explicitly.</p>
            )}
            {markingRule === 'penalty' && (
              <div className="mt-3 grid gap-4 sm:grid-cols-2">
                <label className="block text-sm font-medium text-slate-700">
                  Penalty numerator
                  <input
                    required
                    type="number"
                    min={1}
                    max={100}
                    step={1}
                    value={negativeNumerator}
                    onChange={(event) => {
                      setNegativeNumerator(event.target.value);
                    }}
                    className="mt-1.5 min-h-11 w-full border border-slate-300 px-3 focus:border-violet-600 focus:outline-none focus:ring-2 focus:ring-violet-100"
                  />
                </label>
                <label className="block text-sm font-medium text-slate-700">
                  Penalty denominator
                  <input
                    required
                    type="number"
                    min={1}
                    max={100}
                    step={1}
                    value={negativeDenominator}
                    onChange={(event) => {
                      setNegativeDenominator(event.target.value);
                    }}
                    className="mt-1.5 min-h-11 w-full border border-slate-300 px-3 focus:border-violet-600 focus:outline-none focus:ring-2 focus:ring-violet-100"
                  />
                </label>
              </div>
            )}
            {!isMarkingConfigurationComplete(
              marksPerQuestion,
              markingRule,
              negativeNumerator,
              negativeDenominator,
            ) && (
              <p role="alert" className="mt-2 text-xs font-semibold text-rose-800">
                Enter positive marks and explicitly choose no penalty or provide a valid penalty
                fraction (numerator no greater than denominator).
              </p>
            )}
          </fieldset>

          <fieldset className="border-t border-slate-200 pt-5">
            <legend className="text-sm font-semibold text-slate-900">
              Question formats{' '}
              <span className="font-normal text-slate-500">· choose one or more</span>
            </legend>
            <p className="mt-1 text-xs leading-5 text-slate-600">
              Every supported format uses four options and one correct answer. The question wording
              carries the selected format.
            </p>
            <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {QUESTION_TYPE_OPTIONS.map((option) => (
                <label
                  key={option.value}
                  className={`flex min-h-11 cursor-pointer items-center gap-3 border px-3 text-sm font-medium transition-colors ${questionTypes.includes(option.value) ? 'border-violet-400 bg-violet-50 text-violet-950' : 'border-slate-200 text-slate-700 hover:bg-slate-50'}`}
                >
                  <input
                    type="checkbox"
                    checked={questionTypes.includes(option.value)}
                    onChange={(event) => {
                      setQuestionTypes((current) =>
                        event.target.checked
                          ? [...current, option.value]
                          : current.filter((questionType) => questionType !== option.value),
                      );
                    }}
                    className="h-4 w-4 accent-violet-800 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-violet-700"
                  />
                  {option.label}
                </label>
              ))}
            </div>
            {questionTypes.length === 0 && (
              <p role="alert" className="mt-2 text-xs font-semibold text-rose-800">
                Choose at least one question format.
              </p>
            )}
          </fieldset>

          <fieldset className="border-t border-slate-200 pt-5">
            <legend className="text-sm font-semibold text-slate-900">
              Difficulty distribution{' '}
              <span className="font-normal text-slate-500">· totals must equal 100%</span>
            </legend>
            <div className="mt-3 grid gap-3 sm:grid-cols-3">
              {(['easy', 'medium', 'hard'] as const).map((level) => (
                <label key={level} className="block text-sm font-medium capitalize text-slate-700">
                  {level}
                  <div className="mt-1.5 flex items-center border border-slate-300">
                    <input
                      type="number"
                      min={0}
                      max={100}
                      value={distribution[level]}
                      onChange={(event) => {
                        setDistribution((value) => ({
                          ...value,
                          [level]: Number(event.target.value),
                        }));
                      }}
                      className="min-h-11 w-full px-3 focus:outline-none"
                    />
                    <span className="pr-3 text-slate-500">%</span>
                  </div>
                </label>
              ))}
            </div>
            {Object.values(distribution).reduce((sum, value) => sum + value, 0) !== 100 && (
              <p role="alert" className="mt-2 text-xs font-semibold text-rose-800">
                Distribution currently totals{' '}
                {Object.values(distribution).reduce((sum, value) => sum + value, 0)}%. Adjust it to
                exactly 100%.
              </p>
            )}
          </fieldset>

          {kind === 'cumulative' && (
            <fieldset className="border-t border-slate-200 pt-5">
              <legend className="text-sm font-semibold text-slate-900">
                Cumulative topic bands{' '}
                <span className="font-normal text-slate-500">
                  · server uses completed topics to determine the set size
                </span>
              </legend>
              <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
                {['1–5 topics', '6–10 topics', '11–20 topics', '21–30 topics', '31+ topics'].map(
                  (band, index) => (
                    <label key={band} className="block text-sm font-medium text-slate-700">
                      {band}
                      <input
                        type="number"
                        min={1}
                        max={200}
                        value={bandCounts[index]}
                        onChange={(event) => {
                          setBandCounts((current) =>
                            current.map((count, itemIndex) =>
                              itemIndex === index ? Number(event.target.value) : count,
                            ),
                          );
                        }}
                        className="mt-1.5 min-h-11 w-full border border-slate-300 px-3 focus:border-violet-600 focus:outline-none focus:ring-2 focus:ring-violet-100"
                      />
                    </label>
                  ),
                )}
              </div>
            </fieldset>
          )}
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 pt-5">
            <p className="inline-flex max-w-2xl items-start gap-2 text-xs leading-5 text-slate-600">
              <CircleHelp className="mt-0.5 h-4 w-4 shrink-0 text-violet-700" aria-hidden="true" />
              The timer starts only when a student is eligible and starts an attempt. The server
              selects from verified questions matching any selected format.
            </p>
            <button
              type="submit"
              disabled={
                createMutation.isPending ||
                questionTypes.length === 0 ||
                Object.values(distribution).reduce((sum, value) => sum + value, 0) !== 100 ||
                !isMarkingConfigurationComplete(
                  marksPerQuestion,
                  markingRule,
                  negativeNumerator,
                  negativeDenominator,
                )
              }
              className="inline-flex min-h-11 items-center gap-2 bg-violet-800 px-4 text-sm font-semibold text-white hover:bg-violet-900 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-violet-700 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
              {createMutation.isPending ? 'Saving draft…' : 'Save as draft'}
            </button>
          </div>
          {createMutation.isError && (
            <p role="alert" className="text-sm text-rose-800">
              Assessment draft could not be saved. Check the selected syllabus scope and
              configuration values.
            </p>
          )}
        </form>
      </section>

      <section className="border border-slate-200 bg-white">
        <div className="border-b border-slate-200 px-4 py-4 sm:px-6">
          <h2 className="text-lg font-semibold text-slate-950">Assessment library</h2>
          <p className="mt-1 text-sm text-slate-600">
            Question verification is the required publish gate.
          </p>
        </div>
        {assessmentItems.length === 0 ? (
          <EmptyState
            title="No assessment drafts"
            description="Configure a practice set above to begin."
          />
        ) : (
          <div className="divide-y divide-slate-200">
            {assessmentItems.map((assessment) => {
              const eligibleCount = getEligibleCount(assessment);
              const requiredCount =
                assessment.kind === 'cumulative' ? 1 : assessment.question_count;
              const ready = eligibleCount >= requiredCount;
              return (
                <article
                  key={assessment.id}
                  className="flex flex-col gap-4 p-4 sm:flex-row sm:items-center sm:justify-between sm:px-6"
                >
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`border px-2 py-1 text-[10px] font-bold uppercase tracking-wide ${assessment.status === 'published' ? 'border-emerald-200 bg-emerald-50 text-emerald-800' : 'border-slate-300 bg-slate-50 text-slate-700'}`}
                      >
                        {(assessment.workflow_state ?? assessment.status).replaceAll('_', ' ')}
                      </span>
                      <span className="text-xs font-semibold text-violet-800">
                        {assessmentKindLabel(assessment.kind)}
                      </span>
                    </div>
                    <h3 className="mt-2 text-base font-semibold text-slate-950">
                      {assessment.title}
                    </h3>
                    <p className="mt-0.5 text-sm text-slate-600" lang="te">
                      {assessment.title_te}
                    </p>
                    <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-600">
                      <span>
                        {assessment.question_count || 'Adaptive'} questions ·{' '}
                        {assessment.duration_minutes} min
                      </span>
                      <span>{assessment.marks_per_question} marks / question</span>
                      <span>{assessment.question_types.map(getQuestionTypeLabel).join(' · ')}</span>
                    </div>
                  </div>
                  <div className="flex shrink-0 flex-col items-start gap-2 sm:items-end">
                    {(assessment.workflow_state === 'DRAFT' ||
                      assessment.workflow_state === 'NEEDS_REVISION' ||
                      (!assessment.workflow_state && assessment.status === 'draft')) ? (
                      <>
                        <p
                          className={`inline-flex items-center gap-1.5 text-xs font-semibold ${ready ? 'text-emerald-800' : 'text-amber-900'}`}
                        >
                          {ready ? (
                            <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                          ) : (
                            <AlertTriangle className="h-4 w-4" aria-hidden="true" />
                          )}
                          {eligibleCount} verified / {requiredCount} required
                        </p>
                        {assessment.created_by === currentUserId ? <button
                          type="button"
                          disabled={submitMutation.isPending}
                          onClick={() => submitMutation.mutate(assessment.id)}
                          className="inline-flex min-h-10 items-center gap-2 bg-violet-800 px-4 text-sm font-semibold text-white hover:bg-violet-900 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-violet-800 disabled:cursor-not-allowed disabled:bg-slate-300"
                        >
                          <Send className="h-4 w-4" aria-hidden="true" />
                          {submitMutation.isPending ? 'Submitting…' : 'Submit for review'}
                        </button> : <p className="text-xs text-slate-500">The quiz author must submit this draft.</p>}
                      </>
                    ) : (
                      <>
                        {assessment.workflow_state === 'UNDER_REVIEW' ? (
                          <div className="flex flex-col items-stretch gap-2">
                            <textarea
                              rows={2}
                              value={reviewNotes[assessment.id] ?? ''}
                              onChange={(event) =>
                                setReviewNotes({
                                  ...reviewNotes,
                                  [assessment.id]: event.target.value,
                                })
                              }
                              placeholder="Reviewer feedback (required for revision requests)"
                              className="w-full rounded border border-slate-300 px-2 py-1.5 text-xs"
                            />
                            <div className="flex gap-2">
                              <button
                                type="button"
                                disabled={!ready || reviewMutation.isPending}
                                onClick={() =>
                                  reviewMutation.mutate({
                                    assessmentId: assessment.id,
                                    approved: true,
                                  })
                                }
                                className="rounded bg-emerald-800 px-3 py-2 text-xs font-semibold text-white disabled:opacity-50"
                              >
                                Approve
                              </button>
                              <button
                                type="button"
                                disabled={!reviewNotes[assessment.id]?.trim() || reviewMutation.isPending}
                                onClick={() =>
                                  reviewMutation.mutate({
                                    assessmentId: assessment.id,
                                    approved: false,
                                  })
                                }
                                className="rounded border border-red-300 px-3 py-2 text-xs font-semibold text-red-800 disabled:opacity-50"
                              >
                                Request revision
                              </button>
                            </div>
                          </div>
                        ) : assessment.workflow_state === 'APPROVED' ? (
                          <button
                            type="button"
                            disabled={!ready || publishMutation.isPending || verifiedQuery.isPending}
                            onClick={() => publishMutation.mutate(assessment.id)}
                            className="inline-flex min-h-10 items-center gap-2 bg-emerald-800 px-4 text-sm font-semibold text-white hover:bg-emerald-900 disabled:cursor-not-allowed disabled:bg-slate-300"
                          >
                            {publishMutation.isPending ? 'Publishing…' : ready ? 'Publish assessment' : 'Verify more questions'}
                          </button>
                        ) : assessment.workflow_state === 'PUBLISHED' || assessment.status === 'published' ? (
                          <p className="text-xs font-medium text-emerald-800">
                            Available to eligible students
                            {assessment.published_at
                              ? ` · ${new Date(assessment.published_at).toLocaleDateString('en-IN')}`
                              : ''}
                          </p>
                        ) : (
                          <p className="text-xs text-slate-500">This draft is awaiting submission by its author.</p>
                        )}
                      </>
                    )}
                  </div>
                </article>
              );
            })}
          </div>
        )}
        {verifiedQuery.isError && (
          <p role="alert" className="border-t border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">
            Could not verify the eligible question count. Publishing is disabled until the verified
            bank is available.
          </p>
        )}
        {publishMutation.isError && (
          <p role="alert" className="border-t border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">
            The server rejected publishing. Recheck syllabus version, verification status, and
            distinct question count.
          </p>
        )}
      </section>
    </div>
  );
}

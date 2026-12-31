import { useMemo, useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2, CircleHelp, Send } from 'lucide-react';
import { EmptyState, ErrorState, LoadingState } from '@/components/ui';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { notificationService } from '@/services';
import type { SyllabusTreeNode } from '@/types';
import { quizService } from '@/features/quizzes/api/quizService';
import type {
  AdminQuestion,
  Assessment,
  AssessmentCreatePayload,
  Difficulty,
  OptionId,
  QuestionDraft,
  QuestionOption,
} from '@/features/quizzes/types';
import { teacherPortalService } from '../portalService';

interface TopicChoice {
  id: string;
  title: string;
  unitId: string;
  unitTitle: string;
  subjectId: string;
  subjectTitle: string;
  stageId: string | null;
  paperId: string | null;
}

interface OptionDraft {
  textEn: string;
  textTe: string;
  explanationEn: string;
  explanationTe: string;
}

const optionIds: OptionId[] = ['A', 'B', 'C', 'D'];

function getTopicChoices(nodes: SyllabusTreeNode[]): TopicChoice[] {
  const choices: TopicChoice[] = [];
  const visit = (
    node: SyllabusTreeNode,
    parent: Omit<TopicChoice, 'id' | 'title'>,
  ): void => {
    const context = {
      ...parent,
      stageId: node.node_type === 'stage' ? node.id : parent.stageId,
      paperId: node.node_type === 'paper' ? node.id : parent.paperId,
      subjectId: node.node_type === 'subject' ? node.id : parent.subjectId,
      subjectTitle: node.node_type === 'subject' ? node.title : parent.subjectTitle,
      unitId: node.node_type === 'unit' ? node.id : parent.unitId,
      unitTitle: node.node_type === 'unit' ? node.title : parent.unitTitle,
    };
    if (
      node.node_type === 'topic' &&
      context.subjectId &&
      context.unitId &&
      context.subjectTitle &&
      context.unitTitle
    ) {
      choices.push({
        id: node.id,
        title: node.title,
        unitId: context.unitId,
        unitTitle: context.unitTitle,
        subjectId: context.subjectId,
        subjectTitle: context.subjectTitle,
        stageId: context.stageId,
        paperId: context.paperId,
      });
    }
    node.children.forEach((child) => visit(child, context));
  };
  const emptyContext = {
    unitId: '',
    unitTitle: '',
    subjectId: '',
    subjectTitle: '',
    stageId: null,
    paperId: null,
  };
  nodes.forEach((node) => visit(node, emptyContext));
  return choices;
}

function questionPayload(
  topic: TopicChoice,
  syllabusVersionId: string,
  promptEn: string,
  promptTe: string,
  options: OptionDraft[],
  correct: OptionId,
  difficulty: Difficulty,
  explanationEn: string,
  explanationTe: string,
  sourceTitle: string,
  sourceExcerpt: string,
  sourceUrl: string,
): QuestionDraft {
  const optionValues: QuestionOption[] = options.map((option, index) => ({
    option_id: (['A', 'B', 'C', 'D'] as const)[index] ?? 'A',
    text_en: option.textEn.trim(),
    text_te: option.textTe.trim(),
  }));
  return {
    syllabus_version_id: syllabusVersionId,
    stage_node_id: topic.stageId,
    paper_node_id: topic.paperId,
    subject_node_id: topic.subjectId,
    unit_node_id: topic.unitId,
    topic_node_id: topic.id,
    question_type: 'single_choice',
    difficulty,
    prompt_en: promptEn.trim(),
    prompt_te: promptTe.trim(),
    options: optionValues,
    correct_option_id: correct,
    explanation_en: explanationEn.trim(),
    explanation_te: explanationTe.trim(),
    option_explanations_en: Object.fromEntries(
      options.map((option, index) => [optionIds[index], option.explanationEn.trim()]),
    ) as Record<OptionId, string>,
    option_explanations_te: Object.fromEntries(
      options.map((option, index) => [optionIds[index], option.explanationTe.trim()]),
    ) as Record<OptionId, string>,
    source_title: sourceTitle.trim(),
    source_reference_ids: [],
    source_url: sourceUrl.trim() || null,
    source_pages: [],
    source_excerpt: sourceExcerpt.trim(),
  };
}

function assessmentPayload(
  topic: TopicChoice,
  versionId: string,
  title: string,
  titleTe: string,
  questionCount: number,
  duration: number,
  marks: number,
  negativeNumerator: number,
  negativeDenominator: number,
): AssessmentCreatePayload {
  return {
    syllabus_version_id: versionId,
    kind: 'topic',
    title: title.trim(),
    title_te: titleTe.trim(),
    stage_node_id: topic.stageId,
    paper_node_id: topic.paperId,
    subject_node_id: topic.subjectId,
    unit_node_id: topic.unitId,
    topic_node_id: topic.id,
    question_count: questionCount,
    question_bands: [],
    duration_minutes: duration,
    marks_per_question: marks,
    negative_marking_numerator: negativeNumerator,
    negative_marking_denominator: negativeDenominator,
    difficulty_distribution: { easy: 30, medium: 50, hard: 20 },
    question_types: ['single_choice'],
    max_attempts: 0,
  };
}

const emptyOption: OptionDraft = {
  textEn: '',
  textTe: '',
  explanationEn: '',
  explanationTe: '',
};

function workflowLabel(assessment: Assessment): string {
  return (assessment.workflow_state ?? assessment.status).replaceAll('_', ' ').toLowerCase();
}

export function TeacherQuizzesPage() {
  useDocumentTitle('Quiz authoring');
  const queryClient = useQueryClient();
  const syllabusQuery = useQuery({
    queryKey: ['syllabus', 'active'],
    queryFn: notificationService.getActiveSyllabus,
  });
  const assignmentsQuery = useQuery({
    queryKey: ['teacher', 'portal', 'assignments'],
    queryFn: teacherPortalService.listAssignments,
  });
  const questionQuery = useQuery({
    queryKey: ['teacher', 'portal', 'questions'],
    queryFn: quizService.listTeacherQuestions,
  });
  const assessmentQuery = useQuery({
    queryKey: ['teacher', 'portal', 'assessments'],
    queryFn: quizService.listTeacherAssessments,
  });

  const [selectedTopicId, setSelectedTopicId] = useState('');
  const [promptEn, setPromptEn] = useState('');
  const [promptTe, setPromptTe] = useState('');
  const [options, setOptions] = useState<OptionDraft[]>(() =>
    optionIds.map(() => ({ ...emptyOption })),
  );
  const [correct, setCorrect] = useState<OptionId>('A');
  const [difficulty, setDifficulty] = useState<Difficulty>('medium');
  const [explanationEn, setExplanationEn] = useState('');
  const [explanationTe, setExplanationTe] = useState('');
  const [sourceTitle, setSourceTitle] = useState('');
  const [sourceExcerpt, setSourceExcerpt] = useState('');
  const [sourceUrl, setSourceUrl] = useState('');
  const [quizTitle, setQuizTitle] = useState('');
  const [quizTitleTe, setQuizTitleTe] = useState('');
  const [questionCount, setQuestionCount] = useState(10);
  const [duration, setDuration] = useState(30);
  const [marks, setMarks] = useState(1);
  const [negativeNumerator, setNegativeNumerator] = useState(0);
  const [negativeDenominator, setNegativeDenominator] = useState(1);
  const [message, setMessage] = useState('');

  const topics = useMemo(
    () => getTopicChoices(syllabusQuery.data?.hierarchy ?? []),
    [syllabusQuery.data?.hierarchy],
  );
  const assignmentResponse = assignmentsQuery.data;
  const assignments = Array.isArray(assignmentResponse)
    ? assignmentResponse
    : (assignmentResponse?.assignments ?? []);
  const assignedSubjectIds = new Set(assignments.map((entry) => entry.subject_id));
  const availableTopics = topics.filter((topic) => assignedSubjectIds.has(topic.subjectId));
  const selectedTopic = availableTopics.find((topic) => topic.id === selectedTopicId);
  const questions = questionQuery.data?.questions ?? [];
  const assessments = assessmentQuery.data?.assessments ?? [];

  const refresh = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ['teacher', 'portal', 'questions'] }),
      queryClient.invalidateQueries({ queryKey: ['teacher', 'portal', 'assessments'] }),
    ]);
  };
  const createQuestion = useMutation({
    mutationFn: quizService.createTeacherQuestion,
    onSuccess: async (created: AdminQuestion) => {
      setMessage(`Question ${created.id} submitted for administrator verification.`);
      setPromptEn('');
      setPromptTe('');
      setOptions(optionIds.map(() => ({ ...emptyOption })));
      setExplanationEn('');
      setExplanationTe('');
      setSourceTitle('');
      setSourceExcerpt('');
      setSourceUrl('');
      await refresh();
    },
  });
  const createAssessment = useMutation({
    mutationFn: quizService.createTeacherAssessment,
    onSuccess: async (created) => {
      setMessage(`Quiz "${created.title}" saved as a draft.`);
      await refresh();
    },
  });
  const submitAssessment = useMutation({
    mutationFn: quizService.submitTeacherAssessment,
    onSuccess: async () => {
      setMessage('Quiz submitted to administrators for review.');
      await refresh();
    },
  });

  if (
    syllabusQuery.isPending ||
    assignmentsQuery.isPending ||
    questionQuery.isPending ||
    assessmentQuery.isPending
  ) {
    return <LoadingState label="Loading assigned syllabus and quiz records…" />;
  }
  const error =
    syllabusQuery.error ??
    assignmentsQuery.error ??
    questionQuery.error ??
    assessmentQuery.error;
  if (error) {
    return (
      <ErrorState
        title="Quiz workspace unavailable"
        message={error.message}
        onRetry={() => {
          void syllabusQuery.refetch();
          void assignmentsQuery.refetch();
          void questionQuery.refetch();
          void assessmentQuery.refetch();
        }}
      />
    );
  }
  const activeVersion = syllabusQuery.data?.version;
  if (!activeVersion) {
    return (
      <EmptyState
        title="No active syllabus"
        description="A published syllabus is required before authoring a quiz."
      />
    );
  }
  const activeVersionId = activeVersion.id;

  function submitQuestion(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedTopic) return;
    createQuestion.mutate(
      questionPayload(
        selectedTopic,
        activeVersionId,
        promptEn,
        promptTe,
        options,
        correct,
        difficulty,
        explanationEn,
        explanationTe,
        sourceTitle,
        sourceExcerpt,
        sourceUrl,
      ),
    );
  }

  function submitQuiz(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedTopic) return;
    createAssessment.mutate(
      assessmentPayload(
        selectedTopic,
        activeVersionId,
        quizTitle,
        quizTitleTe,
        questionCount,
        duration,
        marks,
        negativeNumerator,
        negativeDenominator,
      ),
    );
  }

  return (
    <div className="space-y-6">
      <header>
        <p className="text-xs font-semibold uppercase tracking-wide text-brand-700">
          Teacher workspace
        </p>
        <h1 className="mt-1 text-2xl font-bold text-slate-900">Quiz authoring and review</h1>
        <p className="mt-1 max-w-3xl text-sm text-slate-600">
          Create bilingual, sourced questions for assigned syllabus topics, then prepare a quiz and
          submit it for administrator approval. Drafts are not student-visible.
        </p>
      </header>
      {message ? <p role="status" className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-800">{message}</p> : null}
      {createQuestion.isError || createAssessment.isError || submitAssessment.isError ? (
        <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-800">
          {(createQuestion.error ?? createAssessment.error ?? submitAssessment.error)?.message}
        </p>
      ) : null}

      <section className="grid gap-6 xl:grid-cols-2">
        <form onSubmit={submitQuestion} className="space-y-4 rounded-xl border border-slate-200 bg-white p-5">
          <div className="flex items-center gap-2"><CircleHelp className="h-5 w-5 text-brand-600" /><h2 className="font-bold text-slate-900">Create bilingual question</h2></div>
          <label className="block text-sm font-medium text-slate-700">
            Assigned syllabus topic
            <select required value={selectedTopicId} onChange={(event) => setSelectedTopicId(event.target.value)} className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2">
              <option value="">Select topic</option>
              {availableTopics.map((topic) => <option key={topic.id} value={topic.id}>{topic.subjectTitle} · {topic.unitTitle} · {topic.title}</option>)}
            </select>
          </label>
          <label className="block text-sm font-medium text-slate-700">Question · English<textarea required value={promptEn} onChange={(event) => setPromptEn(event.target.value)} rows={2} className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2" /></label>
          <label className="block text-sm font-medium text-slate-700">ప్రశ్న · తెలుగు<textarea required value={promptTe} onChange={(event) => setPromptTe(event.target.value)} rows={2} lang="te" className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2" /></label>
          <div className="space-y-3">
            {options.map((option, index) => (
              <fieldset key={optionIds[index]} className="grid gap-2 rounded-lg border border-slate-200 p-3 sm:grid-cols-2">
                <legend className="px-1 text-xs font-bold text-slate-600">Option {optionIds[index]}</legend>
                <input required aria-label={`Option ${optionIds[index]} English`} value={option.textEn} onChange={(event) => setOptions(options.map((entry, item) => item === index ? { ...entry, textEn: event.target.value } : entry))} placeholder="English option" className="rounded border border-slate-300 px-2 py-1.5 text-sm" />
                <input required aria-label={`Option ${optionIds[index]} Telugu`} value={option.textTe} onChange={(event) => setOptions(options.map((entry, item) => item === index ? { ...entry, textTe: event.target.value } : entry))} placeholder="తెలుగు ఎంపిక" lang="te" className="rounded border border-slate-300 px-2 py-1.5 text-sm" />
                <input required aria-label={`Option ${optionIds[index]} English explanation`} value={option.explanationEn} onChange={(event) => setOptions(options.map((entry, item) => item === index ? { ...entry, explanationEn: event.target.value } : entry))} placeholder="Why this option is correct/incorrect · English" className="rounded border border-slate-300 px-2 py-1.5 text-xs sm:col-span-2" />
                <input required aria-label={`Option ${optionIds[index]} Telugu explanation`} value={option.explanationTe} onChange={(event) => setOptions(options.map((entry, item) => item === index ? { ...entry, explanationTe: event.target.value } : entry))} placeholder="ఈ ఎంపికకు వివరణ · తెలుగు" lang="te" className="rounded border border-slate-300 px-2 py-1.5 text-xs sm:col-span-2" />
              </fieldset>
            ))}
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="text-sm font-medium text-slate-700">Correct option<select value={correct} onChange={(event) => setCorrect(event.target.value as OptionId)} className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2">{optionIds.map((id) => <option key={id}>{id}</option>)}</select></label>
            <label className="text-sm font-medium text-slate-700">Difficulty<select value={difficulty} onChange={(event) => setDifficulty(event.target.value as Difficulty)} className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2"><option value="easy">Easy</option><option value="medium">Medium</option><option value="hard">Hard</option></select></label>
          </div>
          <label className="block text-sm font-medium text-slate-700">Explanation · English<textarea required value={explanationEn} onChange={(event) => setExplanationEn(event.target.value)} rows={2} className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2" /></label>
          <label className="block text-sm font-medium text-slate-700">వివరణ · తెలుగు<textarea required value={explanationTe} onChange={(event) => setExplanationTe(event.target.value)} rows={2} lang="te" className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2" /></label>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="text-sm font-medium text-slate-700">Source title<input required value={sourceTitle} onChange={(event) => setSourceTitle(event.target.value)} className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2" /></label>
            <label className="text-sm font-medium text-slate-700">Source URL (optional)<input type="url" value={sourceUrl} onChange={(event) => setSourceUrl(event.target.value)} className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2" /></label>
          </div>
          <label className="block text-sm font-medium text-slate-700">Verifiable source excerpt<textarea required value={sourceExcerpt} onChange={(event) => setSourceExcerpt(event.target.value)} rows={3} className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2" /></label>
          <button type="submit" disabled={!selectedTopic || createQuestion.isPending} className="rounded-lg bg-brand-700 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50">{createQuestion.isPending ? 'Submitting…' : 'Submit question for verification'}</button>
        </form>

        <div className="space-y-6">
          <form onSubmit={submitQuiz} className="space-y-4 rounded-xl border border-slate-200 bg-white p-5">
            <div className="flex items-center gap-2"><CheckCircle2 className="h-5 w-5 text-brand-600" /><h2 className="font-bold text-slate-900">Create topic quiz</h2></div>
            <label className="block text-sm font-medium text-slate-700">Topic<select required value={selectedTopicId} onChange={(event) => setSelectedTopicId(event.target.value)} className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2"><option value="">Select assigned topic</option>{availableTopics.map((topic) => <option key={topic.id} value={topic.id}>{topic.subjectTitle} · {topic.title}</option>)}</select></label>
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="text-sm font-medium text-slate-700">Quiz title · English<input required value={quizTitle} onChange={(event) => setQuizTitle(event.target.value)} className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2" /></label>
              <label className="text-sm font-medium text-slate-700">శీర్షిక · తెలుగు<input required value={quizTitleTe} onChange={(event) => setQuizTitleTe(event.target.value)} lang="te" className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2" /></label>
              <label className="text-sm font-medium text-slate-700">Question count<input type="number" min={1} max={200} value={questionCount} onChange={(event) => setQuestionCount(Number(event.target.value))} className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2" /></label>
              <label className="text-sm font-medium text-slate-700">Duration · minutes<input type="number" min={1} max={600} value={duration} onChange={(event) => setDuration(Number(event.target.value))} className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2" /></label>
              <label className="text-sm font-medium text-slate-700">Marks per question<input type="number" min="0.01" step="0.01" value={marks} onChange={(event) => setMarks(Number(event.target.value))} className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2" /></label>
              <fieldset className="grid grid-cols-2 gap-2">
                <legend className="text-sm font-medium text-slate-700">Incorrect-answer penalty (ratio)</legend>
                <input aria-label="Penalty numerator" type="number" min={0} value={negativeNumerator} onChange={(event) => setNegativeNumerator(Number(event.target.value))} className="mt-1 rounded-lg border border-slate-300 px-3 py-2" />
                <input aria-label="Penalty denominator" type="number" min={1} value={negativeDenominator} onChange={(event) => setNegativeDenominator(Number(event.target.value))} className="mt-1 rounded-lg border border-slate-300 px-3 py-2" />
              </fieldset>
            </div>
            <p className="text-xs text-slate-500">The penalty is configurable for this quiz; 0/1 means no negative marking. Publication remains gated on verified questions.</p>
            <button type="submit" disabled={!selectedTopic || createAssessment.isPending} className="rounded-lg bg-brand-700 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50">{createAssessment.isPending ? 'Saving…' : 'Save quiz draft'}</button>
          </form>

          <section className="rounded-xl border border-slate-200 bg-white p-5">
            <h2 className="font-bold text-slate-900">Your questions</h2>
            {questions.length ? <ul className="mt-3 divide-y divide-slate-100">{questions.map((question) => <li key={question.id} className="py-3"><p className="text-sm font-medium text-slate-800">{question.topic_title} · {question.prompt_en}</p><p className="mt-1 text-xs text-slate-500">Version {question.version_number} · {question.verification_status.replaceAll('_', ' ')}{question.reviewer_note ? ` · ${question.reviewer_note}` : ''}</p></li>)}</ul> : <p className="mt-2 text-sm text-slate-500">No questions authored yet.</p>}
          </section>

          <section className="rounded-xl border border-slate-200 bg-white p-5">
            <h2 className="font-bold text-slate-900">Your quiz drafts and submissions</h2>
            {assessments.length ? <ul className="mt-3 divide-y divide-slate-100">{assessments.map((assessment) => <QuizRow key={assessment.id} assessment={assessment} onSubmit={(id) => submitAssessment.mutate(id)} submitting={submitAssessment.isPending} />)}</ul> : <p className="mt-2 text-sm text-slate-500">No quiz drafts yet.</p>}
          </section>
        </div>
      </section>
    </div>
  );
}

function QuizRow({
  assessment,
  onSubmit,
  submitting,
}: {
  assessment: Assessment;
  onSubmit: (id: string) => void;
  submitting: boolean;
}) {
  const canSubmit = assessment.workflow_state === 'DRAFT' || assessment.workflow_state === 'NEEDS_REVISION';
  return (
    <li className="flex flex-wrap items-center justify-between gap-3 py-3">
      <div>
        <p className="text-sm font-semibold text-slate-800">{assessment.title}</p>
        <p className="text-xs text-slate-500">{workflowLabel(assessment)} · {assessment.question_count} questions · {assessment.duration_minutes} min</p>
        {assessment.review_note ? <p className="mt-1 text-xs text-amber-800">{assessment.review_note}</p> : null}
      </div>
      {canSubmit ? <button type="button" disabled={submitting} onClick={() => onSubmit(assessment.id)} className="inline-flex items-center gap-1.5 rounded-lg border border-brand-300 px-3 py-2 text-xs font-semibold text-brand-800 disabled:opacity-50"><Send className="h-3.5 w-3.5" />Submit for review</button> : null}
    </li>
  );
}

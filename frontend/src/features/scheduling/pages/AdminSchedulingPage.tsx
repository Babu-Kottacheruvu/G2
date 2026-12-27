import { useMemo, useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  ArrowRight,
  CalendarDays,
  Check,
  CheckCircle2,
  Clock3,
  GitBranch,
  RefreshCw,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { EmptyState, ErrorState, LoadingState } from '@/components/ui';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { notificationService } from '@/services';
import { schedulingService } from '../api/schedulingService';
import type {
  SchedulePlan,
  SchedulePreviewPayload,
  TopicComplexity,
  TopicOverride,
} from '../types';
import { addDays, getSubjects, getTopics, localDateString } from '../utils';

function defaultExamDate(): string {
  return localDateString(addDays(new Date(), 120));
}

function formatDate(date: string): string {
  return new Intl.DateTimeFormat('en-IN', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  }).format(new Date(`${date}T00:00:00`));
}

export function AdminSchedulingPage() {
  useDocumentTitle('Schedule planning');
  const queryClient = useQueryClient();
  const [startDate, setStartDate] = useState(() => localDateString(new Date()));
  const [examDate, setExamDate] = useState(defaultExamDate);
  const [learningPath, setLearningPath] = useState('group2');
  const [cohort, setCohort] = useState('default');
  const [draft, setDraft] = useState<SchedulePlan | null>(null);
  const [confirmPublish, setConfirmPublish] = useState(false);
  const [notice, setNotice] = useState('');
  const [prerequisitesChanged, setPrerequisitesChanged] = useState(false);
  const [dependencyTopicId, setDependencyTopicId] = useState('');
  const [dependencyIds, setDependencyIds] = useState<string[]>([]);
  const [dependencyNotice, setDependencyNotice] = useState('');
  const [subjectPriorities, setSubjectPriorities] = useState<Record<string, string>>({});
  const [topicOverrides, setTopicOverrides] = useState<TopicOverride[]>([]);
  const [overrideTopicId, setOverrideTopicId] = useState('');
  const [overrideDuration, setOverrideDuration] = useState('');
  const [overrideComplexity, setOverrideComplexity] = useState<TopicComplexity | ''>('');
  const [overrideImportance, setOverrideImportance] = useState('');
  const [advancedSettingsDirty, setAdvancedSettingsDirty] = useState(false);

  const syllabusQuery = useQuery({
    queryKey: ['syllabus', 'active'],
    queryFn: notificationService.getActiveSyllabus,
  });
  const startDateObj = new Date(`${startDate}T00:00:00`);
  const activeCalendarQuery = useQuery({
    queryKey: ['admin', 'schedule', 'current', cohort, learningPath],
    queryFn: () =>
      schedulingService.getCalendar(
        localDateString(new Date()),
        localDateString(addDays(new Date(), 366)),
        learningPath,
        cohort,
      ),
    enabled: Boolean(syllabusQuery.data?.version),
    staleTime: 30_000,
  });
  const topics = useMemo(
    () => getTopics(syllabusQuery.data?.hierarchy ?? []),
    [syllabusQuery.data?.hierarchy],
  );
  const subjects = useMemo(
    () => getSubjects(syllabusQuery.data?.hierarchy ?? []),
    [syllabusQuery.data?.hierarchy],
  );
  const subjectTitles = useMemo(
    () => new Map(subjects.map((subject) => [subject.id, subject.title])),
    [subjects],
  );
  const topicTitles = useMemo(
    () => new Map(topics.map((topic) => [topic.id, topic.title])),
    [topics],
  );

  const previewMutation = useMutation({
    mutationFn: (payload: SchedulePreviewPayload) => schedulingService.previewSchedule(payload),
    onSuccess: async (plan) => {
      setDraft(plan);
      setConfirmPublish(false);
      setNotice('Draft preview is ready. The currently published schedule is unchanged.');
      setDependencyNotice('');
      setPrerequisitesChanged(false);
      setAdvancedSettingsDirty(false);
      await queryClient.invalidateQueries({ queryKey: ['admin', 'schedule', 'plan', plan.id] });
    },
  });
  const planDetailQuery = useQuery({
    queryKey: ['admin', 'schedule', 'plan', draft?.id],
    queryFn: () => schedulingService.getPlan(draft?.id ?? ''),
    enabled: Boolean(draft?.id),
    staleTime: 0,
  });
  const recalculateMutation = useMutation({
    mutationFn: (id: string) => schedulingService.recalculatePlan(id),
    onSuccess: (plan) => {
      setDraft(plan);
      setConfirmPublish(false);
      setNotice('Draft recalculated with the latest topic prerequisites.');
      setPrerequisitesChanged(false);
      void queryClient.invalidateQueries({ queryKey: ['admin', 'schedule', 'plan', plan.id] });
    },
  });
  const publishMutation = useMutation({
    mutationFn: (id: string) => schedulingService.publishPlan(id),
    onSuccess: async (plan) => {
      setDraft(plan);
      setConfirmPublish(false);
      setNotice('Schedule published. The previous plan has been replaced.');
      await queryClient.invalidateQueries({ queryKey: ['admin', 'schedule', 'current'] });
      await queryClient.invalidateQueries({ queryKey: ['scheduling', 'calendar'] });
      await queryClient.invalidateQueries({ queryKey: ['admin', 'schedule', 'plan', plan.id] });
    },
  });
  const dependencyMutation = useMutation({
    mutationFn: () => {
      const versionId = syllabusQuery.data?.version?.id;
      if (!versionId || !dependencyTopicId) {
        throw new Error('Choose a topic from the active syllabus.');
      }
      return schedulingService.updateDependencies(versionId, dependencyTopicId, dependencyIds);
    },
    onSuccess: async () => {
      setDependencyNotice('Prerequisite list saved. Recalculate the draft to apply the change.');
      setNotice('');
      setPrerequisitesChanged(true);
      if (draft?.id) {
        await queryClient.invalidateQueries({ queryKey: ['admin', 'schedule', 'plan', draft.id] });
      }
    },
  });

  const displayedPlan: SchedulePlan | null =
    draft && planDetailQuery.data
      ? {
          ...draft,
          ...planDetailQuery.data,
          ...(draft.feasibility ? { feasibility: draft.feasibility } : {}),
        }
      : draft;
  const currentScheduleId = activeCalendarQuery.data?.schedule_id ?? null;
  const isReplacement = Boolean(displayedPlan?.revision_of_id ?? currentScheduleId);
  const isDateRangeValid = Boolean(startDate && examDate && examDate > startDate);
  const planMatchesSettings = Boolean(
    displayedPlan &&
    displayedPlan.syllabus_version_id === syllabusQuery.data?.version?.id &&
    displayedPlan.learning_start_date === startDate &&
    displayedPlan.exam_date === examDate &&
    displayedPlan.learning_path === learningPath.trim() &&
    displayedPlan.cohort === cohort.trim(),
  );
  const finalPlanMatchesSettings = planMatchesSettings && !advancedSettingsDirty;

  function buildPreviewPayload(): SchedulePreviewPayload | null {
    const versionId = syllabusQuery.data?.version?.id;
    if (!versionId || !isDateRangeValid) return null;
    const priorities = Object.fromEntries(
      Object.entries(subjectPriorities)
        .filter(([subjectId, value]) => subjectTitles.has(subjectId) && value.trim() !== '')
        .map(([subjectId, value]) => [subjectId, Number(value)]),
    );
    const activeTopicIds = new Set(topics.map((topic) => topic.id));
    const activeOverrides = topicOverrides.filter((item) => activeTopicIds.has(item.topic_id));
    return {
      syllabus_version_id: versionId,
      exam_date: examDate,
      learning_start_date: startDate,
      learning_path: learningPath.trim(),
      cohort: cohort.trim(),
      ...(currentScheduleId ? { replaces_schedule_id: currentScheduleId } : {}),
      ...(Object.keys(priorities).length > 0 ? { subject_priorities: priorities } : {}),
      ...(activeOverrides.length > 0 ? { topic_overrides: activeOverrides } : {}),
    };
  }

  function submitPreview(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const payload = buildPreviewPayload();
    if (!payload) return;
    setNotice('');
    setConfirmPublish(false);
    previewMutation.mutate(payload);
  }

  function addTopicOverride() {
    if (!overrideTopicId) return;
    const override: TopicOverride = { topic_id: overrideTopicId };
    if (overrideDuration.trim()) override.duration_minutes = Number(overrideDuration);
    if (overrideComplexity) override.complexity = overrideComplexity;
    if (overrideImportance.trim()) override.importance = Number(overrideImportance);
    if (Object.keys(override).length === 1) return;
    setTopicOverrides((current) => [
      ...current.filter((item) => item.topic_id !== overrideTopicId),
      override,
    ]);
    setAdvancedSettingsDirty(true);
    setOverrideDuration('');
    setOverrideComplexity('');
    setOverrideImportance('');
  }

  function selectDependencyTopic(topicId: string) {
    setDependencyTopicId(topicId);
    setDependencyIds([]);
    setDependencyNotice('');
  }

  const mutationError =
    previewMutation.error?.message ??
    recalculateMutation.error?.message ??
    publishMutation.error?.message ??
    dependencyMutation.error?.message;

  return (
    <div className="space-y-7">
      <header>
        <p className="text-xs font-semibold uppercase tracking-[0.16em] text-brand-700">
          Schedule control
        </p>
        <h1 className="mt-1 text-3xl font-semibold leading-tight tracking-tight text-slate-900 sm:text-4xl">
          Plan a syllabus cycle
        </h1>
        <p className="mt-2 max-w-3xl text-base leading-6 text-slate-600">
          Preview topic coverage, resolve conflicts, then publish deliberately. A draft never
          interrupts the schedule students already use.
        </p>
      </header>

      {syllabusQuery.isPending ? (
        <LoadingState label="Checking the active official syllabus…" />
      ) : syllabusQuery.isError ? (
        <ErrorState
          title="Could not load the active syllabus"
          message={syllabusQuery.error.message}
          onRetry={() => void syllabusQuery.refetch()}
        />
      ) : !syllabusQuery.data.version ? (
        <EmptyState
          title="No active syllabus version"
          description="Approve and publish an official syllabus before planning a cohort schedule."
        />
      ) : (
        <>
          <section className="grid gap-4 border-y border-slate-200 bg-white px-4 py-4 sm:grid-cols-[1fr_auto] sm:items-center sm:px-5">
            <div className="flex items-start gap-3">
              <div className="mt-0.5 grid h-10 w-10 place-items-center border border-brand-100 bg-brand-50 text-brand-700">
                <ShieldCheck className="h-5 w-5" aria-hidden="true" />
              </div>
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                  Active syllabus · {syllabusQuery.data.version.version_code}
                </p>
                <h2 className="mt-0.5 text-sm font-semibold text-slate-900">
                  {syllabusQuery.data.version.title}
                </h2>
                <p className="mt-1 text-xs text-slate-500">
                  {topics.length} official syllabus topics and subtopics · published version only
                </p>
              </div>
            </div>
            <span className="inline-flex items-center gap-1.5 self-start rounded bg-emerald-50 px-2.5 py-1.5 text-xs font-semibold text-emerald-800 sm:self-center">
              <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
              Verified version
            </span>
          </section>

          <section className="grid gap-6 lg:grid-cols-[minmax(0,0.9fr)_minmax(340px,1.1fr)]">
            <form
              onSubmit={submitPreview}
              className="space-y-5 border-y border-slate-200 bg-white px-4 py-5 sm:px-5"
            >
              <div className="flex items-center gap-2">
                <CalendarDays className="h-4 w-4 text-brand-700" aria-hidden="true" />
                <h2 className="text-sm font-bold text-slate-900">Planning window</h2>
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <label className="block text-xs font-semibold text-slate-700">
                  Learning begins
                  <input
                    type="date"
                    required
                    value={startDate}
                    onChange={(event) => {
                      setStartDate(event.target.value);
                    }}
                    className="mt-1.5 block w-full rounded-md border border-slate-300 px-3 py-2.5 text-sm font-normal text-slate-900 focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-100"
                  />
                </label>
                <label className="block text-xs font-semibold text-slate-700">
                  Examination date
                  <input
                    type="date"
                    required
                    min={localDateString(addDays(startDateObj, 1))}
                    value={examDate}
                    onChange={(event) => {
                      setExamDate(event.target.value);
                    }}
                    className="mt-1.5 block w-full rounded-md border border-slate-300 px-3 py-2.5 text-sm font-normal text-slate-900 focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-100"
                  />
                </label>
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <label className="block text-xs font-semibold text-slate-700">
                  Learning path
                  <input
                    type="text"
                    required
                    maxLength={64}
                    value={learningPath}
                    onChange={(event) => {
                      setLearningPath(event.target.value);
                    }}
                    className="mt-1.5 block w-full rounded-md border border-slate-300 px-3 py-2.5 text-sm font-normal text-slate-900 focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-100"
                  />
                </label>
                <label className="block text-xs font-semibold text-slate-700">
                  Cohort
                  <input
                    type="text"
                    required
                    maxLength={64}
                    value={cohort}
                    onChange={(event) => {
                      setCohort(event.target.value);
                    }}
                    className="mt-1.5 block w-full rounded-md border border-slate-300 px-3 py-2.5 text-sm font-normal text-slate-900 focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-100"
                  />
                </label>
              </div>

              <details className="border-y border-slate-200 bg-slate-50/60">
                <summary className="cursor-pointer px-3 py-3 text-xs font-semibold text-slate-800">
                  Planning weights and topic estimates
                  <span className="ml-2 font-normal text-slate-500">
                    Optional · update before preview
                  </span>
                </summary>
                <div className="space-y-4 border-t border-slate-200 px-3 py-3">
                  <fieldset>
                    <legend className="text-xs font-semibold text-slate-800">
                      Subject balance
                    </legend>
                    <p className="mt-1 text-xs leading-5 text-slate-500">
                      Leave at the default weight, or set 0.25–5. Higher weights distribute more
                      classes toward that subject without removing any topics.
                    </p>
                    <div className="mt-2 grid gap-2 sm:grid-cols-2">
                      {subjects.map((subject) => (
                        <label
                          key={subject.id}
                          className="flex items-center justify-between gap-3 text-xs text-slate-700"
                        >
                          <span className="truncate">{subject.title}</span>
                          <input
                            type="number"
                            min={0.25}
                            max={5}
                            step={0.25}
                            value={subjectPriorities[subject.id] ?? ''}
                            placeholder="1"
                            aria-label={`${subject.title} scheduling weight`}
                            onChange={(event) => {
                              setSubjectPriorities((current) => ({
                                ...current,
                                [subject.id]: event.target.value,
                              }));
                              setAdvancedSettingsDirty(true);
                            }}
                            className="w-20 rounded border border-slate-300 bg-white px-2 py-1.5 text-xs focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-100"
                          />
                        </label>
                      ))}
                    </div>
                  </fieldset>

                  <fieldset className="border-t border-slate-200 pt-3">
                    <legend className="text-xs font-semibold text-slate-800">
                      Topic estimates
                    </legend>
                    <p className="mt-1 text-xs leading-5 text-slate-500">
                      Optional admin estimates supplement the official syllabus. Do not assign
                      importance unless it is supported by the notification or approved curriculum.
                    </p>
                    <div className="mt-2 grid gap-2 sm:grid-cols-2">
                      <label className="text-xs font-medium text-slate-700 sm:col-span-2">
                        Topic
                        <select
                          value={overrideTopicId}
                          onChange={(event) => {
                            setOverrideTopicId(event.target.value);
                          }}
                          className="mt-1 block w-full rounded border border-slate-300 bg-white px-2.5 py-2 text-xs"
                        >
                          <option value="">Choose a topic</option>
                          {topics.map((topic) => (
                            <option value={topic.id} key={topic.id}>
                              {topic.subjectTitle ? `${topic.subjectTitle} · ` : ''}
                              {topic.title}
                            </option>
                          ))}
                        </select>
                      </label>
                      <label className="text-xs font-medium text-slate-700">
                        Estimated minutes
                        <input
                          type="number"
                          min={15}
                          max={480}
                          value={overrideDuration}
                          onChange={(event) => {
                            setOverrideDuration(event.target.value);
                          }}
                          className="mt-1 block w-full rounded border border-slate-300 bg-white px-2.5 py-2 text-xs"
                        />
                      </label>
                      <label className="text-xs font-medium text-slate-700">
                        Complexity
                        <select
                          value={overrideComplexity}
                          onChange={(event) => {
                            const value = event.target.value;
                            if (
                              value === '' ||
                              value === 'easy' ||
                              value === 'medium' ||
                              value === 'hard'
                            ) {
                              setOverrideComplexity(value);
                            }
                          }}
                          className="mt-1 block w-full rounded border border-slate-300 bg-white px-2.5 py-2 text-xs"
                        >
                          <option value="">Use syllabus/default</option>
                          <option value="easy">Easy</option>
                          <option value="medium">Medium</option>
                          <option value="hard">Hard</option>
                        </select>
                      </label>
                      <label className="text-xs font-medium text-slate-700">
                        Importance (0–100)
                        <input
                          type="number"
                          min={0}
                          max={100}
                          value={overrideImportance}
                          onChange={(event) => {
                            setOverrideImportance(event.target.value);
                          }}
                          className="mt-1 block w-full rounded border border-slate-300 bg-white px-2.5 py-2 text-xs"
                        />
                      </label>
                      <button
                        type="button"
                        disabled={
                          !overrideTopicId ||
                          (!overrideDuration && !overrideComplexity && !overrideImportance)
                        }
                        onClick={addTopicOverride}
                        className="self-end rounded border border-brand-200 bg-brand-50 px-3 py-2 text-xs font-semibold text-brand-800 hover:bg-brand-100 disabled:cursor-not-allowed disabled:opacity-50"
                      >
                        Add estimate
                      </button>
                    </div>
                    {topicOverrides.length > 0 && (
                      <ul className="mt-3 divide-y divide-slate-200 border-t border-slate-200">
                        {topicOverrides.map((override) => (
                          <li
                            key={override.topic_id}
                            className="flex items-center justify-between gap-3 py-2 text-xs"
                          >
                            <span className="min-w-0 truncate text-slate-700">
                              {topicTitles.get(override.topic_id) ?? override.topic_id}
                              <span className="ml-1 text-slate-500">
                                {[
                                  override.duration_minutes
                                    ? `${String(override.duration_minutes)}m`
                                    : '',
                                  override.complexity ?? '',
                                  override.importance !== undefined
                                    ? `importance ${String(override.importance)}`
                                    : '',
                                ]
                                  .filter(Boolean)
                                  .join(' · ')}
                              </span>
                            </span>
                            <button
                              type="button"
                              onClick={() => {
                                setTopicOverrides((current) =>
                                  current.filter((item) => item.topic_id !== override.topic_id),
                                );
                                setAdvancedSettingsDirty(true);
                              }}
                              aria-label={`Remove estimate for ${topicTitles.get(override.topic_id) ?? override.topic_id}`}
                              className="shrink-0 font-semibold text-slate-500 hover:text-red-700"
                            >
                              Remove
                            </button>
                          </li>
                        ))}
                      </ul>
                    )}
                  </fieldset>
                </div>
              </details>

              {activeCalendarQuery.isPending ? (
                <p className="text-xs text-slate-500">Checking for a currently published plan…</p>
              ) : activeCalendarQuery.isError ? (
                <div className="rounded-md border border-red-200 bg-red-50 p-3">
                  <p className="text-xs font-semibold text-red-800">Could not check active plan</p>
                  <p className="mt-1 text-xs text-red-700">{activeCalendarQuery.error.message}</p>
                  <button
                    type="button"
                    onClick={() => void activeCalendarQuery.refetch()}
                    className="mt-2 text-xs font-semibold text-red-800 underline"
                  >
                    Try again
                  </button>
                </div>
              ) : currentScheduleId ? (
                <div className="flex items-start gap-2 border-l-2 border-amber-500 bg-amber-50/70 px-3 py-2.5">
                  <AlertTriangle
                    className="mt-0.5 h-4 w-4 shrink-0 text-amber-700"
                    aria-hidden="true"
                  />
                  <p className="text-xs leading-5 text-amber-900">
                    A published plan is live for this path and cohort. Preview will prepare a
                    replacement; students keep the current plan until you publish the draft.
                  </p>
                </div>
              ) : (
                <p className="border-l-2 border-emerald-600 bg-emerald-50/60 px-3 py-2.5 text-xs text-emerald-900">
                  No published plan found for this cohort and path. A successful publish will make
                  the preview live.
                </p>
              )}

              <div className="border-t border-slate-100 pt-4">
                <p className="flex items-center gap-2 text-xs font-semibold text-slate-800">
                  <Clock3 className="h-4 w-4 text-slate-500" aria-hidden="true" />
                  Protected exam runway
                </p>
                <p className="mt-1.5 text-xs leading-5 text-slate-500">
                  The last five calendar days before the exam are reserved for four revision
                  sessions and a full-length mock. New topics are scheduled before that window.
                </p>
              </div>
              <button
                type="submit"
                disabled={
                  !isDateRangeValid ||
                  previewMutation.isPending ||
                  activeCalendarQuery.isPending ||
                  activeCalendarQuery.isError ||
                  !learningPath.trim() ||
                  !cohort.trim()
                }
                className="inline-flex w-full items-center justify-center gap-2 rounded-md bg-brand-700 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-brand-800 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <Sparkles className="h-4 w-4" aria-hidden="true" />
                {previewMutation.isPending ? 'Building preview…' : 'Preview schedule'}
                {!previewMutation.isPending && (
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                )}
              </button>
              {!isDateRangeValid && (
                <p className="-mt-3 text-xs text-red-700">
                  Exam date must follow the learning start date.
                </p>
              )}
            </form>

            <section className="space-y-4">
              {activeCalendarQuery.isSuccess && currentScheduleId && (
                <div className="border-y border-amber-200 bg-amber-50/50 px-4 py-3 sm:px-5">
                  <p className="text-xs font-semibold uppercase tracking-wide text-amber-900">
                    Current plan remains active
                  </p>
                  <p className="mt-1 break-all font-mono text-[11px] text-amber-800">
                    {currentScheduleId}
                  </p>
                  <p className="mt-1 text-xs text-amber-900">
                    {activeCalendarQuery.data.entries.length} upcoming entries returned for preview;
                    publishing a replacement is a separate action.
                  </p>
                </div>
              )}
              {previewMutation.isError && (
                <ErrorState
                  title="Schedule preview failed"
                  message={previewMutation.error.message}
                  onRetry={() => {
                    const payload = buildPreviewPayload();
                    if (payload) previewMutation.mutate(payload);
                    else void syllabusQuery.refetch();
                  }}
                />
              )}
              {planDetailQuery.isError && displayedPlan && (
                <p role="alert" className="text-xs text-amber-800">
                  Could not refresh the saved draft details. Showing the latest preview returned by
                  the server.
                </p>
              )}
              {notice && (
                <p
                  role="status"
                  className="flex items-center gap-2 text-sm font-medium text-emerald-800"
                >
                  <Check className="h-4 w-4" aria-hidden="true" />
                  {notice}
                </p>
              )}
              {displayedPlan ? (
                <PlanPreview
                  plan={displayedPlan}
                  topicTitles={topicTitles}
                  subjectTitles={subjectTitles}
                  isReplacement={isReplacement}
                  needsNewPreview={!finalPlanMatchesSettings}
                  dependenciesNeedRecalculation={prerequisitesChanged}
                  recalculatePending={recalculateMutation.isPending}
                  publishPending={publishMutation.isPending}
                  confirmingPublish={confirmPublish}
                  onRecalculate={() => {
                    recalculateMutation.mutate(displayedPlan.id);
                  }}
                  onRequestPublish={() => {
                    setConfirmPublish(true);
                  }}
                  onCancelPublish={() => {
                    setConfirmPublish(false);
                  }}
                  onPublish={() => {
                    publishMutation.mutate(displayedPlan.id);
                  }}
                />
              ) : (
                <div className="flex min-h-72 flex-col justify-center border-y border-dashed border-slate-300 bg-white px-5 py-7 text-center">
                  <div className="mx-auto grid h-12 w-12 place-items-center border border-slate-200 bg-slate-50 text-slate-500">
                    <CalendarDays className="h-5 w-5" aria-hidden="true" />
                  </div>
                  <h2 className="mt-4 text-sm font-semibold text-slate-900">
                    Your preview will appear here
                  </h2>
                  <p className="mx-auto mt-1 max-w-sm text-xs leading-5 text-slate-500">
                    Choose a date window to see scheduled syllabus topics, conflicts, and the
                    reserved five-day revision plan.
                  </p>
                </div>
              )}
              {mutationError && (
                <p role="alert" className="text-sm text-red-700">
                  {mutationError}
                </p>
              )}
            </section>
          </section>

          <DependencyEditor
            topics={topics}
            selectedTopicId={dependencyTopicId}
            selectedIds={dependencyIds}
            isSaving={dependencyMutation.isPending}
            notice={dependencyNotice}
            {...(dependencyMutation.error ? { error: dependencyMutation.error.message } : {})}
            onSelectTopic={selectDependencyTopic}
            onToggleDependency={(id) => {
              setDependencyIds((current) =>
                current.includes(id) ? current.filter((item) => item !== id) : [...current, id],
              );
            }}
            onSave={() => {
              dependencyMutation.mutate();
            }}
          />
        </>
      )}
    </div>
  );
}

interface PlanPreviewProps {
  plan: SchedulePlan;
  topicTitles: Map<string, string>;
  subjectTitles: Map<string, string>;
  isReplacement: boolean;
  needsNewPreview: boolean;
  dependenciesNeedRecalculation: boolean;
  recalculatePending: boolean;
  publishPending: boolean;
  confirmingPublish: boolean;
  onRecalculate: () => void;
  onRequestPublish: () => void;
  onCancelPublish: () => void;
  onPublish: () => void;
}

function PlanPreview({
  plan,
  topicTitles,
  subjectTitles,
  isReplacement,
  needsNewPreview,
  dependenciesNeedRecalculation,
  recalculatePending,
  publishPending,
  confirmingPublish,
  onRecalculate,
  onRequestPublish,
  onCancelPublish,
  onPublish,
}: PlanPreviewProps) {
  const feasibility = plan.feasibility;
  const entries = feasibility?.entries ?? plan.entries;
  const conflicts = feasibility?.conflicts ?? plan.conflicts ?? [];
  const feasible = feasibility?.feasible ?? conflicts.length === 0;
  const unscheduledIds = feasibility?.unscheduled_topic_ids ?? [];
  const revisionDates = feasibility?.revision_dates ?? [];
  const scheduledTopics =
    feasibility?.scheduled_topic_count ??
    entries.filter((entry) => entry.activity_type === 'topic').length;
  const requiredTopics =
    feasibility?.required_topic_count ?? scheduledTopics + unscheduledIds.length;

  return (
    <section className="border-y border-slate-200 bg-white" aria-label="Schedule preview">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-200 px-4 py-4 sm:px-5">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-wide text-brand-700">
            Draft · {plan.status}
          </p>
          <h2 className="mt-1 text-base font-bold text-slate-900">Preview schedule</h2>
          <p className="mt-1 text-xs text-slate-500">
            {formatDate(plan.learning_start_date)}{' '}
            <ArrowRight className="mx-1 inline h-3 w-3" aria-hidden="true" /> Exam{' '}
            {formatDate(plan.exam_date)}
          </p>
        </div>
        <span
          className={`inline-flex items-center gap-1.5 px-2.5 py-1 text-xs font-semibold ${
            feasible ? 'bg-emerald-50 text-emerald-800' : 'bg-red-50 text-red-800'
          }`}
        >
          {feasible ? (
            <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
          ) : (
            <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
          )}
          {feasible ? 'Feasible' : 'Needs attention'}
        </span>
      </div>

      <div className="grid grid-cols-2 border-b border-slate-200 sm:grid-cols-4">
        <Metric
          label="Topics scheduled"
          value={`${String(scheduledTopics)} / ${String(requiredTopics)}`}
        />
        <Metric label="Teaching days" value={String(feasibility?.available_teaching_days ?? '—')} />
        <Metric label="Revision days" value={String(revisionDates.length)} />
        <Metric label="Scheduled blocks" value={String(entries.length)} />
      </div>

      {conflicts.length > 0 && (
        <div className="space-y-2 border-b border-red-200 bg-red-50/50 px-4 py-4 sm:px-5">
          <h3 className="flex items-center gap-2 text-xs font-bold uppercase tracking-wide text-red-900">
            <AlertTriangle className="h-4 w-4" aria-hidden="true" />
            Conflicts to resolve ({conflicts.length})
          </h3>
          <ul className="space-y-2">
            {conflicts.map((conflict, index) => (
              <li
                key={`${conflict.code}-${String(index)}`}
                className="text-xs leading-5 text-red-900"
              >
                <span className="font-semibold">{conflict.message}</span>
                {conflict.topic_ids && conflict.topic_ids.length > 0 && (
                  <p className="mt-1 text-red-800">
                    Affected: {conflict.topic_ids.map((id) => topicTitles.get(id) ?? id).join(', ')}
                  </p>
                )}
                {conflict.subject_ids && conflict.subject_ids.length > 0 && (
                  <p className="mt-1 text-red-800">
                    Subjects:{' '}
                    {conflict.subject_ids.map((id) => subjectTitles.get(id) ?? id).join(', ')}
                  </p>
                )}
                {conflict.dates && (
                  <p className="mt-1 text-red-800">
                    Dates: {conflict.dates.map(formatDate).join(', ')}
                  </p>
                )}
                {conflict.available_teaching_days !== undefined && (
                  <p className="mt-1 text-red-800">
                    {String(conflict.required_topics ?? requiredTopics)} topics need time; only{' '}
                    {String(conflict.available_teaching_days)} teaching days are available.
                  </p>
                )}
              </li>
            ))}
          </ul>
          {unscheduledIds.length > 0 && (
            <div className="border-t border-red-200 pt-2">
              <p className="text-xs font-semibold text-red-900">Unscheduled syllabus topics</p>
              <ul className="mt-1 grid gap-1 text-xs text-red-800 sm:grid-cols-2">
                {unscheduledIds.map((id) => (
                  <li key={id}>{topicTitles.get(id) ?? id}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      <div className="border-b border-slate-200 px-4 py-4 sm:px-5">
        <div className="flex items-center justify-between gap-3">
          <div>
            <h3 className="text-xs font-bold text-slate-900">Five-day revision and mock window</h3>
            <p className="mt-1 text-[11px] text-slate-500">
              Protected immediately before the examination
            </p>
          </div>
          <span className="font-mono text-[11px] text-slate-500">
            {revisionDates.length ? `${String(revisionDates.length)} days` : '5 days'}
          </span>
        </div>
        <div className="mt-3 grid grid-cols-5 gap-1.5">
          {revisionDates.length ? (
            revisionDates.map((date, index) => {
              const dayEntry = entries.find((entry) => entry.scheduled_date === date);
              return (
                <div
                  key={date}
                  className="min-w-0 border-t-2 border-brand-500 bg-brand-50/50 px-2 py-2"
                >
                  <p className="text-xs font-semibold text-slate-700">Day {index + 1}</p>
                  <p className="mt-0.5 truncate text-xs text-slate-500">{formatDate(date)}</p>
                  <p className="mt-1 line-clamp-2 text-xs leading-4 text-brand-900">
                    {dayEntry?.title ?? 'Reserved'}
                  </p>
                </div>
              );
            })
          ) : (
            <p className="col-span-5 text-xs text-slate-500">
              Preview required to show the five reserved days.
            </p>
          )}
        </div>
      </div>

      <div className="px-4 py-4 sm:px-5">
        <div className="flex items-end justify-between gap-3">
          <div>
            <h3 className="text-xs font-bold text-slate-900">Scheduled activity</h3>
            <p className="mt-1 text-xs text-slate-500">
              Ordered by date · official syllabus topics only
            </p>
          </div>
          <span className="text-xs text-slate-500">{entries.length} entries</span>
        </div>
        {entries.length === 0 ? (
          <p className="mt-3 text-xs text-amber-800">No activities were returned for this draft.</p>
        ) : (
          <ol className="mt-3 max-h-[370px] divide-y divide-slate-100 overflow-y-auto">
            {[...entries]
              .sort((left, right) => left.scheduled_date.localeCompare(right.scheduled_date))
              .map((entry) => (
                <li
                  key={entry.id ?? `${entry.scheduled_date}-${entry.title}`}
                  className="flex items-center gap-3 py-2.5"
                >
                  <time
                    dateTime={entry.scheduled_date}
                    className="w-[82px] shrink-0 font-mono text-[11px] text-slate-500"
                  >
                    {formatDate(entry.scheduled_date)}
                  </time>
                  <span
                    className={`h-1.5 w-1.5 shrink-0 rounded-full ${
                      entry.activity_type === 'topic' ? 'bg-brand-600' : 'bg-amber-500'
                    }`}
                  />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-xs font-medium text-slate-800">{entry.title}</p>
                    <p className="mt-0.5 truncate text-xs text-slate-500">
                      {entry.activity_type === 'topic' && entry.subject_id
                        ? (entry.subject_name ??
                          subjectTitles.get(entry.subject_id) ??
                          'Official syllabus subject')
                        : entry.activity_type.replace('_', ' ')}
                      {entry.activity_type === 'topic' && entry.topic_id
                        ? ` · ${topicTitles.get(entry.topic_id) ?? 'Official syllabus topic'}`
                        : ''}
                      {entry.preparation_due_date
                        ? ` · Prepare by ${formatDate(entry.preparation_due_date)}`
                        : ''}
                    </p>
                  </div>
                  <span className="shrink-0 text-xs tabular-nums text-slate-500">
                    {entry.duration_minutes}m
                  </span>
                </li>
              ))}
          </ol>
        )}
      </div>

      <div className="border-t border-slate-200 bg-slate-50 px-4 py-3 sm:px-5">
        {(needsNewPreview || dependenciesNeedRecalculation) && (
          <p className="mb-3 border-l-2 border-amber-500 bg-amber-50 px-3 py-2 text-xs leading-5 text-amber-900">
            {needsNewPreview ? (
              <>
                Planning settings have changed since this draft was created. Preview the updated
                settings before recalculating or publishing.
              </>
            ) : (
              <>
                Prerequisite links were updated. Recalculate this draft to apply them before
                publishing.
              </>
            )}
          </p>
        )}
        {confirmingPublish ? (
          <div className="space-y-3" role="alertdialog" aria-label="Confirm schedule publication">
            <p className="text-xs font-semibold leading-5 text-slate-900">
              {isReplacement
                ? 'Publish this replacement? The current schedule stays active until publication succeeds.'
                : 'Publish this schedule to make it visible to students?'}
            </p>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={onPublish}
                disabled={
                  publishPending || !feasible || needsNewPreview || dependenciesNeedRecalculation
                }
                className="rounded-md bg-brand-700 px-3 py-2 text-xs font-semibold text-white hover:bg-brand-800 disabled:opacity-50"
              >
                {publishPending
                  ? 'Publishing…'
                  : isReplacement
                    ? 'Confirm replacement'
                    : 'Confirm publish'}
              </button>
              <button
                type="button"
                onClick={onCancelPublish}
                className="rounded-md border border-slate-300 px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-white"
              >
                Keep as draft
              </button>
            </div>
          </div>
        ) : (
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-xs text-slate-500">
              {feasible
                ? 'Review the dates, then publish when you are ready.'
                : 'Resolve conflicts and recalculate before publishing.'}
            </p>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={onRecalculate}
                disabled={recalculatePending || plan.status !== 'draft' || needsNewPreview}
                className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:border-brand-300 hover:text-brand-700 disabled:opacity-50"
              >
                <RefreshCw
                  className={`h-3.5 w-3.5 ${recalculatePending ? 'animate-spin' : ''}`}
                  aria-hidden="true"
                />
                Recalculate
              </button>
              <button
                type="button"
                onClick={onRequestPublish}
                disabled={
                  !feasible ||
                  plan.status !== 'draft' ||
                  needsNewPreview ||
                  dependenciesNeedRecalculation
                }
                className="rounded-md bg-brand-700 px-3 py-2 text-xs font-semibold text-white hover:bg-brand-800 disabled:cursor-not-allowed disabled:opacity-50"
              >
                Publish…
              </button>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="border-b border-r border-slate-200 px-3 py-3 last:border-r-0 sm:px-4">
      <p className="truncate text-xs font-medium uppercase tracking-wide text-slate-500">{label}</p>
      <p className="mt-1 text-base font-semibold tabular-nums text-slate-900">{value}</p>
    </div>
  );
}

interface DependencyEditorProps {
  topics: { id: string; title: string; subjectTitle: string }[];
  selectedTopicId: string;
  selectedIds: string[];
  isSaving: boolean;
  notice: string;
  error?: string;
  onSelectTopic: (id: string) => void;
  onToggleDependency: (id: string) => void;
  onSave: () => void;
}

function DependencyEditor({
  topics,
  selectedTopicId,
  selectedIds,
  isSaving,
  notice,
  error,
  onSelectTopic,
  onToggleDependency,
  onSave,
}: DependencyEditorProps) {
  return (
    <details className="group border-y border-slate-200 bg-white">
      <summary className="flex cursor-pointer list-none items-center justify-between gap-3 px-4 py-4 sm:px-5 [&::-webkit-details-marker]:hidden">
        <span className="flex items-center gap-2">
          <GitBranch className="h-4 w-4 text-brand-700" aria-hidden="true" />
          <span>
            <span className="block text-sm font-semibold text-slate-900">Topic prerequisites</span>
            <span className="mt-0.5 block text-xs text-slate-500">
              Adjust the authoritative syllabus dependency links before replanning.
            </span>
          </span>
        </span>
        <span className="text-xs font-semibold text-brand-700 group-open:hidden">Manage</span>
        <span className="hidden text-xs font-semibold text-slate-500 group-open:inline">Close</span>
      </summary>
      <div className="space-y-4 border-t border-slate-200 px-4 py-4 sm:px-5">
        <p className="border-l-2 border-amber-500 bg-amber-50 px-3 py-2 text-xs leading-5 text-amber-900">
          Saving replaces the selected topic’s full prerequisite list. The API does not return
          existing links; select only when you know the complete intended list. Leave the list empty
          only to remove all prerequisites.
        </p>
        <label className="block max-w-lg text-xs font-semibold text-slate-700">
          Syllabus topic
          <select
            value={selectedTopicId}
            onChange={(event) => {
              onSelectTopic(event.target.value);
            }}
            className="mt-1.5 block w-full rounded-md border border-slate-300 bg-white px-3 py-2.5 text-sm font-normal text-slate-900 focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-100"
          >
            <option value="">Choose a topic</option>
            {topics.map((topic) => (
              <option value={topic.id} key={topic.id}>
                {topic.subjectTitle ? `${topic.subjectTitle} · ` : ''}
                {topic.title}
              </option>
            ))}
          </select>
        </label>
        {selectedTopicId && (
          <>
            <fieldset className="max-h-52 overflow-y-auto border border-slate-200 px-3 py-2">
              <legend className="px-1 text-[11px] font-semibold text-slate-600">
                Complete prerequisite list
              </legend>
              {topics
                .filter((topic) => topic.id !== selectedTopicId)
                .map((topic) => (
                  <label
                    key={topic.id}
                    className="flex items-center gap-2 py-1.5 text-xs text-slate-700"
                  >
                    <input
                      type="checkbox"
                      checked={selectedIds.includes(topic.id)}
                      onChange={() => {
                        onToggleDependency(topic.id);
                      }}
                      className="h-4 w-4 rounded border-slate-300 text-brand-700 focus:ring-brand-600"
                    />
                    <span>
                      {topic.subjectTitle ? `${topic.subjectTitle} · ` : ''}
                      {topic.title}
                    </span>
                  </label>
                ))}
              {topics.length <= 1 && (
                <p className="py-2 text-xs text-slate-500">No other topics in this syllabus.</p>
              )}
            </fieldset>
            <button
              type="button"
              onClick={onSave}
              disabled={isSaving}
              className="rounded-md border border-brand-200 bg-brand-50 px-3 py-2 text-xs font-semibold text-brand-800 hover:bg-brand-100 disabled:opacity-50"
            >
              {isSaving ? 'Saving prerequisites…' : 'Save full prerequisite list'}
            </button>
          </>
        )}
        {notice && (
          <p role="status" className="text-xs font-medium text-emerald-800">
            {notice}
          </p>
        )}
        {error && (
          <p role="alert" className="text-xs text-red-700">
            {error}
          </p>
        )}
      </div>
    </details>
  );
}

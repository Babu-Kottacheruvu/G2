import { useEffect, useMemo, useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  BookOpenCheck,
  Check,
  Clock3,
  FileText,
  Languages,
  RefreshCw,
  Sparkles,
} from 'lucide-react';
import { EmptyState, ErrorState, LoadingState } from '@/components/ui';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { useAuthStore } from '@/stores/authStore';
import { notificationService } from '@/services';
import type { SyllabusTreeNode } from '@/types';
import { lessonService, type GenerateLessonPayload } from '../api/lessonService';
import type {
  BilingualLessonContent,
  GeneratedLesson,
  LessonLanguage,
  LessonLanguageContent,
  LessonCitation,
  LessonQuizQuestion,
  LessonSection,
  LessonStatus,
  LessonReference,
} from '../types';

interface TopicChoice {
  id: string;
  title: string;
  subjectId: string;
  subjectTitle: string;
  subtopics: { id: string; title: string }[];
}

function getTopicChoices(nodes: SyllabusTreeNode[]): TopicChoice[] {
  const choices: TopicChoice[] = [];
  const visit = (node: SyllabusTreeNode, subjectId: string | null, subjectTitle: string) => {
    const activeSubjectId = node.node_type === 'subject' ? node.id : subjectId;
    const activeSubjectTitle = node.node_type === 'subject' ? node.title : subjectTitle;
    if (node.node_type === 'topic' && activeSubjectId) {
      const subtopics: TopicChoice['subtopics'] = [];
      const collect = (child: SyllabusTreeNode) => {
        if (child.node_type === 'subtopic') {
          subtopics.push({ id: child.id, title: child.title });
        }
        child.children.forEach(collect);
      };
      node.children.forEach(collect);
      choices.push({
        id: node.id,
        title: node.title,
        subjectId: activeSubjectId,
        subjectTitle: activeSubjectTitle,
        subtopics,
      });
    }
    node.children.forEach((child) => {
      visit(child, activeSubjectId, activeSubjectTitle);
    });
  };
  nodes.forEach((node) => {
    visit(node, null, '');
  });
  return choices;
}

function statusLabel(status: LessonStatus): string {
  return status.replaceAll('_', ' ');
}

function sectionLabel(key: string): string {
  return key.replaceAll('_', ' ');
}

function citationLabel(
  citation: LessonCitation,
  sources: GeneratedLesson['source_catalog'],
): string {
  const source = sources.find((item) => item.id === citation.reference_id);
  const pages = citation.page_numbers.length
    ? ` · page${citation.page_numbers.length === 1 ? '' : 's'} ${citation.page_numbers.join(', ')}`
    : '';
  return `${source?.title ?? citation.reference_id}${pages} · ${citation.note}`;
}

function languagePart(content: BilingualLessonContent, language: LessonLanguage) {
  return language === 'en' ? content.english : content.telugu;
}

function replaceLanguagePart(
  content: BilingualLessonContent,
  language: LessonLanguage,
  next: LessonLanguageContent,
): BilingualLessonContent {
  return language === 'en' ? { ...content, english: next } : { ...content, telugu: next };
}

function lessonError(error: unknown): string {
  return error instanceof Error ? error.message : 'The lesson request failed.';
}

function parseReferencePages(value: string): Record<string, string> {
  if (!value.trim()) return {};
  const parsed: unknown = JSON.parse(value);
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
    throw new Error('Page excerpts must be a JSON object keyed by positive page number.');
  }
  const pages: Record<string, string> = {};
  for (const [page, text] of Object.entries(parsed)) {
    if (!/^[1-9]\d*$/.test(page) || typeof text !== 'string' || !text.trim()) {
      throw new Error('Each page excerpt needs a positive page number and non-empty text.');
    }
    pages[page] = text;
  }
  return pages;
}

export function LessonStudioPage() {
  useDocumentTitle('Bilingual lesson studio');
  const queryClient = useQueryClient();
  const user = useAuthStore((state) => state.user);
  const isAdmin = user?.role === 'admin';
  const [topicId, setTopicId] = useState('');
  const [teacherId, setTeacherId] = useState('');
  const [language, setLanguage] = useState<'en' | 'te' | 'both'>('both');
  const [referenceIds, setReferenceIds] = useState<string[]>([]);
  const [previousContext, setPreviousContext] = useState('');
  const [jobId, setJobId] = useState('');
  const [lessonId, setLessonId] = useState('');
  const [draftContent, setDraftContent] = useState<BilingualLessonContent | null>(null);
  const [reviewNote, setReviewNote] = useState('');
  const [errorMessage, setErrorMessage] = useState('');
  const [referenceTitle, setReferenceTitle] = useState('');
  const [referenceContent, setReferenceContent] = useState('');
  const [referenceUrl, setReferenceUrl] = useState('');
  const [referencePages, setReferencePages] = useState('');

  const syllabusQuery = useQuery({
    queryKey: ['syllabus', 'active'],
    queryFn: notificationService.getActiveSyllabus,
  });
  const teachersQuery = useQuery({
    queryKey: ['lessons', 'teacher-personas'],
    queryFn: lessonService.listTeacherPersonas,
  });
  const lessonsQuery = useQuery({
    queryKey: ['lessons', 'review-list'],
    queryFn: lessonService.listLessons,
  });
  const referencesQuery = useQuery({
    queryKey: ['lessons', 'references'],
    queryFn: lessonService.listReferences,
  });
  const jobQuery = useQuery({
    queryKey: ['lessons', 'generation', jobId],
    queryFn: () => lessonService.getGeneration(jobId),
    enabled: Boolean(jobId),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === 'queued' || status === 'running' ? 2000 : false;
    },
  });
  const lessonQuery = useQuery({
    queryKey: ['lessons', 'detail', lessonId],
    queryFn: () => lessonService.getLesson(lessonId),
    enabled: Boolean(lessonId),
  });

  const topics = useMemo(
    () => getTopicChoices(syllabusQuery.data?.hierarchy ?? []),
    [syllabusQuery.data?.hierarchy],
  );
  const selectedTopic = topics.find((topic) => topic.id === topicId);
  const teachers = (teachersQuery.data ?? []).filter(
    (teacher) => teacher.is_active && teacher.subject_id === selectedTopic?.subjectId,
  );
  const approvedReferences = (referencesQuery.data ?? []).filter(
    (reference) => reference.is_approved,
  );
  const lesson: GeneratedLesson | null = lessonQuery.data ?? jobQuery.data?.lesson ?? null;

  useEffect(() => {
    if (jobQuery.data?.lesson?.id) setLessonId(jobQuery.data.lesson.id);
  }, [jobQuery.data?.lesson?.id]);

  useEffect(() => {
    if (lesson) {
      setDraftContent(lesson.content);
      setReviewNote(lesson.review_note ?? '');
    }
  }, [lesson]);

  useEffect(() => {
    if (!teachers.some((teacher) => teacher.id === teacherId)) {
      setTeacherId(teachers[0]?.id ?? '');
    }
  }, [teacherId, teachers]);

  const generateMutation = useMutation({
    mutationFn: (payload: GenerateLessonPayload) => lessonService.generate(payload),
    onSuccess: async (job) => {
      setErrorMessage('');
      setJobId(job.id);
      if (job.lesson?.id) setLessonId(job.lesson.id);
      await queryClient.invalidateQueries({ queryKey: ['lessons', 'review-list'] });
    },
    onError: (error) => {
      setErrorMessage(lessonError(error));
    },
  });
  const saveMutation = useMutation({
    mutationFn: () => {
      if (!lesson || !draftContent) throw new Error('Choose a lesson draft to edit.');
      return lessonService.updateLesson(lesson.id, draftContent, reviewNote);
    },
    onSuccess: async (updated) => {
      setErrorMessage('');
      setLessonId(updated.id);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['lessons', 'detail', updated.id] }),
        queryClient.invalidateQueries({ queryKey: ['lessons', 'review-list'] }),
      ]);
    },
    onError: (error) => {
      setErrorMessage(lessonError(error));
    },
  });
  const approveMutation = useMutation({
    mutationFn: () => {
      if (!lesson) throw new Error('Choose a lesson draft to approve.');
      return lessonService.approveLesson(lesson.id, reviewNote);
    },
    onSuccess: async (updated) => {
      setErrorMessage('');
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['lessons', 'detail', updated.id] }),
        queryClient.invalidateQueries({ queryKey: ['lessons', 'review-list'] }),
      ]);
    },
    onError: (error) => {
      setErrorMessage(lessonError(error));
    },
  });
  const submitMutation = useMutation({
    mutationFn: () => {
      if (!lesson) throw new Error('Choose a lesson draft to submit.');
      return lessonService.submitLesson(lesson.id);
    },
    onSuccess: async (updated) => {
      setErrorMessage('');
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['lessons', 'detail', updated.id] }),
        queryClient.invalidateQueries({ queryKey: ['lessons', 'review-list'] }),
      ]);
    },
    onError: (error) => {
      setErrorMessage(lessonError(error));
    },
  });
  const rejectMutation = useMutation({
    mutationFn: () => {
      if (!lesson) throw new Error('Choose a lesson draft to reject.');
      return lessonService.rejectLesson(lesson.id, reviewNote);
    },
    onSuccess: async (updated) => {
      setErrorMessage('');
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['lessons', 'detail', updated.id] }),
        queryClient.invalidateQueries({ queryKey: ['lessons', 'review-list'] }),
      ]);
    },
    onError: (error) => {
      setErrorMessage(lessonError(error));
    },
  });
  const publishMutation = useMutation({
    mutationFn: () => {
      if (!lesson) throw new Error('Choose an approved lesson to publish.');
      return lessonService.publishLesson(lesson.id);
    },
    onSuccess: async (updated) => {
      setErrorMessage('');
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['lessons', 'detail', updated.id] }),
        queryClient.invalidateQueries({ queryKey: ['lessons', 'review-list'] }),
      ]);
    },
    onError: (error) => {
      setErrorMessage(lessonError(error));
    },
  });
  const createReferenceMutation = useMutation({
    mutationFn: (pages: Record<string, string>) =>
      lessonService.createReference({
        title: referenceTitle.trim(),
        source_type: 'government_doc',
        content: referenceContent.trim(),
        ...(referenceUrl.trim() ? { url: referenceUrl.trim() } : {}),
        pages,
      }),
    onSuccess: async () => {
      setReferenceTitle('');
      setReferenceContent('');
      setReferenceUrl('');
      setReferencePages('');
      await queryClient.invalidateQueries({ queryKey: ['lessons', 'references'] });
    },
    onError: (error) => {
      setErrorMessage(lessonError(error));
    },
  });
  const approveReferenceMutation = useMutation({
    mutationFn: lessonService.approveReference,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['lessons', 'references'] });
    },
    onError: (error) => {
      setErrorMessage(lessonError(error));
    },
  });

  const isDirty = Boolean(
    lesson &&
    ((draftContent !== null && JSON.stringify(lesson.content) !== JSON.stringify(draftContent)) ||
      reviewNote !== (lesson.review_note ?? '')),
  );
  const isSaving = saveMutation.isPending;
  const isReviewing =
    submitMutation.isPending ||
    approveMutation.isPending ||
    rejectMutation.isPending ||
    publishMutation.isPending;

  function submitGeneration(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!syllabusQuery.data?.version || !selectedTopic || !teacherId) return;
    setErrorMessage('');
    setLessonId('');
    setDraftContent(null);
    generateMutation.mutate({
      syllabus_version_id: syllabusQuery.data.version.id,
      topic_id: selectedTopic.id,
      teacher_persona_id: teacherId,
      language,
      approved_reference_ids: referenceIds,
      ...(previousContext.trim() ? { previous_lesson_context: previousContext.trim() } : {}),
    });
  }

  function updateLanguage(
    activeContent: BilingualLessonContent,
    languageCode: LessonLanguage,
    update: (part: LessonLanguageContent) => LessonLanguageContent,
  ) {
    setDraftContent(
      replaceLanguagePart(
        activeContent,
        languageCode,
        update(languagePart(activeContent, languageCode)),
      ),
    );
  }

  function updateSection(
    languageCode: LessonLanguage,
    sectionKey: string,
    update: (section: LessonSection) => LessonSection,
  ) {
    setDraftContent((current) => {
      if (!current) return current;
      return replaceLanguagePart(current, languageCode, {
        ...languagePart(current, languageCode),
        sections: languagePart(current, languageCode).sections.map((section) =>
          section.section_key === sectionKey ? update(section) : section,
        ),
      });
    });
  }

  function updateQuestion(
    languageCode: LessonLanguage,
    questionIndex: number,
    update: (question: LessonQuizQuestion) => LessonQuizQuestion,
  ) {
    setDraftContent((current) => {
      if (!current) return current;
      const part = languagePart(current, languageCode);
      return replaceLanguagePart(current, languageCode, {
        ...part,
        quiz_questions: part.quiz_questions.map((question, index) =>
          index === questionIndex ? update(question) : question,
        ),
      });
    });
  }

  function submitReference(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setErrorMessage('');
    try {
      createReferenceMutation.mutate(parseReferencePages(referencePages));
    } catch (error) {
      setErrorMessage(lessonError(error));
    }
  }

  const workflowState = lesson?.workflow_state;
  const canEdit = workflowState === 'GENERATED' || workflowState === 'NEEDS_REVISION';

  return (
    <div className="space-y-7">
      <header>
        <p className="text-xs font-semibold uppercase tracking-[0.16em] text-brand-700">
          Lesson studio
        </p>
        <h1 className="mt-1 text-3xl font-semibold leading-tight tracking-tight text-slate-900 sm:text-4xl">
          Bilingual APPSC lesson review
        </h1>
        <p className="mt-2 max-w-3xl text-base leading-6 text-slate-600">
          Generate from an approved syllabus topic and approved source material. Every draft remains
          unpublished until a subject reviewer signs it off.
        </p>
      </header>

      {errorMessage ? (
        <div
          role="alert"
          className="border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
        >
          {errorMessage}
        </div>
      ) : null}

      <section className="grid gap-6 xl:grid-cols-[minmax(300px,0.8fr)_minmax(0,1.2fr)]">
        <form
          onSubmit={submitGeneration}
          className="space-y-4 border-y border-slate-200 bg-white px-4 py-5 sm:px-5"
        >
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-brand-700" aria-hidden="true" />
            <h2 className="text-base font-bold text-slate-900">Generate a lesson draft</h2>
          </div>
          {syllabusQuery.isPending ? (
            <LoadingState label="Loading the active approved syllabus…" />
          ) : syllabusQuery.isError ? (
            <ErrorState
              title="Could not load the approved syllabus"
              message={syllabusQuery.error.message}
              onRetry={() => void syllabusQuery.refetch()}
            />
          ) : !syllabusQuery.data.version ? (
            <EmptyState
              title="No approved syllabus"
              description="Approve and publish an official syllabus before generating lessons."
            />
          ) : (
            <>
              <p className="text-xs text-slate-600">
                Active version: <strong>{syllabusQuery.data.version.version_code}</strong>
              </p>
              <label className="block text-sm font-medium text-slate-700">
                Syllabus topic
                <select
                  required
                  value={topicId}
                  onChange={(event) => {
                    setTopicId(event.target.value);
                    setTeacherId('');
                  }}
                  className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-2.5 text-sm"
                >
                  <option value="">Select an official topic</option>
                  {topics.map((topic) => (
                    <option key={topic.id} value={topic.id}>
                      {topic.subjectTitle} · {topic.title}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block text-sm font-medium text-slate-700">
                Fictional AI teacher
                <select
                  required
                  value={teacherId}
                  onChange={(event) => {
                    setTeacherId(event.target.value);
                  }}
                  disabled={!selectedTopic || teachersQuery.isPending}
                  className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-2.5 text-sm"
                >
                  <option value="">Choose a subject persona</option>
                  {teachers.map((teacher) => (
                    <option key={teacher.id} value={teacher.id}>
                      {teacher.name} · {teacher.teaching_depth}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block text-sm font-medium text-slate-700">
                Preferred presentation language
                <select
                  value={language}
                  onChange={(event) => {
                    setLanguage(event.target.value as 'en' | 'te' | 'both');
                  }}
                  className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-2.5 text-sm"
                >
                  <option value="both">English and Telugu (both equally detailed)</option>
                  <option value="en">English first, Telugu also generated</option>
                  <option value="te">Telugu first, English also generated</option>
                </select>
              </label>
              <fieldset className="space-y-2">
                <legend className="text-sm font-medium text-slate-700">Approved references</legend>
                <p className="text-xs leading-5 text-slate-500">
                  Source pages from the official notification are included automatically when
                  available. Select additional administrator-approved material.
                </p>
                {approvedReferences.length === 0 ? (
                  <p className="text-xs text-amber-800">
                    No supplementary approved references are available.
                  </p>
                ) : (
                  approvedReferences.map((reference: LessonReference) => (
                    <label
                      key={reference.id}
                      className="flex items-start gap-2 text-sm text-slate-700"
                    >
                      <input
                        type="checkbox"
                        checked={referenceIds.includes(reference.id)}
                        onChange={(event) => {
                          setReferenceIds((current) =>
                            event.target.checked
                              ? [...current, reference.id]
                              : current.filter((id) => id !== reference.id),
                          );
                        }}
                        className="mt-1"
                      />
                      <span>
                        {reference.title}
                        {reference.authors ? (
                          <span className="block text-xs text-slate-500">{reference.authors}</span>
                        ) : null}
                      </span>
                    </label>
                  ))
                )}
              </fieldset>
              <label className="block text-sm font-medium text-slate-700">
                Previous lesson context{' '}
                <span className="font-normal text-slate-500">(optional)</span>
                <textarea
                  value={previousContext}
                  onChange={(event) => {
                    setPreviousContext(event.target.value);
                  }}
                  maxLength={20_000}
                  rows={3}
                  className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
                  placeholder="Relevant context from a previously reviewed lesson"
                />
              </label>
              <button
                type="submit"
                disabled={
                  generateMutation.isPending ||
                  !selectedTopic ||
                  !teacherId ||
                  syllabusQuery.isPending
                }
                className="inline-flex items-center gap-2 rounded-md bg-brand-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-800 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <Sparkles className="h-4 w-4" aria-hidden="true" />
                {generateMutation.isPending ? 'Queueing generation…' : 'Generate English + Telugu'}
              </button>
            </>
          )}

          {jobId && jobQuery.data ? (
            <div className="border border-slate-200 bg-slate-50 p-3" aria-live="polite">
              <p className="flex items-center gap-2 text-sm font-semibold capitalize text-slate-800">
                {jobQuery.data.status === 'queued' || jobQuery.data.status === 'running' ? (
                  <Clock3 className="h-4 w-4 animate-pulse text-brand-700" aria-hidden="true" />
                ) : (
                  <Check className="h-4 w-4 text-emerald-700" aria-hidden="true" />
                )}
                Generation {jobQuery.data.status}
              </p>
              {jobQuery.data.error_message ? (
                <p className="mt-1 text-sm text-red-700">{jobQuery.data.error_message}</p>
              ) : null}
              <p className="mt-1 text-xs text-slate-600">
                {jobQuery.data.prompt_tokens + jobQuery.data.completion_tokens} tokens
                {jobQuery.data.estimated_cost_usd !== null
                  ? ` · estimated $${jobQuery.data.estimated_cost_usd.toFixed(5)}`
                  : ''}
                {jobQuery.data.cached ? ' · reused approved cache' : ''}
              </p>
            </div>
          ) : null}
        </form>

        <section className="space-y-4 border-y border-slate-200 bg-white px-4 py-5 sm:px-5">
          <div className="flex items-center gap-2">
            <FileText className="h-4 w-4 text-brand-700" aria-hidden="true" />
            <h2 className="text-base font-bold text-slate-900">Approved reference library</h2>
          </div>
          <div className="space-y-2">
            {(referencesQuery.data ?? []).map((reference) => (
              <div
                key={reference.id}
                className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 py-2"
              >
                <div>
                  <p className="text-sm font-medium text-slate-800">{reference.title}</p>
                  <p className="text-xs capitalize text-slate-500">
                    {reference.source_type.replaceAll('_', ' ')} ·{' '}
                    {reference.is_approved ? 'approved source' : 'awaiting approval'}
                  </p>
                </div>
                {isAdmin && !reference.is_approved ? (
                  <button
                    type="button"
                    onClick={() => {
                      approveReferenceMutation.mutate(reference.id);
                    }}
                    disabled={approveReferenceMutation.isPending}
                    className="rounded border border-emerald-300 px-3 py-1.5 text-xs font-semibold text-emerald-800 disabled:opacity-50"
                  >
                    Approve source
                  </button>
                ) : null}
              </div>
            ))}
            {referencesQuery.isError ? (
              <p className="text-sm text-red-700">{referencesQuery.error.message}</p>
            ) : null}
          </div>
          {isAdmin ? (
            <details className="border-t border-slate-200 pt-3">
              <summary className="cursor-pointer text-sm font-semibold text-brand-800">
                Add source material for approval
              </summary>
              <form onSubmit={submitReference} className="mt-3 space-y-3">
                <label className="block text-sm font-medium text-slate-700">
                  Source title
                  <input
                    required
                    value={referenceTitle}
                    onChange={(event) => {
                      setReferenceTitle(event.target.value);
                    }}
                    className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
                  />
                </label>
                <label className="block text-sm font-medium text-slate-700">
                  URL <span className="font-normal text-slate-500">(optional)</span>
                  <input
                    type="url"
                    value={referenceUrl}
                    onChange={(event) => {
                      setReferenceUrl(event.target.value);
                    }}
                    className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
                  />
                </label>
                <label className="block text-sm font-medium text-slate-700">
                  Source text or excerpt
                  <textarea
                    required
                    minLength={1}
                    maxLength={100_000}
                    rows={5}
                    value={referenceContent}
                    onChange={(event) => {
                      setReferenceContent(event.target.value);
                    }}
                    className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
                  />
                </label>
                <label className="block text-sm font-medium text-slate-700">
                  Page excerpts{' '}
                  <span className="font-normal text-slate-500">(optional JSON page: text map)</span>
                  <textarea
                    value={referencePages}
                    onChange={(event) => {
                      setReferencePages(event.target.value);
                    }}
                    rows={3}
                    className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
                    placeholder={'{"12":"Relevant source text on page 12"}'}
                  />
                </label>
                <button
                  type="submit"
                  disabled={createReferenceMutation.isPending}
                  className="rounded-md border border-slate-300 px-3 py-2 text-sm font-semibold text-slate-700 disabled:opacity-50"
                >
                  {createReferenceMutation.isPending ? 'Saving…' : 'Save as unapproved'}
                </button>
              </form>
            </details>
          ) : null}
        </section>
      </section>

      <section className="grid gap-6 xl:grid-cols-[300px_minmax(0,1fr)]">
        <aside className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold text-slate-900">Review queue</h2>
            <button
              type="button"
              onClick={() => void lessonsQuery.refetch()}
              aria-label="Refresh review queue"
              className="rounded p-1.5 text-slate-600 hover:bg-slate-100"
            >
              <RefreshCw className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
          {lessonsQuery.isPending ? <LoadingState label="Loading lesson versions…" /> : null}
          {lessonsQuery.isError ? (
            <ErrorState
              title="Could not load lesson versions"
              message={lessonsQuery.error.message}
              onRetry={() => void lessonsQuery.refetch()}
            />
          ) : null}
          <div className="space-y-2">
            {(lessonsQuery.data ?? []).map((item) => (
              <button
                type="button"
                key={item.id}
                onClick={() => {
                  setLessonId(item.id);
                  setJobId('');
                }}
                className={`block w-full border p-3 text-left ${
                  lessonId === item.id
                    ? 'border-brand-500 bg-brand-50'
                    : 'border-slate-200 bg-white hover:border-slate-400'
                }`}
              >
                <span className="block text-sm font-semibold text-slate-900">
                  {item.content.english.title}
                </span>
                <span className="mt-1 block text-xs capitalize text-slate-500">
                  v{item.version_number} · {statusLabel(item.status)}
                </span>
                <span className="mt-1 block text-xs text-slate-600">
                  Quality score {item.traceability.score}/100
                  {item.is_current ? ' · current' : ''}
                </span>
              </button>
            ))}
          </div>
        </aside>

        <section className="min-w-0 space-y-5">
          {!lesson ? (
            <div className="border-y border-slate-200 bg-white px-5 py-12 text-center">
              <BookOpenCheck className="mx-auto h-7 w-7 text-brand-700" aria-hidden="true" />
              <h2 className="mt-3 text-lg font-bold text-slate-900">Choose a lesson to review</h2>
              <p className="mt-1 text-sm text-slate-600">
                Compare both languages, verify traceability and sources, then approve before
                publishing.
              </p>
            </div>
          ) : lessonQuery.isPending && !jobQuery.data?.lesson ? (
            <LoadingState label="Loading selected lesson…" />
          ) : (
            <>
              <div className="flex flex-wrap items-start justify-between gap-4 border-y border-slate-200 bg-white px-4 py-4 sm:px-5">
                <div>
                  <p className="text-xs font-semibold uppercase tracking-wide text-brand-700">
                    {lesson.workflow_state.replaceAll('_', ' ').toLowerCase()} · Version {lesson.version_number}
                  </p>
                  <h2 className="mt-1 text-xl font-bold text-slate-900">
                    {lesson.content.english.title}
                  </h2>
                  <p className="mt-1 text-xs text-slate-600">
                    Model {lesson.model_name} · {lesson.prompt_tokens + lesson.completion_tokens}{' '}
                    tokens
                  </p>
                </div>
                <span
                  className={`rounded px-2.5 py-1 text-xs font-semibold ${
                    lesson.traceability.publishable
                      ? 'bg-emerald-50 text-emerald-800'
                      : 'bg-amber-50 text-amber-900'
                  }`}
                >
                  Quality {lesson.traceability.score}/100
                </span>
              </div>

              <div className="space-y-2 border border-slate-200 bg-white p-4">
                <h3 className="text-sm font-bold text-slate-900">Syllabus traceability</h3>
                <p className="text-xs text-slate-600">
                  Covered {lesson.traceability.covered_subtopic_ids.length} of{' '}
                  {lesson.traceability.required_subtopic_ids.length} official subtopics.
                </p>
                {lesson.traceability.missing_subtopic_ids.length > 0 ? (
                  <ul className="list-inside list-disc text-sm text-red-800">
                    {lesson.traceability.missing_subtopic_ids.map((id) => (
                      <li key={id}>
                        {selectedTopic?.subtopics.find((item) => item.id === id)?.title ?? id}
                      </li>
                    ))}
                  </ul>
                ) : null}
                {lesson.traceability.findings.length > 0 ? (
                  <ul className="space-y-1 text-sm text-amber-900">
                    {lesson.traceability.findings.map((item, index) => (
                      <li key={`${String(item.code)}-${String(index)}`}>
                        <strong>{String(item.code).replaceAll('_', ' ')}:</strong>{' '}
                        {String(item.message)}
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-sm text-emerald-800">Automated completeness checks passed.</p>
                )}
                <p className="text-xs leading-5 text-slate-500">
                  Automated checks do not establish factual truth; the reviewer must verify every
                  factual claim against the listed source pages.
                </p>
              </div>

              {draftContent ? (
                <div className="space-y-4">
                  <div className="grid gap-4 lg:grid-cols-2">
                    {(
                      [
                        ['en', 'English'],
                        ['te', 'తెలుగు'],
                      ] as const
                    ).map(([code, label]) => {
                      const part = languagePart(draftContent, code);
                      return (
                        <section
                          key={code}
                          className="min-w-0 space-y-3 border border-slate-200 bg-white p-4"
                          aria-label={`${label} lesson`}
                        >
                          <h3 className="flex items-center gap-2 text-sm font-bold text-slate-900">
                            <Languages className="h-4 w-4 text-brand-700" aria-hidden="true" />
                            {label}
                          </h3>
                          <label className="block text-xs font-semibold text-slate-700">
                            Lesson title
                            <input
                              value={part.title}
                              disabled={!canEdit}
                              onChange={(event) => {
                                updateLanguage(draftContent, code, (current) => ({
                                  ...current,
                                  title: event.target.value,
                                }));
                              }}
                              className="mt-1 block w-full rounded border border-slate-300 px-2.5 py-2 text-sm font-normal"
                            />
                          </label>
                          <label className="block text-xs font-semibold text-slate-700">
                            Summary
                            <textarea
                              rows={3}
                              value={part.summary}
                              disabled={!canEdit}
                              onChange={(event) => {
                                updateLanguage(draftContent, code, (current) => ({
                                  ...current,
                                  summary: event.target.value,
                                }));
                              }}
                              className="mt-1 block w-full rounded border border-slate-300 px-2.5 py-2 text-sm font-normal leading-6"
                            />
                          </label>
                          {part.sections.map((section) => (
                            <div
                              key={section.section_key}
                              className="border-t border-slate-100 pt-3"
                            >
                              <label className="block text-xs font-semibold capitalize text-slate-700">
                                {section.title || sectionLabel(section.section_key)}
                                <textarea
                                  rows={8}
                                  value={section.content}
                                  disabled={!canEdit}
                                  onChange={(event) => {
                                    updateSection(code, section.section_key, (current) => ({
                                      ...current,
                                      content: event.target.value,
                                    }));
                                  }}
                                  className="mt-1 block w-full rounded border border-slate-300 px-2.5 py-2 text-sm font-normal leading-6"
                                />
                              </label>
                              <p className="mt-1 text-xs text-slate-500">
                                Covers {section.covered_subtopic_ids.length} subtopic(s) ·{' '}
                                {section.citations.length} citation(s)
                              </p>
                              {section.citations.length > 0 ? (
                                <ul className="mt-1 space-y-1 text-xs text-slate-600">
                                  {section.citations.map((citation, index) => (
                                    <li key={`${citation.reference_id}-${String(index)}`}>
                                      {citationLabel(citation, lesson.source_catalog)}
                                    </li>
                                  ))}
                                </ul>
                              ) : null}
                            </div>
                          ))}
                          <details className="border-t border-slate-100 pt-3">
                            <summary className="cursor-pointer text-xs font-semibold text-slate-700">
                              Quiz questions and answer key ({part.quiz_questions.length})
                            </summary>
                            <div className="mt-3 space-y-3">
                              {part.quiz_questions.map((question, index) => (
                                <div
                                  key={`${String(index)}-${question.question}`}
                                  className="space-y-2 border-b border-slate-100 pb-3"
                                >
                                  <label className="block text-xs font-semibold text-slate-700">
                                    Question {String(index + 1)}
                                    <textarea
                                      rows={2}
                                      value={question.question}
                                      disabled={!canEdit}
                                      onChange={(event) => {
                                        updateQuestion(code, index, (current) => ({
                                          ...current,
                                          question: event.target.value,
                                        }));
                                      }}
                                      className="mt-1 block w-full rounded border border-slate-300 px-2 py-1.5 text-sm font-normal"
                                    />
                                  </label>
                                  {question.options.map((option, optionIndex) => (
                                    <label
                                      key={option.option_id}
                                      className="flex items-center gap-2 text-xs text-slate-600"
                                    >
                                      <span className="w-5">{option.option_id}</span>
                                      <input
                                        value={option.text}
                                        disabled={!canEdit}
                                        onChange={(event) => {
                                          updateQuestion(code, index, (current) => ({
                                            ...current,
                                            options: current.options.map((item, itemIndex) =>
                                              itemIndex === optionIndex
                                                ? { ...item, text: event.target.value }
                                                : item,
                                            ),
                                          }));
                                        }}
                                        className="min-w-0 flex-1 rounded border border-slate-300 px-2 py-1.5 text-sm"
                                      />
                                    </label>
                                  ))}
                                  <label className="block text-xs font-semibold text-slate-700">
                                    Correct option
                                    <select
                                      value={question.correct_option_id}
                                      disabled={!canEdit}
                                      onChange={(event) => {
                                        updateQuestion(code, index, (current) => ({
                                          ...current,
                                          correct_option_id: event.target.value as
                                            'A' | 'B' | 'C' | 'D',
                                        }));
                                      }}
                                      className="ml-2 rounded border border-slate-300 px-2 py-1.5 text-xs"
                                    >
                                      {question.options.map((option) => (
                                        <option key={option.option_id} value={option.option_id}>
                                          {option.option_id}
                                        </option>
                                      ))}
                                    </select>
                                  </label>
                                  <label className="block text-xs font-semibold text-slate-700">
                                    Answer explanation
                                    <textarea
                                      rows={3}
                                      value={question.explanation}
                                      disabled={!canEdit}
                                      onChange={(event) => {
                                        updateQuestion(code, index, (current) => ({
                                          ...current,
                                          explanation: event.target.value,
                                        }));
                                      }}
                                      className="mt-1 block w-full rounded border border-slate-300 px-2 py-1.5 text-sm font-normal leading-5"
                                    />
                                  </label>
                                  <p className="text-xs text-slate-500">
                                    {question.citations.length} approved citation(s)
                                  </p>
                                  {question.citations.length > 0 ? (
                                    <ul className="space-y-1 text-xs text-slate-600">
                                      {question.citations.map((citation, citationIndex) => (
                                        <li
                                          key={`${citation.reference_id}-${String(citationIndex)}`}
                                        >
                                          {citationLabel(citation, lesson.source_catalog)}
                                        </li>
                                      ))}
                                    </ul>
                                  ) : null}
                                </div>
                              ))}
                            </div>
                          </details>
                        </section>
                      );
                    })}
                  </div>

                  <section className="space-y-3 border border-slate-200 bg-white p-4">
                    <h3 className="text-sm font-bold text-slate-900">Sources and provenance</h3>
                    {lesson.source_catalog.map((source) => (
                      <div key={source.id} className="border-b border-slate-100 pb-2">
                        <p className="text-sm font-semibold text-slate-800">{source.title}</p>
                        <p className="text-xs capitalize text-slate-500">
                          {source.source_type.replaceAll('_', ' ')}
                          {source.url ? ` · ${source.url}` : ''}
                        </p>
                        {source.pages ? (
                          <p className="mt-1 text-xs text-slate-600">
                            Provided source pages:{' '}
                            {Object.keys(source.pages).join(', ') || 'not paginated'}
                          </p>
                        ) : null}
                      </div>
                    ))}
                  </section>

                  <label className="block border border-slate-200 bg-white p-4 text-sm font-semibold text-slate-700">
                    Reviewer note
                    <textarea
                      rows={2}
                      value={reviewNote}
                      onChange={(event) => {
                        setReviewNote(event.target.value);
                      }}
                      className="mt-1 block w-full rounded border border-slate-300 px-3 py-2 text-sm font-normal"
                      placeholder="Record corrections, verification notes, or rejection reason"
                    />
                  </label>

                  <div className="flex flex-wrap gap-2">
                    {canEdit ? (
                      <button
                        type="button"
                        onClick={() => {
                          saveMutation.mutate();
                        }}
                        disabled={!isDirty || isSaving}
                        className="rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 disabled:opacity-50"
                      >
                        {isSaving ? 'Saving edits…' : 'Save edits'}
                      </button>
                    ) : null}
                    {canEdit ? (
                      <button
                        type="button"
                        onClick={() => submitMutation.mutate()}
                        disabled={isDirty || isReviewing}
                        className="rounded-md bg-violet-700 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
                      >
                        {submitMutation.isPending ? 'Submitting…' : 'Submit for review'}
                      </button>
                    ) : null}
                    {workflowState === 'UNDER_REVIEW' && isAdmin ? (
                      <>
                        <button
                          type="button"
                          onClick={() => {
                            approveMutation.mutate();
                          }}
                          disabled={isDirty || !lesson.traceability.publishable || isReviewing}
                          className="rounded-md bg-emerald-700 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
                        >
                          Approve
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            rejectMutation.mutate();
                          }}
                          disabled={isDirty || isReviewing}
                          className="rounded-md border border-red-300 px-4 py-2 text-sm font-semibold text-red-800 disabled:opacity-50"
                        >
                          Reject
                        </button>
                      </>
                    ) : null}
                    {workflowState === 'APPROVED' && isAdmin ? (
                      <button
                        type="button"
                        onClick={() => {
                          publishMutation.mutate();
                        }}
                        disabled={isReviewing || !lesson.traceability.publishable}
                        className="rounded-md bg-brand-700 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
                      >
                        Publish approved version
                      </button>
                    ) : null}
                    {workflowState === 'PUBLISHED' && lesson.is_current ? (
                      <span className="inline-flex items-center gap-2 rounded bg-emerald-50 px-3 py-2 text-sm font-semibold text-emerald-800">
                        <Check className="h-4 w-4" aria-hidden="true" />
                        Published and current
                      </span>
                    ) : null}
                  </div>
                </div>
              ) : null}
            </>
          )}
        </section>
      </section>
    </div>
  );
}

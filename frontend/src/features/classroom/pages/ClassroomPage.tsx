import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import { useNavigate, useSearchParams } from 'react-router-dom';
import {
  Bookmark,
  Check,
  ChevronLeft,
  ChevronRight,
  Columns2,
  Download,
  Highlighter,
  LockKeyhole,
  Menu,
  Minus,
  Plus,
  Printer,
  StickyNote,
  Trash2,
  X,
} from 'lucide-react';
import { clsx } from 'clsx';
import { EmptyState, ErrorState, LoadingState } from '@/components/ui';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { notificationService } from '@/services';
import type { SyllabusTreeNode } from '@/types';
import { useAuthStore } from '@/stores/authStore';
import { offlineStore, withLocalNotes } from '@/pwa/offlineStore';
import { classroomService } from '../api/classroomService';
import { MarkdownContent } from '../components/MarkdownContent';
import { ClassroomQuizQuestionView, ClassroomQuizResultView } from '../components/ClassroomQuiz';
import {
  canConfirmCompletion,
  comparisonLanguages,
  countWords,
  getReadingPosition,
  getSectionScrollRatio,
  restoreSectionScrollTop,
  toggleSectionProgress,
} from '../utils';
import type {
  ClassroomLanguage,
  ClassroomProgress,
  ClassroomSchedule,
  ClassroomScheduleEntry,
} from '../types';

function formatDate(date: string): string {
  return new Intl.DateTimeFormat('en-IN', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  }).format(new Date(`${date}T00:00:00`));
}

function SyllabusTree({
  nodes,
  schedule,
  selectedEntryId,
  onSelect,
}: {
  nodes: SyllabusTreeNode[];
  schedule: { topic_id: string; id: string; is_locked: boolean; is_completed: boolean }[];
  selectedEntryId: string | null;
  onSelect: (id: string) => void;
}) {
  const [open, setOpen] = useState<Record<string, boolean>>({});

  const renderNode = (node: SyllabusTreeNode, depth = 0): ReactNode => {
    const scheduleEntry = schedule.find((entry) => entry.topic_id === node.id);
    const hasChildren = node.children.length > 0;
    const isOpen = open[node.id] ?? depth < 2;
    return (
      <li key={node.id}>
        <div
          className={clsx(
            'flex items-center gap-2 border-l px-2 py-1.5',
            depth > 0 && 'ml-3',
            scheduleEntry?.id === selectedEntryId
              ? 'border-brand-600 bg-brand-50 text-brand-900'
              : 'border-transparent text-slate-700',
          )}
        >
          {hasChildren && (
            <button
              type="button"
              aria-label={`${isOpen ? 'Collapse' : 'Expand'} ${node.title}`}
              aria-expanded={isOpen}
              onClick={() => {
                setOpen((value) => ({ ...value, [node.id]: !isOpen }));
              }}
              className="text-slate-400 hover:text-slate-700"
            >
              {isOpen ? '−' : '+'}
            </button>
          )}
          {scheduleEntry ? (
            <button
              type="button"
              disabled={scheduleEntry.is_locked}
              onClick={() => {
                onSelect(scheduleEntry.id);
              }}
              className="flex min-w-0 flex-1 items-center gap-2 text-left text-xs disabled:cursor-not-allowed disabled:text-slate-400"
            >
              {scheduleEntry.is_locked ? (
                <LockKeyhole className="h-3.5 w-3.5 shrink-0" />
              ) : scheduleEntry.is_completed ? (
                <Check className="h-3.5 w-3.5 shrink-0 text-emerald-700" />
              ) : (
                <span className="h-2 w-2 shrink-0 rounded-full border border-brand-500" />
              )}
              <span className="truncate">{node.title}</span>
            </button>
          ) : (
            <span className="truncate text-xs">{node.title}</span>
          )}
        </div>
        {hasChildren && isOpen && (
          <ul>{node.children.map((child) => renderNode(child, depth + 1))}</ul>
        )}
      </li>
    );
  };

  return <ul className="space-y-0.5">{nodes.map((node) => renderNode(node))}</ul>;
}

export function ClassroomPage() {
  useDocumentTitle('Classroom');
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const reduceMotion = useReducedMotion();
  const rawUserId = useAuthStore((state) => state.user?.id);
  const userId = rawUserId == null ? null : String(rawUserId);
  const [language, setLanguage] = useState<ClassroomLanguage>('en');
  const [compare, setCompare] = useState(false);
  const [leftOpen, setLeftOpen] = useState(false);
  const [rightOpen, setRightOpen] = useState(false);
  const [textScale, setTextScale] = useState(100);
  const [distractionFree, setDistractionFree] = useState(false);
  const [readingPosition, setReadingPosition] = useState(0);
  const [activeSectionKey, setActiveSectionKey] = useState<string | null>(null);
  const [quizUnlocked, setQuizUnlocked] = useState(false);
  const [answers, setAnswers] = useState<Record<string, 'A' | 'B' | 'C' | 'D'>>({});
  const [noteDrafts, setNoteDrafts] = useState<Record<string, string>>({});
  const [offlineSaved, setOfflineSaved] = useState(false);
  const [offlineSize, setOfflineSize] = useState(0);
  const [storageUsage, setStorageUsage] = useState(0);
  const [storageQuota, setStorageQuota] = useState<number | null>(null);
  const [offlineMessage, setOfflineMessage] = useState('');
  const readerRef = useRef<HTMLElement>(null);
  const pendingLanguageAnchorRef = useRef<{
    sectionKey: string;
    ratio: number;
    language: ClassroomLanguage;
  } | null>(null);

  const scheduleQuery = useQuery({
    queryKey: ['lessons', 'classroom', 'schedule'],
    queryFn: async (): Promise<ClassroomSchedule> => {
      try {
        return await classroomService.getSchedule();
      } catch (error) {
        if (!userId) throw error;
        const downloaded = await offlineStore.listLessons(userId);
        if (!downloaded.length) {
          throw new Error(
            'Class schedule is unavailable offline and no lessons have been downloaded.',
          );
        }
        const entriesById = new Map<string, ClassroomScheduleEntry>();
        for (const { lesson } of downloaded) {
          entriesById.set(lesson.schedule_entry_id, {
            id: lesson.schedule_entry_id,
            topic_id: lesson.topic.id,
            title: lesson.topic.title,
            subject_id: lesson.subject.id,
            subject_title: lesson.subject.title,
            scheduled_date: lesson.scheduled_date,
            duration_minutes: lesson.duration_minutes,
            is_locked: false,
            has_published_lesson: true,
            is_completed: lesson.is_completed,
            lesson_id: lesson.lesson.id,
          });
        }
        return {
          schedule_id: null,
          syllabus_version_id: downloaded[0]?.lesson.syllabus_version_id ?? null,
          entries: Array.from(entriesById.values()),
          is_offline_snapshot: true,
        };
      }
    },
  });
  const syllabusQuery = useQuery({
    queryKey: ['syllabus', 'active'],
    queryFn: notificationService.getActiveSyllabus,
  });

  const entries = scheduleQuery.data?.entries ?? [];
  const requestedEntryId = searchParams.get('entryId');
  const selectedEntry =
    entries.find((entry) => entry.id === requestedEntryId) ??
    entries.find((entry) => !entry.is_locked && entry.has_published_lesson) ??
    entries[0];
  const selectedEntryId = selectedEntry?.id ?? null;

  const lessonQuery = useQuery({
    queryKey: ['lessons', 'classroom', 'lesson', selectedEntryId, language],
    queryFn: async () => {
      if (!selectedEntryId) throw new Error('No classroom topic selected');
      try {
        return await classroomService.getLesson(selectedEntryId, language);
      } catch (error) {
        if (!userId) throw error;
        const downloaded = await offlineStore.getLesson(userId, selectedEntryId, language);
        if (!downloaded) {
          throw new Error('This lesson is not available offline. Connect to download it first.');
        }
        const notes = await offlineStore.getNotes(userId, downloaded.lesson.lesson.id);
        return withLocalNotes(downloaded.lesson, notes);
      }
    },
    enabled: Boolean(selectedEntryId && selectedEntry && !selectedEntry.is_locked),
  });

  const comparisonQuery = useQuery({
    queryKey: ['lessons', 'classroom', 'lesson', selectedEntryId, language === 'en' ? 'te' : 'en'],
    queryFn: () => {
      if (!selectedEntryId) throw new Error('No classroom topic selected');
      return classroomService.getLesson(selectedEntryId, language === 'en' ? 'te' : 'en');
    },
    enabled: Boolean(compare && selectedEntryId && selectedEntry && !selectedEntry.is_locked),
  });

  const quizQuery = useQuery({
    queryKey: ['lessons', 'classroom', 'quiz', selectedEntryId],
    queryFn: () => {
      if (!selectedEntryId) throw new Error('No classroom topic selected');
      return classroomService.getQuiz(selectedEntryId);
    },
    enabled: Boolean(quizUnlocked && selectedEntryId),
  });

  const [progress, setProgress] = useState<ClassroomProgress>({
    reviewed_section_keys: [],
    completed_section_keys: [],
    bookmarked: false,
    bookmarked_section_keys: [],
    important_section_keys: [],
    personal_notes: {},
  });

  useEffect(() => {
    if (lessonQuery.data) {
      setQuizUnlocked(lessonQuery.data.is_completed);
      setActiveSectionKey(
        (current) => current ?? lessonQuery.data.lesson.content.sections[0]?.section_key ?? null,
      );
      if (userId) {
        void offlineStore
          .getNotes(userId, lessonQuery.data.lesson.id)
          .then((notes) => {
            const next = withLocalNotes(lessonQuery.data, notes).progress;
            setProgress(next);
            setNoteDrafts(next.personal_notes);
          })
          .catch((error: unknown) => {
            setProgress(lessonQuery.data.progress);
            setNoteDrafts(lessonQuery.data.progress.personal_notes);
            setOfflineMessage(
              error instanceof Error
                ? `Offline notes unavailable: ${error.message}`
                : 'Offline notes unavailable.',
            );
          });
      } else {
        setProgress(lessonQuery.data.progress);
        setNoteDrafts(lessonQuery.data.progress.personal_notes);
      }
    }
  }, [lessonQuery.data, userId]);

  useEffect(() => {
    if (!userId || !selectedEntryId) {
      setOfflineSaved(false);
      setOfflineSize(0);
      return;
    }
    let active = true;
    void Promise.all([
      offlineStore.getLesson(userId, selectedEntryId, language),
      offlineStore.listLessons(userId),
      navigator.storage?.estimate?.() ?? Promise.resolve({ quota: undefined }),
    ]).then(([item, lessons, estimate]) => {
      if (!active) return;
      setOfflineSaved(Boolean(item));
      setOfflineSize(item ? new Blob([JSON.stringify(item.lesson)]).size : 0);
      setStorageUsage(
        lessons.reduce(
          (total, downloaded) => total + new Blob([JSON.stringify(downloaded.lesson)]).size,
          0,
        ),
      );
      setStorageQuota(estimate.quota ?? null);
    });
    return () => {
      active = false;
    };
  }, [userId, selectedEntryId, language, lessonQuery.data, offlineSaved]);

  const progressMutation = useMutation({
    mutationFn: (next: ClassroomProgress) => {
      if (!selectedEntryId) throw new Error('No classroom topic selected');
      return classroomService.saveProgress(selectedEntryId, next);
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['lessons', 'classroom', 'lesson'] });
    },
  });

  const completeMutation = useMutation({
    mutationFn: () => {
      if (!selectedEntryId) throw new Error('No classroom topic selected');
      return classroomService.completeLesson(selectedEntryId);
    },
    onSuccess: (result) => {
      if (result.quiz_unlocked) setQuizUnlocked(true);
      void queryClient.invalidateQueries({ queryKey: ['lessons', 'classroom'] });
    },
  });

  const quizMutation = useMutation({
    mutationFn: () => {
      if (!selectedEntryId) throw new Error('No classroom topic selected');
      return classroomService.submitQuiz(selectedEntryId, answers);
    },
  });

  useLayoutEffect(() => {
    const anchor = pendingLanguageAnchorRef.current;
    if (anchor?.language !== language || lessonQuery.data?.lesson.content.language !== language) {
      return;
    }

    const reader = readerRef.current;
    const section = reader?.querySelector<HTMLElement>(
      `[data-primary-section="${anchor.sectionKey}"]`,
    );
    if (!reader || !section) return;

    const readerTop = reader.getBoundingClientRect().top;
    const sectionTop = section.getBoundingClientRect().top - readerTop + reader.scrollTop;
    const restoredTop = restoreSectionScrollTop(
      sectionTop,
      section.getBoundingClientRect().height,
      anchor.ratio,
    );
    if (typeof reader.scrollTo === 'function') {
      reader.scrollTo({ top: restoredTop, behavior: 'auto' });
    } else {
      reader.scrollTop = restoredTop;
    }
    pendingLanguageAnchorRef.current = null;
  }, [language, lessonQuery.data]);

  const onReaderScroll = () => {
    const reader = readerRef.current;
    if (!reader) return;
    setReadingPosition(
      getReadingPosition(reader.scrollTop, reader.scrollHeight, reader.clientHeight),
    );
    const sections = Array.from(reader.querySelectorAll<HTMLElement>('[data-primary-section]'));
    const readerTop = reader.getBoundingClientRect().top;
    const current = sections.find((section) => {
      const top = section.getBoundingClientRect().top - readerTop + reader.scrollTop;
      return top + section.offsetHeight > reader.scrollTop + 120;
    });
    const sectionKey = current?.dataset.primarySection;
    if (sectionKey) setActiveSectionKey(sectionKey);
  };

  const updateProgress = (next: ClassroomProgress) => {
    setProgress(next);
    if (userId && lessonQuery.data) {
      void offlineStore
        .saveNotes(userId, lessonQuery.data.lesson.id, next.personal_notes)
        .catch((error: unknown) => {
          setOfflineMessage(
            error instanceof Error
              ? `Could not save notes offline: ${error.message}`
              : 'Could not save notes offline.',
          );
        });
      if (!navigator.onLine) {
        if (selectedEntryId) {
          void offlineStore
            .savePendingProgress(userId, selectedEntryId, next)
            .catch((error: unknown) => {
              setOfflineMessage(
                error instanceof Error
                  ? `Could not queue progress for sync: ${error.message}`
                  : 'Could not queue progress for sync.',
              );
            });
        }
        setOfflineMessage('Saved on this device; will sync when online.');
        return;
      }
    }
    progressMutation.mutate(next, {
      onError: () => {
        if (userId && selectedEntryId) {
          void offlineStore.savePendingProgress(userId, selectedEntryId, next);
          setOfflineMessage('Progress saved on this device and queued to sync.');
        }
      },
    });
  };

  const downloadLesson = async () => {
    if (!userId || !selectedEntryId || !lessonQuery.data) return;
    try {
      await offlineStore.saveLesson(userId, selectedEntryId, language, lessonQuery.data);
      await offlineStore.saveNotes(userId, lessonQuery.data.lesson.id, progress.personal_notes);
      const bytes = new Blob([JSON.stringify(lessonQuery.data)]).size;
      setOfflineSaved(true);
      setOfflineSize(bytes);
      setOfflineMessage('Lesson saved for offline reading on this account.');
    } catch (error) {
      setOfflineMessage(
        error instanceof Error
          ? `Could not save this lesson offline: ${error.message}`
          : 'Could not save this lesson offline.',
      );
    }
  };

  const removeDownloadedLesson = async () => {
    if (!userId || !selectedEntryId || !lessonQuery.data) return;
    try {
      await offlineStore.removeLesson(userId, selectedEntryId, language);
      setOfflineSaved(false);
      setOfflineSize(0);
      setOfflineMessage('Offline lesson copy removed.');
    } catch (error) {
      setOfflineMessage(
        error instanceof Error
          ? `Could not remove the offline copy: ${error.message}`
          : 'Could not remove the offline copy.',
      );
    }
  };

  const toggleArrayKey = (
    field:
      | 'reviewed_section_keys'
      | 'completed_section_keys'
      | 'bookmarked_section_keys'
      | 'important_section_keys',
    key: string,
  ) => {
    updateProgress(toggleSectionProgress(progress, field, key));
  };

  const saveNote = (sectionKey: string) => {
    const note = noteDrafts[sectionKey] ?? '';
    if (note === (progress.personal_notes[sectionKey] ?? '')) return;
    updateProgress({
      ...progress,
      personal_notes: { ...progress.personal_notes, [sectionKey]: note },
    });
  };

  const hasUnsavedNotes = Object.entries(noteDrafts).some(
    ([key, value]) => value !== (progress.personal_notes[key] ?? ''),
  );

  function selectEntry(id: string) {
    setSearchParams({ entryId: id });
    setLeftOpen(false);
    setActiveSectionKey(null);
  }

  function scrollToSection(sectionKey: string, behavior: ScrollBehavior = 'smooth') {
    const reader = readerRef.current;
    const element = reader?.querySelector<HTMLElement>(`[data-primary-section="${sectionKey}"]`);
    if (!reader || !element) return;
    const top =
      element.getBoundingClientRect().top - reader.getBoundingClientRect().top + reader.scrollTop;
    if (typeof reader.scrollTo === 'function') {
      reader.scrollTo({ top, behavior });
    } else {
      reader.scrollTop = top;
    }
  }

  function changeLanguage(nextLanguage: ClassroomLanguage) {
    if (nextLanguage === language) return;
    const reader = readerRef.current;
    const section = reader?.querySelector<HTMLElement>(
      `[data-primary-section="${activeSectionKey ?? ''}"]`,
    );
    if (reader && section && activeSectionKey) {
      const readerTop = reader.getBoundingClientRect().top;
      const sectionTop = section.getBoundingClientRect().top - readerTop + reader.scrollTop;
      pendingLanguageAnchorRef.current = {
        sectionKey: activeSectionKey,
        ratio: getSectionScrollRatio(
          reader.scrollTop,
          sectionTop,
          section.getBoundingClientRect().height,
        ),
        language: nextLanguage,
      };
    } else {
      pendingLanguageAnchorRef.current = null;
    }
    setLanguage(nextLanguage);
  }

  const selectedIndex = selectedEntry
    ? entries.findIndex((entry) => entry.id === selectedEntry.id)
    : -1;
  const previousEntry = entries
    .slice(0, selectedIndex)
    .reverse()
    .find((entry) => !entry.is_locked && entry.has_published_lesson);
  const nextEntry = entries
    .slice(selectedIndex + 1)
    .find((entry) => !entry.is_locked && entry.has_published_lesson);

  const requiredKeys = lessonQuery.data?.required_section_keys ?? [];
  const completionReady = canConfirmCompletion(
    progress,
    requiredKeys,
    progressMutation.isPending || progressMutation.isError,
    hasUnsavedNotes,
  );
  const sourceTitles = new Map(
    (lessonQuery.data?.lesson.source_catalog ?? []).map((source) => [source.id, source.title]),
  );
  const lessonWordCount = lessonQuery.data
    ? countWords(
        [
          lessonQuery.data.lesson.content.summary,
          ...lessonQuery.data.lesson.content.sections.flatMap((section) => [
            section.title,
            section.content,
          ]),
        ].join(' '),
      )
    : 0;
  const estimatedReadingMinutes = Math.ceil(lessonWordCount / 200);

  const leftRail = (
    <aside className="h-full overflow-y-auto border-r border-slate-200 bg-white p-3">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-xs font-bold uppercase tracking-[0.14em] text-slate-600">Syllabus</h2>
        <button
          type="button"
          className="lg:hidden"
          aria-label="Close syllabus"
          onClick={() => {
            setLeftOpen(false);
          }}
        >
          <X className="h-4 w-4" />
        </button>
      </div>
      {syllabusQuery.isPending ? (
        <p className="text-xs text-slate-500">Loading syllabus…</p>
      ) : syllabusQuery.isError ? (
        <button
          type="button"
          onClick={() => void syllabusQuery.refetch()}
          className="text-xs text-red-700"
        >
          Retry syllabus
        </button>
      ) : (
        <SyllabusTree
          nodes={syllabusQuery.data?.hierarchy ?? []}
          schedule={entries}
          selectedEntryId={selectedEntryId}
          onSelect={selectEntry}
        />
      )}
    </aside>
  );

  const rightRail = (
    <aside className="h-full overflow-y-auto border-l border-slate-200 bg-white p-4">
      <div className="mb-4 flex items-center justify-between">
        <h2 className="text-xs font-bold uppercase tracking-[0.14em] text-slate-600">
          Lesson tools
        </h2>
        <button
          type="button"
          className="lg:hidden"
          aria-label="Close lesson tools"
          onClick={() => {
            setRightOpen(false);
          }}
        >
          <X className="h-4 w-4" />
        </button>
      </div>
      {lessonQuery.data && (
        <>
          <div className="mb-4 border-b border-slate-200 pb-3">
            <button
              type="button"
              aria-pressed={progress.bookmarked}
              onClick={() => {
                updateProgress({ ...progress, bookmarked: !progress.bookmarked });
              }}
              className={clsx(
                'flex items-center gap-2 text-xs font-semibold',
                progress.bookmarked ? 'text-brand-800' : 'text-slate-600',
              )}
            >
              <Bookmark className="h-4 w-4" />
              {progress.bookmarked ? 'Lesson bookmarked' : 'Bookmark lesson'}
            </button>
          </div>
          <nav aria-label="Section navigation" className="space-y-1">
            {lessonQuery.data.lesson.content.sections.map((section) => (
              <button
                type="button"
                key={section.section_key}
                onClick={() => {
                  setActiveSectionKey(section.section_key);
                  scrollToSection(section.section_key);
                }}
                className={clsx(
                  'block w-full border-l-2 px-2 py-1.5 text-left text-xs hover:bg-slate-50',
                  activeSectionKey === section.section_key
                    ? 'border-brand-600 bg-brand-50 text-brand-800'
                    : 'border-transparent text-slate-600 hover:border-brand-500',
                )}
              >
                {section.title}
              </button>
            ))}
          </nav>
          {progress.important_section_keys.length > 0 && (
            <div className="mt-4 border-t border-slate-200 pt-3">
              <h3 className="mb-1 text-[11px] font-bold uppercase tracking-wide text-amber-800">
                Important sections
              </h3>
              {lessonQuery.data.lesson.content.sections
                .filter((section) => progress.important_section_keys.includes(section.section_key))
                .map((section) => (
                  <button
                    type="button"
                    key={section.section_key}
                    onClick={() => {
                      setActiveSectionKey(section.section_key);
                      scrollToSection(section.section_key);
                    }}
                    className="block w-full px-2 py-1 text-left text-xs text-amber-900 hover:bg-amber-50"
                  >
                    {section.title}
                  </button>
                ))}
            </div>
          )}
          {progress.bookmarked_section_keys.length > 0 && (
            <div className="mt-3 border-t border-slate-200 pt-3">
              <h3 className="mb-1 text-[11px] font-bold uppercase tracking-wide text-brand-800">
                Bookmarked sections
              </h3>
              {lessonQuery.data.lesson.content.sections
                .filter((section) => progress.bookmarked_section_keys.includes(section.section_key))
                .map((section) => (
                  <button
                    type="button"
                    key={section.section_key}
                    onClick={() => {
                      setActiveSectionKey(section.section_key);
                      scrollToSection(section.section_key);
                    }}
                    className="block w-full px-2 py-1 text-left text-xs text-brand-800 hover:bg-brand-50"
                  >
                    {section.title}
                  </button>
                ))}
            </div>
          )}
          <div className="mt-5 border-t border-slate-200 pt-4">
            <p className="text-xs font-semibold text-slate-700">Reading position</p>
            <div
              className="mt-2 h-1.5 overflow-hidden bg-slate-100"
              role="progressbar"
              aria-label="Reading position"
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={readingPosition}
            >
              <div
                className="h-full bg-brand-600 transition-[width]"
                style={{ width: `${String(readingPosition)}%` }}
              />
            </div>
            <p className="mt-1 text-[11px] text-slate-500">
              {readingPosition}% · Reading feedback, not learning evidence
            </p>
          </div>
          <div className="mt-4 flex items-center justify-between border-t border-slate-200 pt-4">
            <span className="text-xs text-slate-600">Estimated reading</span>
            <span className="text-xs font-bold text-slate-900">
              {String(lessonWordCount)} words
              {estimatedReadingMinutes > 0 && ` · ~${String(estimatedReadingMinutes)} min`}
            </span>
          </div>
        </>
      )}
    </aside>
  );

  if (scheduleQuery.isPending) return <LoadingState label="Loading your classroom…" />;
  if (scheduleQuery.isError)
    return (
      <ErrorState
        title="Could not load classroom"
        message={scheduleQuery.error.message}
        onRetry={() => void scheduleQuery.refetch()}
      />
    );
  if (!scheduleQuery.data?.schedule_id && !scheduleQuery.data?.is_offline_snapshot)
    return (
      <EmptyState
        title="No published study plan"
        description="Your classroom will open when the learning team publishes an active schedule."
      />
    );
  if (entries.length === 0)
    return (
      <EmptyState
        title="No scheduled topics"
        description="There are no published classroom topics in the current plan."
      />
    );
  if (selectedEntry?.is_locked) {
    return (
      <div className="mx-auto max-w-2xl space-y-4">
        <LockKeyhole className="mx-auto h-8 w-8 text-slate-400" />
        <EmptyState
          title="Topic locked"
          description="This lesson opens when the server unlocks it. Previous and next controls will stay within unlocked topics."
        />
        <div className="border border-slate-200 bg-white p-4">
          <h2 className="text-sm font-bold text-slate-900">Choose an available lesson</h2>
          <div className="mt-3 space-y-2">
            {entries
              .filter((entry) => !entry.is_locked && entry.has_published_lesson)
              .map((entry) => (
                <button
                  type="button"
                  key={entry.id}
                  onClick={() => {
                    selectEntry(entry.id);
                  }}
                  className="block w-full border border-slate-200 px-3 py-2 text-left text-sm text-slate-700 hover:border-brand-500 hover:bg-brand-50"
                >
                  {entry.title}{' '}
                  <span className="text-xs text-slate-500">
                    · {entry.subject_title ?? 'APPSC Group 2'}
                  </span>
                </button>
              ))}
            {entries.every((entry) => entry.is_locked || !entry.has_published_lesson) && (
              <p className="text-xs text-slate-500">No lessons are currently unlocked.</p>
            )}
          </div>
          <button
            type="button"
            onClick={() => {
              navigate('/student/calendar');
            }}
            className="mt-4 text-xs font-semibold text-brand-700"
          >
            Return to study calendar
          </button>
        </div>
      </div>
    );
  }
  if (selectedEntry && !selectedEntry.has_published_lesson) {
    return (
      <div className="space-y-4">
        <EmptyState
          title="Lesson pending"
          description="This scheduled topic is not published yet. Please return once the lesson is ready."
        />
        <button
          type="button"
          onClick={() => {
            navigate('/student/calendar');
          }}
          className="text-xs font-semibold text-brand-700"
        >
          Return to study calendar
        </button>
        {entries
          .filter((entry) => !entry.is_locked && entry.has_published_lesson)
          .map((entry) => (
            <button
              type="button"
              key={entry.id}
              onClick={() => {
                selectEntry(entry.id);
              }}
              className="ml-3 text-xs font-semibold text-slate-600 underline"
            >
              {entry.title}
            </button>
          ))}
      </div>
    );
  }

  return (
    <div
      className={clsx(
        'relative',
        distractionFree && 'fixed inset-0 z-40 overflow-y-auto bg-white px-4 py-6',
      )}
    >
      {!distractionFree && (
        <motion.header
          initial={reduceMotion ? false : { opacity: 0, y: 4 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: reduceMotion ? 0 : 0.18 }}
          className="classroom-accent relative mb-4 flex flex-wrap items-center justify-between gap-3 overflow-hidden"
        >
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.14em] text-brand-700">
              Student classroom
            </p>
            <h1 className="mt-1 text-2xl font-bold tracking-tight text-slate-950">
              {lessonQuery.data?.lesson.content.title ?? 'Loading lesson…'}
            </h1>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              aria-label="Open syllabus"
              onClick={() => {
                setLeftOpen(true);
              }}
              className="lg:hidden border border-slate-200 px-2 py-1.5 text-xs"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div
              className="flex border border-slate-200 p-0.5"
              role="group"
              aria-label="Lesson language"
            >
              {(['en', 'te'] as const).map((item) => (
                <button
                  type="button"
                  key={item}
                  aria-pressed={language === item}
                  onClick={() => {
                    changeLanguage(item);
                  }}
                  className={clsx(
                    'px-2.5 py-1 text-xs font-bold',
                    language === item ? 'bg-brand-700 text-white' : 'text-slate-600',
                  )}
                >
                  {item === 'en' ? 'English' : 'తెలుగు'}
                </button>
              ))}
            </div>
            <button
              type="button"
              aria-pressed={compare}
              onClick={() => {
                setCompare((value) => !value);
              }}
              className={clsx(
                'hidden border px-2.5 py-1.5 text-xs font-semibold sm:flex items-center gap-1.5',
                compare
                  ? 'border-brand-600 bg-brand-50 text-brand-800'
                  : 'border-slate-200 text-slate-600',
              )}
            >
              <Columns2 className="h-3.5 w-3.5" /> Compare
            </button>
            <button
              type="button"
              aria-label="Open lesson tools"
              onClick={() => {
                setRightOpen(true);
              }}
              className="lg:hidden border border-slate-200 px-2 py-1.5 text-xs"
            >
              Tools
            </button>
          </div>
        </motion.header>
      )}

      <div className="flex flex-col gap-2 border-y border-slate-200 py-2 sm:flex-row sm:items-center sm:justify-between">
        {distractionFree && (
          <button
            type="button"
            onClick={() => {
              setDistractionFree(false);
            }}
            className="text-xs font-semibold text-slate-600"
          >
            Exit distraction-free
          </button>
        )}
        {!distractionFree && (
          <span className="text-xs text-slate-500">
            {lessonQuery.data?.subject.title} ·{' '}
            {lessonQuery.data?.scheduled_date ? formatDate(lessonQuery.data.scheduled_date) : ''}
          </span>
        )}
        <div className="flex flex-wrap items-center justify-start gap-1.5 sm:ml-auto sm:justify-end">
          <button
            type="button"
            aria-label="Decrease text size"
            disabled={textScale <= 80}
            onClick={() => {
              setTextScale((value) => Math.max(80, value - 10));
            }}
            className="shrink-0 p-1.5 text-slate-600 disabled:opacity-40"
          >
            <Minus className="h-4 w-4" />
          </button>
          <span className="w-10 shrink-0 text-center text-[11px] text-slate-500">{textScale}%</span>
          <button
            type="button"
            aria-label="Increase text size"
            disabled={textScale >= 140}
            onClick={() => {
              setTextScale((value) => Math.min(140, value + 10));
            }}
            className="shrink-0 p-1.5 text-slate-600 disabled:opacity-40"
          >
            <Plus className="h-4 w-4" />
          </button>
          <button
            type="button"
            aria-pressed={distractionFree}
            onClick={() => {
              setDistractionFree((value) => !value);
            }}
            className="whitespace-nowrap px-2 py-1 text-xs text-slate-600"
          >
            Focus
          </button>
          <button
            type="button"
            onClick={() => {
              window.print();
            }}
            className="flex shrink-0 items-center gap-1 whitespace-nowrap px-2 py-1 text-xs text-slate-600"
          >
            <Printer className="h-3.5 w-3.5" /> Print / PDF
          </button>
          {lessonQuery.data && userId ? (
            offlineSaved ? (
              <button
                type="button"
                onClick={() => void removeDownloadedLesson()}
                className="flex min-h-9 shrink-0 items-center gap-1 whitespace-nowrap rounded border border-emerald-200 bg-emerald-50 px-2 py-1 text-xs font-semibold text-emerald-800"
                title={`Downloaded lesson · ${(offlineSize / 1024).toFixed(1)} KB`}
              >
                <Trash2 className="h-3.5 w-3.5" /> Offline saved · {(offlineSize / 1024).toFixed(1)}{' '}
                KB
              </button>
            ) : (
              <button
                type="button"
                onClick={() => void downloadLesson()}
                className="flex min-h-9 shrink-0 items-center gap-1 whitespace-nowrap rounded border border-slate-300 px-2 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                <Download className="h-3.5 w-3.5" /> Download lesson
              </button>
            )
          ) : null}
        </div>
      </div>
      {offlineMessage ? (
        <p role="status" className="text-xs text-slate-600">
          {offlineMessage}
        </p>
      ) : null}
      {userId ? (
        <p className="text-right text-[11px] text-slate-500">
          Offline downloads: {(storageUsage / (1024 * 1024)).toFixed(2)} MB
          {storageQuota ? ` of ${(storageQuota / (1024 * 1024)).toFixed(0)} MB available` : ''}
          {offlineSaved ? ` · current lesson ${(offlineSize / 1024).toFixed(1)} KB` : ''}
        </p>
      ) : null}

      {lessonQuery.isPending ? (
        <LoadingState label="Loading lesson…" />
      ) : lessonQuery.isError ? (
        <ErrorState
          title="Could not load lesson"
          message={lessonQuery.error.message}
          onRetry={() => void lessonQuery.refetch()}
        />
      ) : lessonQuery.data ? (
        <div
          className={clsx(
            'grid',
            distractionFree
              ? 'mx-auto max-w-4xl'
              : 'lg:grid-cols-[240px_minmax(0,1fr)_220px] xl:grid-cols-[260px_minmax(0,1fr)_240px]',
          )}
        >
          {!distractionFree && <div className="hidden lg:block">{leftRail}</div>}
          <main
            ref={readerRef}
            onScroll={onReaderScroll}
            className={clsx(
              'min-w-0 max-h-[calc(100dvh-14rem)] overflow-y-auto bg-white',
              distractionFree && 'max-h-[calc(100dvh-8rem)]',
            )}
          >
            <article
              style={{ fontSize: `${String(textScale)}%` }}
              className={clsx(
                'mx-auto max-w-[74ch] px-4 py-8 sm:px-8',
                language === 'te' && 'font-[Noto_Sans_Telugu,Nirmala_UI,Gautami,sans-serif]',
              )}
            >
              <div className="border-b border-slate-200 pb-5">
                <p className="text-xs font-semibold text-brand-700">
                  {lessonQuery.data.teacher
                    ? `With ${lessonQuery.data.teacher.name}`
                    : 'APPSC Group 2 lesson'}
                  {lessonQuery.data.teacher?.specialization
                    ? ` · ${lessonQuery.data.teacher.specialization}`
                    : ''}
                </p>
                <p className="mt-2 text-sm leading-7 text-slate-700">
                  {lessonQuery.data.lesson.content.summary}
                </p>
                <div className="mt-4 border-l-2 border-brand-200 bg-slate-50 px-3 py-2">
                  <p className="text-[11px] font-bold uppercase tracking-wide text-slate-500">
                    Official syllabus wording
                  </p>
                  <p className="mt-1 text-sm leading-6 text-slate-700">
                    {lessonQuery.data.topic.official_wording}
                  </p>
                  {lessonQuery.data.topic.source_pages.length > 0 && (
                    <p className="mt-1 text-xs text-slate-500">
                      Official notification · pp. {lessonQuery.data.topic.source_pages.join(', ')}
                    </p>
                  )}
                </div>
              </div>
              {compare ? (
                <div className="grid gap-6 py-6 xl:grid-cols-2">
                  {comparisonLanguages(language).map((item, index) => {
                    const content =
                      index === 0
                        ? lessonQuery.data.lesson.content
                        : comparisonQuery.data?.lesson.content;
                    return (
                      <div key={item}>
                        <h2 className="mb-4 text-sm font-bold uppercase tracking-wide text-slate-500">
                          {item === 'en' ? 'English' : 'తెలుగు'}
                        </h2>
                        {index === 1 && comparisonQuery.isError ? (
                          <div>
                            <p role="alert" className="text-xs text-red-700">
                              Could not load the comparison translation.
                            </p>
                            <button
                              type="button"
                              onClick={() => {
                                void comparisonQuery.refetch();
                              }}
                              className="mt-2 text-xs font-bold text-brand-700"
                            >
                              Retry
                            </button>
                          </div>
                        ) : content ? (
                          content.sections.map((section) => (
                            <section
                              key={section.section_key}
                              data-primary-section={index === 0 ? section.section_key : undefined}
                              className="mb-8 scroll-mt-6"
                            >
                              <h3 className="text-xl font-bold text-slate-900">{section.title}</h3>
                              <MarkdownContent content={section.content} />
                              {section.citations.length > 0 && (
                                <p className="mt-3 border-l-2 border-slate-300 pl-3 text-xs leading-5 text-slate-500">
                                  Sources:{' '}
                                  {section.citations
                                    .map((citation) => {
                                      const title = sourceTitles.get(citation.reference_id);
                                      const pages =
                                        citation.page_numbers.length > 0
                                          ? ` · pp. ${citation.page_numbers.join(', ')}`
                                          : '';
                                      return `${title ? `${title}: ` : ''}${citation.note}${pages}`;
                                    })
                                    .join('; ')}
                                </p>
                              )}
                            </section>
                          ))
                        ) : (
                          <p className="text-xs text-slate-500">
                            Loading {item === 'en' ? 'English' : 'Telugu'} version…
                          </p>
                        )}
                      </div>
                    );
                  })}
                </div>
              ) : (
                lessonQuery.data.lesson.content.sections.map((section) => {
                  const reviewed = progress.reviewed_section_keys.includes(section.section_key);
                  const completed = progress.completed_section_keys.includes(section.section_key);
                  const bookmarked = progress.bookmarked_section_keys.includes(section.section_key);
                  const important = progress.important_section_keys.includes(section.section_key);
                  return (
                    <section
                      id={`section-${section.section_key}`}
                      data-primary-section={section.section_key}
                      key={section.section_key}
                      className="border-b border-slate-100 py-8 scroll-mt-6"
                    >
                      <div className="flex items-start justify-between gap-3">
                        <h2 className="text-2xl font-bold tracking-tight text-slate-950">
                          {section.title}
                        </h2>
                        <div className="flex shrink-0 gap-1">
                          <button
                            type="button"
                            aria-label={`${bookmarked ? 'Remove' : 'Add'} bookmark for ${section.title}`}
                            aria-pressed={bookmarked}
                            onClick={() => {
                              toggleArrayKey('bookmarked_section_keys', section.section_key);
                            }}
                            className={clsx(
                              'p-2',
                              bookmarked ? 'text-brand-700' : 'text-slate-400',
                            )}
                          >
                            <Bookmark className="h-4 w-4" />
                          </button>
                          <button
                            type="button"
                            aria-label={`${important ? 'Remove' : 'Mark'} important: ${section.title}`}
                            aria-pressed={important}
                            onClick={() => {
                              toggleArrayKey('important_section_keys', section.section_key);
                            }}
                            className={clsx('p-2', important ? 'text-amber-700' : 'text-slate-400')}
                          >
                            <Highlighter className="h-4 w-4" />
                          </button>
                        </div>
                      </div>
                      <div className="mt-4">
                        <MarkdownContent content={section.content} />
                      </div>
                      {section.citations.length > 0 && (
                        <p className="mt-4 border-l-2 border-slate-300 pl-3 text-xs leading-5 text-slate-500">
                          Sources:{' '}
                          {section.citations
                            .map((citation) => {
                              const title = sourceTitles.get(citation.reference_id);
                              const pages =
                                citation.page_numbers.length > 0
                                  ? ` · pp. ${citation.page_numbers.join(', ')}`
                                  : '';
                              return `${title ? `${title}: ` : ''}${citation.note}${pages}`;
                            })
                            .join('; ')}
                        </p>
                      )}
                      <label className="mt-5 block">
                        <span className="mb-1 flex items-center gap-1 text-xs font-semibold text-slate-600">
                          <StickyNote className="h-3.5 w-3.5" /> Personal note
                        </span>
                        <textarea
                          value={noteDrafts[section.section_key] ?? ''}
                          onChange={(event) => {
                            setNoteDrafts((value) => ({
                              ...value,
                              [section.section_key]: event.target.value,
                            }));
                          }}
                          onBlur={() => {
                            saveNote(section.section_key);
                          }}
                          className="min-h-20 w-full border border-slate-200 px-3 py-2 text-sm outline-none focus:border-brand-600"
                          aria-label={`Personal note for ${section.title}`}
                        />
                      </label>
                      <div className="mt-4 flex flex-wrap gap-2">
                        <button
                          type="button"
                          aria-pressed={reviewed}
                          onClick={() => {
                            toggleArrayKey('reviewed_section_keys', section.section_key);
                          }}
                          disabled={progressMutation.isPending}
                          className={clsx(
                            'border px-3 py-2 text-xs font-semibold disabled:opacity-50',
                            reviewed
                              ? 'border-brand-600 bg-brand-50 text-brand-800'
                              : 'border-slate-200 text-slate-700',
                          )}
                        >
                          {reviewed ? 'Reviewed' : 'Mark reviewed'}
                        </button>
                        <button
                          type="button"
                          aria-pressed={completed}
                          onClick={() => {
                            toggleArrayKey('completed_section_keys', section.section_key);
                          }}
                          disabled={
                            !lessonQuery.data.required_section_keys.includes(section.section_key) ||
                            progressMutation.isPending
                          }
                          className={clsx(
                            'border px-3 py-2 text-xs font-semibold disabled:cursor-not-allowed disabled:opacity-40',
                            completed
                              ? 'border-emerald-700 bg-emerald-50 text-emerald-800'
                              : 'border-slate-200 text-slate-700',
                          )}
                        >
                          {completed ? 'Marked complete' : 'Mark section complete'}
                        </button>
                      </div>
                    </section>
                  );
                })
              )}

              <section className="py-8">
                <h2 className="text-lg font-bold text-slate-950">Learner declaration</h2>
                <p className="mt-2 text-sm leading-6 text-slate-600">
                  These controls are your own attestations, not proof of learning. Completion does
                  not use scroll position.
                </p>
                <button
                  type="button"
                  disabled={!completionReady || completeMutation.isPending}
                  onClick={() => {
                    completeMutation.mutate();
                  }}
                  className="mt-4 border border-brand-700 bg-brand-700 px-4 py-2.5 text-sm font-bold text-white disabled:border-slate-200 disabled:bg-slate-100 disabled:text-slate-400"
                >
                  {completeMutation.isPending ? 'Confirming…' : 'Confirm lesson completion'}
                </button>
                {completeMutation.isError && (
                  <p role="alert" className="mt-2 text-xs text-red-700">
                    {completeMutation.error.message}
                  </p>
                )}
                {progressMutation.isError && (
                  <div className="mt-2 text-xs text-red-700" role="alert">
                    Progress could not be saved: {progressMutation.error.message}
                    <button
                      type="button"
                      onClick={() => {
                        if (progressMutation.variables)
                          progressMutation.mutate(progressMutation.variables);
                      }}
                      className="ml-2 font-bold underline"
                    >
                      Retry
                    </button>
                  </div>
                )}
                {progressMutation.isPending && (
                  <p className="mt-2 text-xs text-slate-500" role="status">
                    Saving your progress…
                  </p>
                )}
                {hasUnsavedNotes && (
                  <p className="mt-2 text-xs text-amber-800">
                    Blur the note field to save it before confirming.
                  </p>
                )}
                {!completionReady &&
                  !hasUnsavedNotes &&
                  !progressMutation.isPending &&
                  !progressMutation.isError && (
                    <p className="mt-2 text-xs text-slate-500">
                      Review and complete every required section first.
                    </p>
                  )}
              </section>

              {quizUnlocked && (
                <section className="border-t-2 border-brand-100 py-8" aria-label="Gated quiz">
                  <h2 className="text-xl font-bold text-slate-950">Unlocked quiz</h2>
                  {quizQuery.isPending ? (
                    <p className="mt-3 text-sm text-slate-500">Loading quiz…</p>
                  ) : quizQuery.isError ? (
                    <div className="mt-3">
                      <p role="alert" className="text-sm text-red-700">
                        Quiz could not be loaded.
                      </p>
                      <button
                        type="button"
                        onClick={() => void quizQuery.refetch()}
                        className="mt-2 text-xs font-bold text-brand-700"
                      >
                        Retry
                      </button>
                    </div>
                  ) : (
                    quizQuery.data && (
                      <form
                        className="mt-5 space-y-5"
                        onSubmit={(event) => {
                          event.preventDefault();
                          quizMutation.mutate();
                        }}
                      >
                        {quizQuery.data.questions.map((question, index) => (
                          <ClassroomQuizQuestionView
                            key={question.id}
                            question={question}
                            index={index}
                            answer={answers[question.id]}
                            onAnswer={(optionId) => {
                              setAnswers((value) => ({ ...value, [question.id]: optionId }));
                            }}
                          />
                        ))}
                        <button
                          type="submit"
                          disabled={
                            Object.keys(answers).length !== quizQuery.data.questions.length ||
                            quizMutation.isPending
                          }
                          className="border border-brand-700 bg-brand-700 px-4 py-2 text-sm font-bold text-white disabled:opacity-40"
                        >
                          {quizMutation.isPending ? 'Submitting…' : 'Submit quiz'}
                        </button>
                        {quizMutation.isError && (
                          <p role="alert" className="text-sm text-red-700">
                            {quizMutation.error.message}
                          </p>
                        )}
                        {quizMutation.data && (
                          <ClassroomQuizResultView result={quizMutation.data} />
                        )}
                      </form>
                    )
                  )}
                </section>
              )}
            </article>
          </main>
          {!distractionFree && <div className="hidden lg:block">{rightRail}</div>}
        </div>
      ) : null}

      {!distractionFree && (
        <nav
          className="mt-4 flex justify-between border-t border-slate-200 pt-3"
          aria-label="Topic navigation"
        >
          <button
            type="button"
            disabled={!previousEntry}
            onClick={() => {
              if (previousEntry)
                navigate(`/student/classroom?entryId=${encodeURIComponent(previousEntry.id)}`);
            }}
            className="flex items-center gap-1 text-xs font-semibold text-slate-600 disabled:opacity-40"
          >
            <ChevronLeft className="h-4 w-4" /> Previous
          </button>
          <button
            type="button"
            disabled={!nextEntry}
            onClick={() => {
              if (nextEntry)
                navigate(`/student/classroom?entryId=${encodeURIComponent(nextEntry.id)}`);
            }}
            className="flex items-center gap-1 text-xs font-semibold text-slate-600 disabled:opacity-40"
          >
            Next <ChevronRight className="h-4 w-4" />
          </button>
        </nav>
      )}

      <AnimatePresence>
        {leftOpen && (
          <motion.div
            key="syllabus-drawer-backdrop"
            className="fixed inset-0 z-50 bg-slate-950/30 lg:hidden"
            initial={reduceMotion ? false : { opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: reduceMotion ? 0 : 0.18 }}
            onClick={() => {
              setLeftOpen(false);
            }}
          >
            <motion.div
              role="dialog"
              aria-modal="true"
              aria-label="Syllabus navigation"
              initial={reduceMotion ? false : { x: '-100%' }}
              animate={{ x: 0 }}
              exit={{ x: '-100%' }}
              transition={{ duration: reduceMotion ? 0 : 0.18, ease: 'easeOut' }}
              className="h-full w-[280px] bg-white"
              onClick={(event) => {
                event.stopPropagation();
              }}
            >
              {leftRail}
            </motion.div>
          </motion.div>
        )}
        {rightOpen && (
          <motion.div
            key="lesson-tools-drawer-backdrop"
            className="fixed inset-0 z-50 bg-slate-950/30 lg:hidden"
            initial={reduceMotion ? false : { opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: reduceMotion ? 0 : 0.18 }}
            onClick={() => {
              setRightOpen(false);
            }}
          >
            <motion.div
              role="dialog"
              aria-modal="true"
              aria-label="Lesson tools"
              initial={reduceMotion ? false : { x: '100%' }}
              animate={{ x: 0 }}
              exit={{ x: '100%' }}
              transition={{ duration: reduceMotion ? 0 : 0.18, ease: 'easeOut' }}
              className="ml-auto h-full w-[280px] bg-white"
              onClick={(event) => {
                event.stopPropagation();
              }}
            >
              {rightRail}
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>

      <style>{`
        .classroom-accent::after {
          content: "";
          position: absolute;
          z-index: 0;
          top: -3.5rem;
          right: 12%;
          width: 13rem;
          height: 8rem;
          pointer-events: none;
          background:
            radial-gradient(ellipse at 30% 45%, rgba(99, 102, 241, 0.10), transparent 68%),
            linear-gradient(135deg, transparent 46%, rgba(15, 23, 42, 0.025) 46%, rgba(15, 23, 42, 0.025) 48%, transparent 48%);
        }
        @media (prefers-reduced-motion: reduce) {
          *, *::before, *::after {
            scroll-behavior: auto !important;
            animation-duration: 0.01ms !important;
            animation-iteration-count: 1 !important;
            transition-duration: 0.01ms !important;
          }
        }
        @media print {
          button, nav, aside, .no-print { display: none !important; }
          body { background: white !important; }
          main { max-height: none !important; overflow: visible !important; }
        }
      `}</style>
    </div>
  );
}

import type { ClassroomLanguage, ClassroomProgress } from './types';

export function comparisonLanguages(
  language: ClassroomLanguage,
): [ClassroomLanguage, ClassroomLanguage] {
  return [language, language === 'en' ? 'te' : 'en'];
}

export function getReadingPosition(
  scrollTop: number,
  scrollHeight: number,
  clientHeight: number,
): number {
  const maximum = scrollHeight - clientHeight;
  return maximum > 0 ? Math.round((scrollTop / maximum) * 100) : 0;
}

export function getSectionScrollRatio(
  scrollTop: number,
  sectionTop: number,
  sectionHeight: number,
): number {
  if (sectionHeight <= 0) return 0;
  return Math.min(1, Math.max(0, (scrollTop - sectionTop) / sectionHeight));
}

export function restoreSectionScrollTop(
  sectionTop: number,
  sectionHeight: number,
  ratio: number,
): number {
  return sectionTop + Math.max(0, sectionHeight) * Math.min(1, Math.max(0, ratio));
}

export function countWords(text: string): number {
  return text.match(/[\p{L}\p{N}]+(?:['’][\p{L}\p{N}]+)*/gu)?.length ?? 0;
}

export function canCompleteLesson(
  progress: ClassroomProgress,
  requiredSectionKeys: string[],
): boolean {
  return requiredSectionKeys.every(
    (key) =>
      progress.reviewed_section_keys.includes(key) && progress.completed_section_keys.includes(key),
  );
}

export function canConfirmCompletion(
  progress: ClassroomProgress,
  requiredSectionKeys: string[],
  progressPending: boolean,
  notesUnsaved: boolean,
): boolean {
  return canCompleteLesson(progress, requiredSectionKeys) && !progressPending && !notesUnsaved;
}

export function isEntryAvailable(entry: {
  is_locked: boolean;
  has_published_lesson: boolean;
}): boolean {
  return !entry.is_locked && entry.has_published_lesson;
}

export function preserveActiveSection(
  current: string | null,
  sections: { section_key: string }[],
): string | null {
  if (current && sections.some((section) => section.section_key === current)) return current;
  return sections[0]?.section_key ?? null;
}

export function formatQuizScore(result: { score: number; total: number }): string {
  return `${String(result.score)} of ${String(result.total)}`;
}

export function toggleSectionProgress(
  progress: ClassroomProgress,
  field:
    | 'reviewed_section_keys'
    | 'completed_section_keys'
    | 'bookmarked_section_keys'
    | 'important_section_keys',
  key: string,
): ClassroomProgress {
  const keys = progress[field];
  const updatedKeys = keys.includes(key) ? keys.filter((item) => item !== key) : [...keys, key];
  if (field === 'reviewed_section_keys' && !updatedKeys.includes(key)) {
    return {
      ...progress,
      reviewed_section_keys: updatedKeys,
      completed_section_keys: progress.completed_section_keys.filter((item) => item !== key),
    };
  }
  if (field === 'completed_section_keys' && updatedKeys.includes(key)) {
    return {
      ...progress,
      completed_section_keys: updatedKeys,
      reviewed_section_keys: progress.reviewed_section_keys.includes(key)
        ? progress.reviewed_section_keys
        : [...progress.reviewed_section_keys, key],
    };
  }
  return { ...progress, [field]: updatedKeys };
}

import {
  QUESTION_TYPE_OPTIONS,
  type AdminQuestion,
  type AttemptQuestion,
  type OptionId,
  type QuestionType,
} from './types';
import type { LessonReference } from '@/features/lessons/types';

export type QuestionStatus = 'answered' | 'review' | 'unanswered' | 'answered-review';
export type MarkingRuleSelection = 'unset' | 'no_penalty' | 'penalty';

export function getQuestionStatus(
  question: Pick<AttemptQuestion, 'selected_option_id' | 'is_marked_for_review'>,
): QuestionStatus {
  if (question.selected_option_id && question.is_marked_for_review) return 'answered-review';
  if (question.is_marked_for_review) return 'review';
  if (question.selected_option_id) return 'answered';
  return 'unanswered';
}

export function formatRemainingTime(milliseconds: number): string {
  const totalSeconds = Math.max(0, Math.floor(milliseconds / 1000));
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;
  return [hours, minutes, seconds].map((part) => String(part).padStart(2, '0')).join(':');
}

export function getQuestionTypeLabel(questionType: string): string {
  return (
    QUESTION_TYPE_OPTIONS.find((option) => option.value === questionType)?.label ?? 'Other format'
  );
}

export function countQuestionsByConfiguredTypes(
  questionTypes: readonly QuestionType[],
  questions: readonly Pick<AdminQuestion, 'question_type'>[],
): number {
  return questions.filter((question) => questionTypes.includes(question.question_type)).length;
}

export function filterApprovedReferences(
  references: readonly LessonReference[],
): LessonReference[] {
  return references.filter((reference) => reference.is_approved);
}

export function isMarkingConfigurationComplete(
  marksPerQuestion: string,
  rule: MarkingRuleSelection,
  negativeNumerator: string,
  negativeDenominator: string,
): boolean {
  const marks = Number(marksPerQuestion);
  if (!marksPerQuestion.trim() || !Number.isFinite(marks) || marks <= 0 || marks > 100)
    return false;
  if (rule === 'no_penalty') return true;
  if (rule !== 'penalty' || !negativeNumerator.trim() || !negativeDenominator.trim()) return false;

  const numerator = Number(negativeNumerator);
  const denominator = Number(negativeDenominator);
  return (
    Number.isInteger(numerator) &&
    Number.isInteger(denominator) &&
    numerator > 0 &&
    numerator <= denominator &&
    denominator <= 100
  );
}

export function createRequestKey(prefix: string): string {
  const randomPart =
    typeof crypto !== 'undefined' && 'randomUUID' in crypto
      ? crypto.randomUUID()
      : `${String(Date.now())}-${Math.random().toString(36).slice(2)}`;
  return `${prefix}-${randomPart}`.slice(0, 80);
}

export function selectOption(
  questions: AttemptQuestion[],
  questionId: string,
  optionId: OptionId | null,
): AttemptQuestion[] {
  return questions.map((question) =>
    question.id === questionId ? { ...question, selected_option_id: optionId } : question,
  );
}

export function getCurrentQuestionVersions(questions: AdminQuestion[]): AdminQuestion[] {
  const latest = new Map<string, AdminQuestion>();
  for (const question of questions) {
    const current = latest.get(question.id);
    if (!current || question.version_number > current.version_number)
      latest.set(question.id, question);
  }
  return [...latest.values()];
}

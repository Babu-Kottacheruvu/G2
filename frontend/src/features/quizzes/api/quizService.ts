import { apiClient } from '@/services';
import type {
  AdminQuestion,
  Assessment,
  AssessmentCreatePayload,
  Attempt,
  AttemptSummary,
  QuestionDraft,
  QuestionType,
  StudentAnalytics,
  VerificationStatus,
} from '../types';

const QUESTION_BANK = '/admin/question-bank';
const ADMIN_ASSESSMENTS = '/admin/assessments';
const STUDENT_ASSESSMENTS = '/assessments';

export const quizService = {
  listQuestions: (
    filters: {
      verification_status?: VerificationStatus;
      syllabus_version_id?: string;
      limit?: number;
    } = {},
  ) =>
    apiClient.get<{ questions: AdminQuestion[] }>(`${QUESTION_BANK}/questions`, {
      params: filters,
    }),
  createQuestion: (question: QuestionDraft) =>
    apiClient.post<AdminQuestion>(`${QUESTION_BANK}/questions`, question),
  updateQuestion: (stableId: string, question: QuestionDraft) =>
    apiClient.put<AdminQuestion>(`${QUESTION_BANK}/questions/${encodeURIComponent(stableId)}`, {
      question,
      reviewer_note: null,
    }),
  generateQuestion: (payload: {
    syllabus_version_id: string;
    stage_node_id: string | null;
    paper_node_id: string | null;
    subject_node_id: string;
    unit_node_id: string;
    topic_node_id: string;
    question_type: QuestionType;
    difficulty: QuestionDraft['difficulty'];
    approved_reference_ids: string[];
  }) => apiClient.post<AdminQuestion>(`${QUESTION_BANK}/questions/generate`, payload),
  reviewQuestion: (stableId: string, verified: boolean, reviewer_note: string | null) =>
    apiClient.post<AdminQuestion>(
      `${QUESTION_BANK}/questions/${encodeURIComponent(stableId)}/review`,
      { verified, reviewer_note },
    ),
  listAdminAssessments: () => apiClient.get<{ assessments: Assessment[] }>(ADMIN_ASSESSMENTS),
  createAssessment: (payload: AssessmentCreatePayload) =>
    apiClient.post<Assessment>(ADMIN_ASSESSMENTS, payload),
  publishAssessment: (assessmentId: string) =>
    apiClient.post<Assessment>(`${ADMIN_ASSESSMENTS}/${encodeURIComponent(assessmentId)}/publish`),
  submitAdminAssessment: (assessmentId: string) =>
    apiClient.post<Assessment>(`${ADMIN_ASSESSMENTS}/${encodeURIComponent(assessmentId)}/submit`),
  reviewAssessment: (
    assessmentId: string,
    approved: boolean,
    reviewer_note: string | null,
  ) =>
    apiClient.post<Assessment>(
      `${ADMIN_ASSESSMENTS}/${encodeURIComponent(assessmentId)}/review`,
      { approved, reviewer_note },
    ),
  listAssessments: () => apiClient.get<{ assessments: Assessment[] }>(STUDENT_ASSESSMENTS),
  listTeacherAssessments: () =>
    apiClient.get<{ assessments: Assessment[] }>('/teacher/portal/assessments'),
  listTeacherQuestions: () =>
    apiClient.get<{ questions: AdminQuestion[] }>('/teacher/portal/questions'),
  createTeacherQuestion: (question: QuestionDraft) =>
    apiClient.post<AdminQuestion>('/teacher/portal/questions', question),
  createTeacherAssessment: (payload: AssessmentCreatePayload) =>
    apiClient.post<Assessment>('/teacher/portal/assessments', payload),
  submitTeacherAssessment: (assessmentId: string) =>
    apiClient.post<Assessment>(
      `/teacher/portal/assessments/${encodeURIComponent(assessmentId)}/submit`,
    ),
  startAttempt: (assessmentId: string, idempotencyKey: string) =>
    apiClient.post<Attempt>(`${STUDENT_ASSESSMENTS}/${encodeURIComponent(assessmentId)}/attempts`, {
      idempotency_key: idempotencyKey,
    }),
  listAttempts: () =>
    apiClient.get<{ attempts: AttemptSummary[] }>(`${STUDENT_ASSESSMENTS}/attempts`),
  getAttempt: (attemptId: string) =>
    apiClient.get<Attempt>(`${STUDENT_ASSESSMENTS}/attempts/${encodeURIComponent(attemptId)}`),
  saveAnswers: (
    attemptId: string,
    answers: {
      question_id: string;
      selected_option_id: 'A' | 'B' | 'C' | 'D' | null;
      is_marked_for_review: boolean;
    }[],
  ) =>
    apiClient.put<Attempt>(
      `${STUDENT_ASSESSMENTS}/attempts/${encodeURIComponent(attemptId)}/answers`,
      { answers },
    ),
  submitAttempt: (attemptId: string, submissionKey: string) =>
    apiClient.post<Attempt>(
      `${STUDENT_ASSESSMENTS}/attempts/${encodeURIComponent(attemptId)}/submit`,
      { submission_key: submissionKey },
    ),
  getAnalytics: () => apiClient.get<StudentAnalytics>(`${STUDENT_ASSESSMENTS}/analytics`),
};

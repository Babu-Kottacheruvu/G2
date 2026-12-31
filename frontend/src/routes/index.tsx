import { Route, Routes } from 'react-router-dom';
import { HomePage } from '@/app/pages/HomePage';
import { NotFoundPage } from '@/app/pages/NotFoundPage';
import { FeaturePlaceholder } from '@/components/ui';
import {
  ForgotPasswordPage,
  LoginPage,
  RegisterPage,
  ResetPasswordPage,
  UnauthorizedPage,
  VerifyEmailPage,
} from '@/features/auth';
import { StudentDashboardPage } from '@/features/dashboard/pages/StudentDashboardPage';
import { StudentRevisionPage } from '@/features/revision';
import { LessonStudioPage } from '@/features/lessons/pages/LessonStudioPage';
import { ActiveSyllabusPage, AdminSyllabusPage } from '@/features/syllabus';
import { AdminSchedulingPage, AdminTeachersPage, StudentCalendarPage } from '@/features/scheduling';
import { ClassroomPage } from '@/features/classroom';
import {
  AdminAssessmentsPage,
  AssessmentAttemptPage,
  QuestionBankPage,
  StudentAnalyticsPage,
  StudentAssessmentsPage,
} from '@/features/quizzes';
import { AdminLayout, StudentLayout, TeacherLayout } from '@/layouts';
import { ProtectedRoute } from './ProtectedRoute';
import { paths } from './paths';
import { AdminPortalDashboardPage } from '@/features/admin/pages/AdminPortalDashboardPage';
import { AdminUsersPage } from '@/features/admin/pages/AdminUsersPage';
import { AdminRolesPage } from '@/features/admin/pages/AdminRolesPage';
import { AdminAuditLogPage } from '@/features/admin/pages/AdminAuditLogPage';
import { AdminSettingsPage } from '@/features/admin/pages/AdminSettingsPage';
import { TeacherPortalDashboardPage } from '@/features/teachers/pages/TeacherPortalDashboardPage';
import { TeacherAssignmentsPage } from '@/features/teachers/pages/TeacherAssignmentsPage';
import { TeacherQuizzesPage } from '@/features/teachers/pages/TeacherQuizzesPage';
import { StudentCurrentAffairsPage } from '@/features/current-affairs/pages/StudentCurrentAffairsPage';
import { AdminCurrentAffairsPage } from '@/features/current-affairs/pages/AdminCurrentAffairsPage';
import { StudentDoubtAssistantPage } from '@/features/doubt-assistant/pages/StudentDoubtAssistantPage';

export function AppRoutes() {
  return (
    <Routes>
      <Route path={paths.home} element={<HomePage />} />
      <Route path={paths.login} element={<LoginPage />} />
      <Route path={paths.register} element={<RegisterPage />} />
      <Route path={paths.forgotPassword} element={<ForgotPasswordPage />} />
      <Route path={paths.resetPassword} element={<ResetPasswordPage />} />
      <Route path={paths.verifyEmail} element={<VerifyEmailPage />} />
      <Route path={paths.unauthorized} element={<UnauthorizedPage />} />

      <Route element={<ProtectedRoute requiredRole="student" />}>
        <Route element={<StudentLayout />}>
          <Route path={paths.student.dashboard} element={<StudentDashboardPage />} />
          <Route path={paths.student.calendar} element={<StudentCalendarPage />} />
          <Route path={paths.student.syllabus} element={<ActiveSyllabusPage />} />
          <Route
            path={paths.student.subjects}
            element={
              <FeaturePlaceholder
                title="Subjects"
                description="Subject catalog and weightage."
                phase="Phase 2"
              />
            }
          />
          <Route path={paths.student.classroom} element={<ClassroomPage />} />
          <Route path={paths.student.quizzes} element={<StudentAssessmentsPage />} />
          <Route path={paths.student.examinations} element={<StudentAssessmentsPage />} />
          <Route path={paths.student.assessmentAttempt} element={<AssessmentAttemptPage />} />
          <Route path={paths.student.analytics} element={<StudentAnalyticsPage />} />
          <Route path={paths.student.revision} element={<StudentRevisionPage />} />
          <Route path={paths.student.currentAffairs} element={<StudentCurrentAffairsPage />} />
          <Route path={paths.student.doubtAssistant} element={<StudentDoubtAssistantPage />} />
        </Route>
      </Route>

      <Route element={<ProtectedRoute requiredRole="teacher" />}>
        <Route element={<TeacherLayout />}>
          <Route path={paths.teacher.dashboard} element={<TeacherPortalDashboardPage />} />
          <Route path={paths.teacher.assignments} element={<TeacherAssignmentsPage />} />
          <Route
            path={paths.teacher.classroom}
            element={
              <FeaturePlaceholder
                title="Classroom"
                description="Manage your class sessions."
                phase="Phase 2"
              />
            }
          />
          <Route path={paths.teacher.lessons} element={<LessonStudioPage />} />
          <Route path={paths.teacher.quizzes} element={<TeacherQuizzesPage />} />
          <Route
            path={paths.teacher.analytics}
            element={
              <FeaturePlaceholder
                title="Analytics"
                description="Cohort performance insights."
                phase="Phase 2"
              />
            }
          />
        </Route>
      </Route>

      <Route element={<ProtectedRoute requiredRole="admin" />}>
        <Route element={<AdminLayout />}>
          <Route path={paths.admin.dashboard} element={<AdminPortalDashboardPage />} />
          <Route path={paths.admin.users} element={<AdminUsersPage />} />
          <Route path={paths.admin.roles} element={<AdminRolesPage />} />
          <Route path={paths.admin.syllabus} element={<AdminSyllabusPage />} />
          <Route path={paths.admin.currentAffairs} element={<AdminCurrentAffairsPage />} />
          <Route path={paths.admin.teachers} element={<AdminTeachersPage />} />
          <Route path={paths.admin.scheduling} element={<AdminSchedulingPage />} />
          <Route path={paths.admin.lessons} element={<LessonStudioPage />} />
          <Route path={paths.admin.questionBank} element={<QuestionBankPage />} />
          <Route path={paths.admin.assessments} element={<AdminAssessmentsPage />} />
          <Route
            path={paths.admin.analytics}
            element={
              <FeaturePlaceholder
                title="Platform analytics"
                description="Platform-wide metrics."
                phase="Phase 2"
              />
            }
          />
          <Route path={paths.admin.audit} element={<AdminAuditLogPage />} />
          <Route path={paths.admin.settings} element={<AdminSettingsPage />} />
        </Route>
      </Route>

      <Route path={paths.notFound} element={<NotFoundPage />} />
    </Routes>
  );
}

import { Route, Routes } from 'react-router-dom';
import { HomePage } from '@/app/pages/HomePage';
import { NotFoundPage } from '@/app/pages/NotFoundPage';
import { FeaturePlaceholder } from '@/components/ui';
import { LoginPage, UnauthorizedPage } from '@/features/auth';
import { DashboardPage } from '@/features/dashboard';
import { AdminLayout, StudentLayout, TeacherLayout } from '@/layouts';
import { ProtectedRoute } from './ProtectedRoute';
import { paths } from './paths';

export function AppRoutes() {
  return (
    <Routes>
      <Route path={paths.home} element={<HomePage />} />
      <Route path={paths.login} element={<LoginPage />} />
      <Route path={paths.unauthorized} element={<UnauthorizedPage />} />

      <Route element={<ProtectedRoute requiredRole="student" />}>
        <Route element={<StudentLayout />}>
          <Route path={paths.student.dashboard} element={<DashboardPage role="student" />} />
          <Route
            path={paths.student.syllabus}
            element={
              <FeaturePlaceholder
                title="Syllabus"
                description="APPSC Group 2 syllabus explorer."
                phase="Phase 2"
              />
            }
          />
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
          <Route
            path={paths.student.classroom}
            element={
              <FeaturePlaceholder
                title="Classroom"
                description="Live and recorded classes."
                phase="Phase 2"
              />
            }
          />
          <Route
            path={paths.student.quizzes}
            element={
              <FeaturePlaceholder
                title="Quizzes"
                description="Practice quizzes with AI explanations."
                phase="Phase 2"
              />
            }
          />
          <Route
            path={paths.student.examinations}
            element={
              <FeaturePlaceholder
                title="Examinations"
                description="Timed mock examinations."
                phase="Phase 2"
              />
            }
          />
          <Route
            path={paths.student.analytics}
            element={
              <FeaturePlaceholder
                title="Analytics"
                description="Performance and progress insights."
                phase="Phase 2"
              />
            }
          />
          <Route
            path={paths.student.revision}
            element={
              <FeaturePlaceholder
                title="Revision"
                description="Spaced-repetition revision plans."
                phase="Phase 2"
              />
            }
          />
          <Route
            path={paths.student.currentAffairs}
            element={
              <FeaturePlaceholder
                title="Current Affairs"
                description="Andhra Pradesh and national current affairs."
                phase="Phase 2"
              />
            }
          />
        </Route>
      </Route>

      <Route element={<ProtectedRoute requiredRole="teacher" />}>
        <Route element={<TeacherLayout />}>
          <Route path={paths.teacher.dashboard} element={<DashboardPage role="teacher" />} />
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
          <Route
            path={paths.teacher.lessons}
            element={
              <FeaturePlaceholder
                title="Lessons"
                description="Create and publish lesson material."
                phase="Phase 2"
              />
            }
          />
          <Route
            path={paths.teacher.quizzes}
            element={
              <FeaturePlaceholder
                title="Quizzes"
                description="Author and publish practice quizzes."
                phase="Phase 2"
              />
            }
          />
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
          <Route path={paths.admin.dashboard} element={<DashboardPage role="admin" />} />
          <Route
            path={paths.admin.users}
            element={
              <FeaturePlaceholder
                title="Users"
                description="User directory and role management."
                phase="Phase 2"
              />
            }
          />
          <Route
            path={paths.admin.syllabus}
            element={
              <FeaturePlaceholder
                title="Syllabus management"
                description="Curriculum administration."
                phase="Phase 2"
              />
            }
          />
          <Route
            path={paths.admin.teachers}
            element={
              <FeaturePlaceholder
                title="Teachers"
                description="Faculty management."
                phase="Phase 2"
              />
            }
          />
          <Route
            path={paths.admin.scheduling}
            element={
              <FeaturePlaceholder
                title="Scheduling"
                description="Class timetables and slots."
                phase="Phase 2"
              />
            }
          />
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
          <Route
            path={paths.admin.settings}
            element={
              <FeaturePlaceholder
                title="Settings"
                description="Platform configuration."
                phase="Phase 2"
              />
            }
          />
        </Route>
      </Route>

      <Route path={paths.notFound} element={<NotFoundPage />} />
    </Routes>
  );
}

import { Outlet } from 'react-router-dom';
import { paths } from '@/routes/paths';
import { AppShell, type NavItem } from './AppShell';

const studentNav: readonly NavItem[] = [
  { label: 'Dashboard', to: paths.student.dashboard },
  { label: 'Calendar', to: paths.student.calendar },
  { label: 'Syllabus', to: paths.student.syllabus },
  { label: 'Subjects', to: paths.student.subjects },
  { label: 'Classroom', to: paths.student.classroom },
  { label: 'Quizzes', to: paths.student.quizzes },
  { label: 'Examinations', to: paths.student.examinations },
  { label: 'Analytics', to: paths.student.analytics },
  { label: 'Revision', to: paths.student.revision },
  { label: 'Current Affairs', to: paths.student.currentAffairs },
  { label: 'Doubt Assistant', to: paths.student.doubtAssistant },
];

export function StudentLayout() {
  return (
    <AppShell navItems={studentNav} roleLabel="Student">
      <Outlet />
    </AppShell>
  );
}

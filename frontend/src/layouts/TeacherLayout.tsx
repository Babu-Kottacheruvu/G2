import { Outlet } from 'react-router-dom';
import { paths } from '@/routes/paths';
import { AppShell, type NavItem } from './AppShell';

const teacherNav: readonly NavItem[] = [
  { label: 'Dashboard', to: paths.teacher.dashboard },
  { label: 'Assigned work', to: paths.teacher.assignments },
  { label: 'Classroom', to: paths.teacher.classroom },
  { label: 'Lessons', to: paths.teacher.lessons },
  { label: 'Quizzes', to: paths.teacher.quizzes },
  { label: 'Analytics', to: paths.teacher.analytics },
];

export function TeacherLayout() {
  return (
    <AppShell navItems={teacherNav} roleLabel="Teacher">
      <Outlet />
    </AppShell>
  );
}

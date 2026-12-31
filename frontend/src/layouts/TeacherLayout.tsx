import { Outlet } from 'react-router-dom';
import {
  BarChart3,
  BookOpen,
  ClipboardList,
  GraduationCap,
  School,
} from 'lucide-react';
import { paths } from '@/routes/paths';
import { AppShell, type NavItem } from './AppShell';

const teacherNav: readonly NavItem[] = [
  { label: 'Dashboard', to: paths.teacher.dashboard, icon: GraduationCap },
  { label: 'Assigned work', to: paths.teacher.assignments, icon: ClipboardList },
  { label: 'Classroom', to: paths.teacher.classroom, icon: School },
  { label: 'Lessons', to: paths.teacher.lessons, icon: BookOpen },
  { label: 'Quizzes', to: paths.teacher.quizzes, icon: ClipboardList },
  { label: 'Analytics', to: paths.teacher.analytics, icon: BarChart3 },
];

export function TeacherLayout() {
  return (
    <AppShell navItems={teacherNav} roleLabel="Teacher">
      <Outlet />
    </AppShell>
  );
}

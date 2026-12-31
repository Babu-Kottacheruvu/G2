import { Outlet } from 'react-router-dom';
import {
  BarChart3,
  BookOpen,
  CalendarDays,
  ClipboardCheck,
  GraduationCap,
  Layers3,
  MessageCircleQuestion,
  Newspaper,
  RotateCcw,
  School,
  Target,
} from 'lucide-react';
import { paths } from '@/routes/paths';
import { AppShell, type NavItem } from './AppShell';

const studentNav: readonly NavItem[] = [
  { label: 'Dashboard', to: paths.student.dashboard, icon: Target },
  { label: 'Calendar', to: paths.student.calendar, icon: CalendarDays },
  { label: 'Syllabus', to: paths.student.syllabus, icon: BookOpen },
  { label: 'Subjects', to: paths.student.subjects, icon: Layers3 },
  { label: 'Classroom', to: paths.student.classroom, icon: School },
  { label: 'Quizzes', to: paths.student.quizzes, icon: ClipboardCheck },
  { label: 'Examinations', to: paths.student.examinations, icon: GraduationCap },
  { label: 'Analytics', to: paths.student.analytics, icon: BarChart3 },
  { label: 'Revision', to: paths.student.revision, icon: RotateCcw },
  { label: 'Current Affairs', to: paths.student.currentAffairs, icon: Newspaper },
  { label: 'Doubt Assistant', to: paths.student.doubtAssistant, icon: MessageCircleQuestion },
];

export function StudentLayout() {
  return (
    <AppShell navItems={studentNav} roleLabel="Student">
      <Outlet />
    </AppShell>
  );
}

import { Outlet } from 'react-router-dom';
import {
  Activity,
  BarChart3,
  BookOpen,
  CalendarClock,
  ClipboardCheck,
  FileQuestion,
  GraduationCap,
  Newspaper,
  ScrollText,
  Settings,
  ShieldCheck,
  Users,
} from 'lucide-react';
import { paths } from '@/routes/paths';
import { AppShell, type NavItem } from './AppShell';

const adminNav: readonly NavItem[] = [
  { label: 'Dashboard', to: paths.admin.dashboard, icon: Activity },
  { label: 'Users', to: paths.admin.users, icon: Users },
  { label: 'Roles', to: paths.admin.roles, icon: ShieldCheck },
  { label: 'Syllabus', to: paths.admin.syllabus, icon: BookOpen },
  { label: 'Current affairs', to: paths.admin.currentAffairs, icon: Newspaper },
  { label: 'Teachers', to: paths.admin.teachers, icon: GraduationCap },
  { label: 'Scheduling', to: paths.admin.scheduling, icon: CalendarClock },
  { label: 'Lessons', to: paths.admin.lessons, icon: BookOpen },
  { label: 'Question bank', to: paths.admin.questionBank, icon: FileQuestion },
  { label: 'Assessments', to: paths.admin.assessments, icon: ClipboardCheck },
  { label: 'Analytics', to: paths.admin.analytics, icon: BarChart3 },
  { label: 'Audit log', to: paths.admin.audit, icon: ScrollText },
  { label: 'Settings', to: paths.admin.settings, icon: Settings },
];

export function AdminLayout() {
  return (
    <AppShell navItems={adminNav} roleLabel="Administrator">
      <Outlet />
    </AppShell>
  );
}

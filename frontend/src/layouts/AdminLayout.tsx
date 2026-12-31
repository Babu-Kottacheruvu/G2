import { Outlet } from 'react-router-dom';
import { paths } from '@/routes/paths';
import { AppShell, type NavItem } from './AppShell';

const adminNav: readonly NavItem[] = [
  { label: 'Dashboard', to: paths.admin.dashboard },
  { label: 'Users', to: paths.admin.users },
  { label: 'Roles', to: paths.admin.roles },
  { label: 'Syllabus', to: paths.admin.syllabus },
  { label: 'Current affairs', to: paths.admin.currentAffairs },
  { label: 'Teachers', to: paths.admin.teachers },
  { label: 'Scheduling', to: paths.admin.scheduling },
  { label: 'Lessons', to: paths.admin.lessons },
  { label: 'Question bank', to: paths.admin.questionBank },
  { label: 'Assessments', to: paths.admin.assessments },
  { label: 'Analytics', to: paths.admin.analytics },
  { label: 'Audit log', to: paths.admin.audit },
  { label: 'Settings', to: paths.admin.settings },
];

export function AdminLayout() {
  return (
    <AppShell navItems={adminNav} roleLabel="Administrator">
      <Outlet />
    </AppShell>
  );
}

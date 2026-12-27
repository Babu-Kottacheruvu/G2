import { useMemo, useState, type ReactNode } from 'react';
import { NavLink, useNavigate } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import { GraduationCap, LogOut, Menu, X } from 'lucide-react';
import { clsx } from 'clsx';
import { useAuthStore } from '@/stores/authStore';
import { authService } from '@/features/auth/api/authService';
import { supabaseAuth } from '@/features/auth/api/supabaseAuth';
import { paths } from '@/routes/paths';
import { isSupabaseConfigured } from '@/lib/env';

export interface NavItem {
  label: string;
  to: string;
}

interface AppShellProps {
  navItems: readonly NavItem[];
  roleLabel: string;
  children: ReactNode;
}

export function AppShell({ navItems, roleLabel, children }: AppShellProps) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const clearSession = useAuthStore((state) => state.clearSession);
  const user = useAuthStore((state) => state.user);
  const navigate = useNavigate();

  const handleSignOut = async () => {
    setSigningOut(true);
    try {
      if (isSupabaseConfigured) {
        // Best-effort backend acknowledgement; Supabase signOut revokes the real session.
        await authService.logout().catch(() => undefined);
        await supabaseAuth.signOut();
      }
    } catch {
      // Local sign-out still proceeds.
    } finally {
      clearSession();
      setSigningOut(false);
      navigate(paths.login, { replace: true });
    }
  };

  const sidebarContent = (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-2.5 border-b border-slate-200 px-5 py-4">
        <div className="rounded-lg bg-brand-600 p-2 text-white">
          <GraduationCap className="h-5 w-5" aria-hidden="true" />
        </div>
        <div>
          <p className="text-sm font-bold text-slate-900">Group2 Academy AI</p>
          <p className="text-[11px] font-medium uppercase tracking-wide text-brand-600">
            {roleLabel}
          </p>
        </div>
      </div>

      <nav
        aria-label={`${roleLabel} navigation`}
        className="flex-1 space-y-1 overflow-y-auto px-3 py-4"
      >
        {navItems.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            onClick={() => {
              setMobileOpen(false);
            }}
            className={({ isActive }) =>
              clsx(
                'block rounded-lg px-3 py-2 text-sm font-medium transition',
                isActive
                  ? 'bg-brand-50 text-brand-700'
                  : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900',
              )
            }
          >
            {item.label}
          </NavLink>
        ))}
      </nav>

      <div className="border-t border-slate-200 p-4">
        <p className="truncate text-xs font-medium text-slate-700">
          {user?.email ?? 'Authenticated user'}
        </p>
        <p className="truncate text-[11px] text-slate-500">{user?.role ?? ''}</p>
        <button
          type="button"
          onClick={() => void handleSignOut()}
          disabled={signingOut}
          className="mt-2 inline-flex items-center gap-1.5 text-xs font-medium text-slate-500 hover:text-red-600 disabled:opacity-60"
        >
          <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
          {signingOut ? 'Signing out...' : 'Sign out'}
        </button>
      </div>
    </div>
  );

  const mainLabel = useMemo(() => `${roleLabel} workspace`, [roleLabel]);

  return (
    <div className="min-h-screen bg-slate-50">
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 border-r border-slate-200 bg-white lg:block">
        {sidebarContent}
      </aside>

      <AnimatePresence>
        {mobileOpen ? (
          <>
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="fixed inset-0 z-40 bg-slate-900/40 lg:hidden"
              onClick={() => {
                setMobileOpen(false);
              }}
            />
            <motion.aside
              initial={{ x: '-100%' }}
              animate={{ x: 0 }}
              exit={{ x: '-100%' }}
              transition={{ type: 'tween', duration: 0.2 }}
              className="fixed inset-y-0 left-0 z-50 w-64 bg-white shadow-xl lg:hidden"
            >
              <button
                type="button"
                aria-label="Close navigation"
                onClick={() => {
                  setMobileOpen(false);
                }}
                className="absolute right-3 top-4 rounded-md p-1 text-slate-500 hover:bg-slate-100"
              >
                <X className="h-5 w-5" />
              </button>
              {sidebarContent}
            </motion.aside>
          </>
        ) : null}
      </AnimatePresence>

      <div className="lg:pl-64">
        <header className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b border-slate-200 bg-white/90 px-4 backdrop-blur sm:px-6">
          <button
            type="button"
            aria-label="Open navigation"
            aria-expanded={mobileOpen}
            onClick={() => {
              setMobileOpen(true);
            }}
            className="rounded-md p-1.5 text-slate-600 hover:bg-slate-100 lg:hidden"
          >
            <Menu className="h-5 w-5" />
          </button>
          <span className="text-sm font-semibold text-slate-800">{mainLabel}</span>
        </header>
        <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">{children}</main>
      </div>
    </div>
  );
}

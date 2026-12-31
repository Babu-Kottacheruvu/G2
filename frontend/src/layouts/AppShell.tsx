import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { Link, NavLink, useLocation, useNavigate } from 'react-router-dom';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import {
  GraduationCap,
  LogOut,
  Menu,
  UserRound,
  X,
  type LucideIcon,
} from 'lucide-react';
import { clsx } from 'clsx';
import { useAuthStore } from '@/stores/authStore';
import { authService } from '@/features/auth/api/authService';
import { supabaseAuth } from '@/features/auth/api/supabaseAuth';
import { paths } from '@/routes/paths';
import { isSupabaseConfigured } from '@/lib/env';

export interface NavItem {
  label: string;
  to: string;
  icon?: LucideIcon;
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
  const location = useLocation();
  const reduceMotion = useReducedMotion();
  const drawerRef = useRef<HTMLElement>(null);
  const openButtonRef = useRef<HTMLButtonElement>(null);

  const activeItem = useMemo(
    () =>
      navItems.find(
        (item) =>
          location.pathname === item.to ||
          (item.to !== '/' && location.pathname.startsWith(`${item.to}/`)),
      ),
    [location.pathname, navItems],
  );

  useEffect(() => {
    if (!mobileOpen) return undefined;
    const drawer = drawerRef.current;
    const focusable = () =>
      Array.from(
        drawer?.querySelectorAll<HTMLElement>(
          'a[href], button:not([disabled]), [tabindex]:not([tabindex="-1"])',
        ) ?? [],
      );
    focusable()[0]?.focus();

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        setMobileOpen(false);
        openButtonRef.current?.focus();
        return;
      }
      if (event.key !== 'Tab') return;
      const items = focusable();
      const first = items[0];
      const last = items[items.length - 1];
      if (!first || !last) return;
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };

    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('keydown', onKeyDown);
    };
  }, [mobileOpen]);

  const handleSignOut = async () => {
    setSigningOut(true);
    try {
      if (isSupabaseConfigured) {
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

  const closeMobileNav = () => {
    setMobileOpen(false);
    openButtonRef.current?.focus();
  };

  const sidebarContent = (mobile = false) => (
    <div className="flex h-full flex-col">
      <div className="flex min-h-[5.25rem] items-center justify-between border-b border-white/10 px-5">
        <Link
          to={paths.home}
          onClick={mobile ? closeMobileNav : undefined}
          className="group flex min-w-0 items-center gap-3 rounded-lg"
          aria-label="Group2 Academy AI home"
        >
          <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl border border-violet-300/30 bg-violet-400/15 text-violet-100 shadow-[inset_0_1px_0_rgba(255,255,255,.12)]">
            <GraduationCap className="h-5 w-5" aria-hidden="true" />
          </span>
          <span className="min-w-0">
            <span className="block truncate text-[13px] font-bold tracking-[-0.02em] text-white">
              Group2 Academy AI
            </span>
            <span className="mt-0.5 block text-[10px] font-semibold uppercase tracking-[0.18em] text-slate-400">
              APPSC · Learning portal
            </span>
          </span>
        </Link>
        {mobile ? (
          <button
            type="button"
            aria-label="Close navigation"
            onClick={closeMobileNav}
            className="grid h-10 w-10 shrink-0 place-items-center rounded-xl text-slate-300 transition hover:bg-white/10 hover:text-white"
          >
            <X className="h-5 w-5" aria-hidden="true" />
          </button>
        ) : null}
      </div>

      <div className="px-5 pb-2 pt-5">
        <span className="inline-flex items-center gap-2 rounded-full border border-violet-300/25 bg-violet-300/10 px-2.5 py-1 text-[10px] font-bold uppercase tracking-[0.14em] text-violet-200">
          <span className="h-1.5 w-1.5 rounded-full bg-violet-300 shadow-[0_0_0_3px_rgba(167,139,250,.12)]" />
          {roleLabel} workspace
        </span>
      </div>

      <nav
        id={mobile ? 'mobile-primary-navigation' : undefined}
        aria-label={`${roleLabel} navigation`}
        className="min-h-0 flex-1 space-y-1 overflow-y-auto px-3 py-3"
      >
        <p className="px-3 pb-2 text-[10px] font-bold uppercase tracking-[0.17em] text-slate-500">
          Workspace
        </p>
        {navItems.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              onClick={mobile ? closeMobileNav : undefined}
              className={({ isActive }) =>
                clsx(
                  'group relative flex min-h-11 items-center gap-3 rounded-xl px-3 text-[13px] font-medium transition-colors',
                  'focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-violet-300',
                  isActive
                    ? 'bg-violet-400/15 text-white shadow-[inset_0_0_0_1px_rgba(180,167,255,.13)]'
                    : 'text-slate-300 hover:bg-white/[0.06] hover:text-white',
                )
              }
            >
              {({ isActive }) => (
                <>
                  {isActive ? (
                    <span
                      aria-hidden="true"
                      className="absolute inset-y-2 left-0 w-0.5 rounded-full bg-violet-300"
                    />
                  ) : null}
                  {Icon ? (
                    <Icon
                      className={clsx(
                        'h-[17px] w-[17px] shrink-0',
                        isActive ? 'text-violet-200' : 'text-slate-400 group-hover:text-slate-200',
                      )}
                      strokeWidth={1.8}
                      aria-hidden="true"
                    />
                  ) : null}
                  <span className="min-w-0 flex-1 truncate">{item.label}</span>
                  {isActive ? (
                    <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-violet-200" />
                  ) : null}
                </>
              )}
            </NavLink>
          );
        })}
      </nav>

      <div className="border-t border-white/10 p-4">
        <div className="flex min-w-0 items-center gap-3 rounded-xl bg-white/[0.045] p-3">
          <span className="grid h-9 w-9 shrink-0 place-items-center rounded-lg border border-white/10 bg-white/[0.07] text-xs font-bold uppercase text-slate-200">
            {(user?.email?.[0] ?? roleLabel[0] ?? 'A').toUpperCase()}
          </span>
          <div className="min-w-0 flex-1">
            <p className="truncate text-xs font-semibold text-slate-100">
              {user?.email ?? 'Authenticated user'}
            </p>
            <p className="mt-0.5 truncate text-[10px] capitalize text-slate-400">
              {user?.role ?? roleLabel}
            </p>
          </div>
          <UserRound className="h-4 w-4 shrink-0 text-slate-500" aria-hidden="true" />
        </div>
        <button
          type="button"
          onClick={() => void handleSignOut()}
          disabled={signingOut}
          className="mt-2 inline-flex min-h-10 w-full items-center gap-2 rounded-lg px-3 text-xs font-semibold text-slate-300 transition hover:bg-rose-400/10 hover:text-rose-200 focus-visible:outline focus-visible:outline-2 focus-visible:outline-violet-300 disabled:opacity-60"
        >
          <LogOut className="h-4 w-4" aria-hidden="true" />
          {signingOut ? 'Signing out…' : 'Sign out'}
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-paper text-ink">
      <a
        href="#main-content"
        className="sr-only z-[60] rounded-md bg-white px-4 py-2 font-semibold text-navy-950 focus:not-sr-only focus:fixed focus:left-4 focus:top-4"
      >
        Skip to content
      </a>
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-[17rem] border-r border-white/10 bg-navy-950 lg:block">
        {sidebarContent()}
      </aside>

      <AnimatePresence>
        {mobileOpen ? (
          <>
            <motion.button
              type="button"
              aria-label="Close navigation"
              initial={reduceMotion ? false : { opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: reduceMotion ? 0 : 0.16 }}
              className="fixed inset-0 z-40 cursor-default bg-navy-950/60 lg:hidden"
              onClick={closeMobileNav}
            />
            <motion.aside
              ref={drawerRef}
              role="dialog"
              aria-modal="true"
              aria-label={`${roleLabel} navigation`}
              initial={reduceMotion ? false : { x: '-100%' }}
              animate={{ x: 0 }}
              exit={{ x: '-100%' }}
              transition={{ type: 'tween', duration: reduceMotion ? 0 : 0.18 }}
              className="fixed inset-y-0 left-0 z-50 w-[min(20rem,88vw)] bg-navy-950 shadow-[24px_0_60px_-28px_rgba(0,0,0,.8)] lg:hidden"
            >
              {sidebarContent(true)}
            </motion.aside>
          </>
        ) : null}
      </AnimatePresence>

      <div className="lg:pl-[17rem]">
        <header className="sticky top-0 z-20 flex min-h-16 items-center gap-3 border-b border-slate-200/90 bg-white/95 px-4 shadow-[0_1px_2px_rgba(16,24,40,.025)] backdrop-blur-sm sm:px-7">
          <button
            ref={openButtonRef}
            type="button"
            aria-label="Open navigation"
            aria-controls="mobile-primary-navigation"
            aria-expanded={mobileOpen}
            onClick={() => {
              setMobileOpen(true);
            }}
            className="grid h-10 w-10 shrink-0 place-items-center rounded-xl border border-slate-200 bg-white text-slate-700 transition hover:border-violet-300 hover:text-violet-800 lg:hidden"
          >
            <Menu className="h-5 w-5" aria-hidden="true" />
          </button>
          <div className="min-w-0 flex-1">
            <p className="truncate text-[10px] font-bold uppercase tracking-[0.15em] text-violet-800">
              {roleLabel} portal
            </p>
            <p className="truncate text-sm font-semibold text-slate-900">
              {activeItem?.label ?? `${roleLabel} workspace`}
            </p>
          </div>
          <div className="hidden items-center gap-2 border-l border-slate-200 pl-4 sm:flex">
            <span className="h-2 w-2 rounded-full bg-emerald-500" aria-hidden="true" />
            <span className="max-w-52 truncate text-xs font-medium text-slate-600">
              {user?.email ?? 'Signed in'}
            </span>
          </div>
        </header>
        <main
          id="main-content"
          className="mx-auto w-full max-w-[1600px] px-4 py-6 sm:px-7 sm:py-8 xl:px-10"
        >
          {children}
        </main>
      </div>
    </div>
  );
}

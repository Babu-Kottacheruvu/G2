import { useEffect, useRef, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { useQueryClient } from '@tanstack/react-query';
import { useRegisterSW } from 'virtual:pwa-register/react';
import { RefreshCw, Wifi, WifiOff } from 'lucide-react';
import { useAuthStore } from '@/stores/authStore';
import { quizService } from '@/features/quizzes/api/quizService';
import { classroomService } from '@/features/classroom/api/classroomService';
import { offlineStore } from './offlineStore';

export function PwaStatus() {
  const location = useLocation();
  const queryClient = useQueryClient();
  const rawUserId = useAuthStore((state) => state.user?.id);
  const userId = rawUserId == null ? null : String(rawUserId);
  const [online, setOnline] = useState(navigator.onLine);
  const [pendingCount, setPendingCount] = useState(0);
  const [syncMessage, setSyncMessage] = useState('');
  const [syncing, setSyncing] = useState(false);
  const [retryToken, setRetryToken] = useState(0);
  const syncLock = useRef(false);
  const {
    needRefresh: [needRefresh],
    updateServiceWorker,
  } = useRegisterSW({
    immediate: true,
    onRegisteredSW: (_url, registration) => {
      if (registration) {
        window.setInterval(
          () => {
            void registration.update();
          },
          60 * 60 * 1000,
        );
      }
    },
  });
  const assessmentActive =
    location.pathname.startsWith('/student/examinations/') &&
    location.pathname !== '/student/examinations/attempts';

  useEffect(() => {
    const handleOnline = () => {
      setOnline(true);
    };
    const handleOffline = () => {
      setOnline(false);
    };
    window.addEventListener('online', handleOnline);
    window.addEventListener('offline', handleOffline);
    return () => {
      window.removeEventListener('online', handleOnline);
      window.removeEventListener('offline', handleOffline);
    };
  }, []);

  useEffect(() => {
    if (!userId) {
      setPendingCount(0);
      return;
    }
    let active = true;
    const refresh = () => {
      void Promise.all([
        offlineStore.listPendingAttempts(userId),
        offlineStore.listPendingProgress(userId),
      ]).then(([attempts, progress]) => {
        if (active) {
          setPendingCount(
            attempts.filter((item) =>
              ['draft', 'pending', 'syncing', 'failed'].includes(item.state),
            ).length + progress.length,
          );
        }
      });
    };
    refresh();
    const interval = window.setInterval(refresh, 5000);
    return () => {
      active = false;
      window.clearInterval(interval);
    };
  }, [userId]);

  useEffect(() => {
    if (!online || !userId) return;
    let cancelled = false;
    const sync = async () => {
      if (syncLock.current) return;
      syncLock.current = true;
      try {
        const attempts = await offlineStore.listPendingAttempts(userId);
        const pending = attempts.filter((item) =>
          ['draft', 'pending', 'failed', 'syncing'].includes(item.state),
        );
        const progressUpdates = await offlineStore.listPendingProgress(userId);
        if (!pending.length && !progressUpdates.length) return;
        setSyncing(true);
        for (const update of progressUpdates) {
          if (cancelled) break;
          try {
            await classroomService.saveProgress(update.entryId, update.progress);
            await offlineStore.removePendingProgress(userId, update.entryId);
          } catch {
            // Keep the latest student progress locally and retry on the next online event.
          }
        }
        for (const item of pending) {
          if (cancelled) break;
          try {
            await offlineStore.updateAttemptState(item, 'syncing');
            const current = await quizService.getAttempt(item.attemptId);
            if (item.state === 'draft') {
              if (current.status === 'in_progress') {
                await quizService.saveAnswers(item.attemptId, item.answers);
                await offlineStore.updateAttemptState(item, 'saved');
              } else {
                await offlineStore.updateAttemptState(item, 'confirmed');
              }
              continue;
            }
            if (current.status === 'submitted' || current.status === 'expired') {
              await offlineStore.updateAttemptState(item, 'confirmed');
              continue;
            }
            await quizService.saveAnswers(item.attemptId, item.answers);
            await quizService.submitAttempt(item.attemptId, item.submissionKey);
            await offlineStore.updateAttemptState(item, 'confirmed');
          } catch (error) {
            await offlineStore.updateAttemptState(
              item,
              item.state === 'draft' ? 'draft' : 'failed',
              error instanceof Error ? error.message : 'Synchronization failed',
            );
          }
        }
        if (!cancelled) {
          setSyncMessage(
            'Pending assessment synchronization finished. Check each attempt for server confirmation.',
          );
          const [remaining, remainingProgress] = await Promise.all([
            offlineStore.listPendingAttempts(userId),
            offlineStore.listPendingProgress(userId),
          ]);
          setPendingCount(
            remaining.filter((item) =>
              ['draft', 'pending', 'syncing', 'failed'].includes(item.state),
            ).length + remainingProgress.length,
          );
          await queryClient.invalidateQueries({ queryKey: ['quizzes', 'attempt'] });
          await queryClient.invalidateQueries({ queryKey: ['quizzes', 'attempts'] });
        }
      } catch {
        if (!cancelled)
          setSyncMessage('Offline changes could not sync. Retry when connectivity is stable.');
      } finally {
        syncLock.current = false;
        if (!cancelled) setSyncing(false);
      }
    };
    void sync();
    return () => {
      cancelled = true;
    };
  }, [online, userId, retryToken, queryClient]);

  return (
    <div className="sticky top-0 z-[60]">
      {!online ? (
        <div
          className="flex items-center justify-center gap-2 bg-amber-100 px-3 py-1.5 text-xs font-semibold text-amber-950"
          role="status"
        >
          <WifiOff className="h-3.5 w-3.5" /> Offline · cached lessons and notes only; server
          actions will wait for reconnection.
        </div>
      ) : pendingCount > 0 || syncing ? (
        <div
          className="flex items-center justify-center gap-2 bg-sky-50 px-3 py-1.5 text-xs font-semibold text-sky-900"
          role="status"
        >
          <Wifi className="h-3.5 w-3.5" />
          {syncing
            ? 'Syncing pending assessment…'
            : `${String(pendingCount)} pending assessment${pendingCount === 1 ? '' : 's'} awaiting server sync`}
          {syncMessage ? <span className="sr-only">{syncMessage}</span> : null}
          {!syncing && online ? (
            <button
              type="button"
              onClick={() => {
                setRetryToken((value) => value + 1);
              }}
              className="underline underline-offset-2"
            >
              Retry sync
            </button>
          ) : null}
        </div>
      ) : null}
      {needRefresh ? (
        <div
          className="flex flex-wrap items-center justify-center gap-3 bg-violet-900 px-3 py-2 text-sm text-white"
          role="alert"
        >
          <span>
            A new version is ready.
            {assessmentActive ? ' Finish the active assessment before updating.' : ''}
          </span>
          <button
            type="button"
            disabled={assessmentActive}
            onClick={() => {
              void updateServiceWorker(true);
            }}
            className="inline-flex min-h-9 items-center gap-2 rounded-md bg-white px-3 font-semibold text-violet-900 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Update now
          </button>
        </div>
      ) : null}
    </div>
  );
}

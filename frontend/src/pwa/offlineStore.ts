import type { Attempt, AttemptQuestion } from '@/features/quizzes/types';
import type { ClassroomLesson, ClassroomProgress } from '@/features/classroom/types';
import type { User } from '@/types';

const DATABASE_NAME = 'group2-academy-offline';
const DATABASE_VERSION = 2;
const LESSONS = 'lessons';
const NOTES = 'notes';
const PENDING_ATTEMPTS = 'pending-attempts';
const PENDING_PROGRESS = 'pending-progress';
const SESSION_PROFILES = 'session-profiles';
const LESSON_DOWNLOAD_TTL_MS = 90 * 24 * 60 * 60 * 1000;

export interface PendingOfflineAttempt {
  key: string;
  userId: string;
  attemptId: string;
  answers: {
    question_id: string;
    selected_option_id: 'A' | 'B' | 'C' | 'D' | null;
    is_marked_for_review: boolean;
  }[];
  submissionKey: string;
  state: 'draft' | 'saved' | 'pending' | 'syncing' | 'failed' | 'confirmed';
  attemptSnapshot?: Attempt;
  updatedAt: string;
  error?: string;
}

function openDatabase(): Promise<IDBDatabase> {
  if (!('indexedDB' in window)) {
    return Promise.reject(new Error('Offline storage is not supported by this browser.'));
  }
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DATABASE_NAME, DATABASE_VERSION);
    request.onupgradeneeded = () => {
      const database = request.result;
      if (!database.objectStoreNames.contains(LESSONS)) {
        database.createObjectStore(LESSONS, { keyPath: 'key' });
      }
      if (!database.objectStoreNames.contains(NOTES)) {
        database.createObjectStore(NOTES, { keyPath: 'key' });
      }
      if (!database.objectStoreNames.contains(PENDING_ATTEMPTS)) {
        database.createObjectStore(PENDING_ATTEMPTS, { keyPath: 'key' });
      }
      if (!database.objectStoreNames.contains(PENDING_PROGRESS)) {
        database.createObjectStore(PENDING_PROGRESS, { keyPath: 'key' });
      }
      if (!database.objectStoreNames.contains(SESSION_PROFILES)) {
        database.createObjectStore(SESSION_PROFILES, { keyPath: 'key' });
      }
    };
    request.onsuccess = () => {
      resolve(request.result);
    };
    request.onerror = () => {
      reject(request.error ?? new Error('Unable to open offline storage.'));
    };
  });
}

async function requestValue<T>(
  storeName: string,
  mode: IDBTransactionMode,
  operation: (store: IDBObjectStore) => IDBRequest<T>,
): Promise<T> {
  const database = await openDatabase();
  return new Promise((resolve, reject) => {
    const transaction = database.transaction(storeName, mode);
    const request = operation(transaction.objectStore(storeName));
    request.onsuccess = () => {
      resolve(request.result);
    };
    request.onerror = () => {
      reject(request.error ?? new Error('Offline storage request failed.'));
    };
    transaction.oncomplete = () => {
      database.close();
    };
    transaction.onerror = () => {
      database.close();
      reject(transaction.error ?? new Error('Offline storage transaction failed.'));
    };
  });
}

export interface DownloadedLesson {
  key: string;
  userId: string;
  entryId: string;
  language: string;
  savedAt: string;
  lesson: ClassroomLesson;
}

export const offlineStore = {
  saveUserSnapshot(user: User) {
    const item = { key: user.supabase_uid, user };
    return requestValue<IDBValidKey>(SESSION_PROFILES, 'readwrite', (store) => store.put(item));
  },

  getUserSnapshot(supabaseUid: string) {
    return requestValue<{ user: User } | undefined>(
      SESSION_PROFILES,
      'readonly',
      (store) => store.get(supabaseUid) as IDBRequest<{ user: User } | undefined>,
    ).then((item) => item?.user);
  },

  getLesson(userId: string, entryId: string, language: string) {
    return requestValue<DownloadedLesson | undefined>(
      LESSONS,
      'readonly',
      (store) =>
        store.get(`${userId}:${entryId}:${language}`) as IDBRequest<DownloadedLesson | undefined>,
    ).then(async (item) => {
      if (!item) return undefined;
      const savedAt = Date.parse(item.savedAt);
      if (!Number.isFinite(savedAt) || Date.now() - savedAt > LESSON_DOWNLOAD_TTL_MS) {
        await this.removeLesson(userId, entryId, language);
        return undefined;
      }
      return item;
    });
  },

  saveLesson(userId: string, entryId: string, language: string, lesson: ClassroomLesson) {
    const item: DownloadedLesson = {
      key: `${userId}:${entryId}:${language}`,
      userId,
      entryId,
      language,
      savedAt: new Date().toISOString(),
      lesson,
    };
    return requestValue<IDBValidKey>(LESSONS, 'readwrite', (store) => store.put(item));
  },

  removeLesson(userId: string, entryId: string, language: string) {
    return requestValue<undefined>(LESSONS, 'readwrite', (store) =>
      store.delete(`${userId}:${entryId}:${language}`),
    );
  },

  listLessons(userId: string) {
    return requestValue<DownloadedLesson[]>(
      LESSONS,
      'readonly',
      (store) => store.getAll() as IDBRequest<DownloadedLesson[]>,
    ).then(async (items) => {
      const now = Date.now();
      const valid = items.filter((item) => {
        const savedAt = Date.parse(item.savedAt);
        return (
          item.userId === userId &&
          Number.isFinite(savedAt) &&
          now - savedAt <= LESSON_DOWNLOAD_TTL_MS
        );
      });
      await Promise.all(
        items
          .filter((item) => !valid.includes(item))
          .map((item) =>
            requestValue<undefined>(LESSONS, 'readwrite', (store) => store.delete(item.key)),
          ),
      );
      return valid;
    });
  },

  saveNotes(userId: string, lessonId: string, notes: Record<string, string>) {
    const item = {
      key: `${userId}:${lessonId}`,
      userId,
      lessonId,
      notes,
      updatedAt: new Date().toISOString(),
    };
    return requestValue<IDBValidKey>(NOTES, 'readwrite', (store) => store.put(item));
  },

  getNotes(userId: string, lessonId: string) {
    return requestValue<{ notes: Record<string, string> } | undefined>(
      NOTES,
      'readonly',
      (store) =>
        store.get(`${userId}:${lessonId}`) as IDBRequest<
          { notes: Record<string, string> } | undefined
        >,
    ).then((item) => item?.notes ?? {});
  },

  savePendingAttempt(item: PendingOfflineAttempt) {
    return requestValue<IDBValidKey>(PENDING_ATTEMPTS, 'readwrite', (store) => store.put(item));
  },

  getPendingAttempt(userId: string, attemptId: string) {
    return requestValue<PendingOfflineAttempt | undefined>(
      PENDING_ATTEMPTS,
      'readonly',
      (store) =>
        store.get(`${userId}:${attemptId}`) as IDBRequest<PendingOfflineAttempt | undefined>,
    );
  },

  listPendingAttempts(userId: string) {
    return requestValue<PendingOfflineAttempt[]>(
      PENDING_ATTEMPTS,
      'readonly',
      (store) => store.getAll() as IDBRequest<PendingOfflineAttempt[]>,
    ).then((items) => items.filter((item) => item.userId === userId));
  },

  updateAttemptState(
    item: PendingOfflineAttempt,
    state: PendingOfflineAttempt['state'],
    error?: string,
  ) {
    return this.savePendingAttempt({
      ...item,
      state,
      updatedAt: new Date().toISOString(),
      ...(error ? { error } : {}),
    });
  },

  removePendingAttempt(userId: string, attemptId: string) {
    return requestValue<undefined>(PENDING_ATTEMPTS, 'readwrite', (store) =>
      store.delete(`${userId}:${attemptId}`),
    );
  },

  savePendingProgress(userId: string, entryId: string, progress: ClassroomProgress) {
    const item = {
      key: `${userId}:${entryId}`,
      userId,
      entryId,
      progress,
      updatedAt: new Date().toISOString(),
    };
    return requestValue<IDBValidKey>(PENDING_PROGRESS, 'readwrite', (store) => store.put(item));
  },

  listPendingProgress(userId: string) {
    return requestValue<
      { key: string; userId: string; entryId: string; progress: ClassroomProgress }[]
    >(
      PENDING_PROGRESS,
      'readonly',
      (store) =>
        store.getAll() as IDBRequest<
          { key: string; userId: string; entryId: string; progress: ClassroomProgress }[]
        >,
    ).then((items) => items.filter((item) => item.userId === userId));
  },

  removePendingProgress(userId: string, entryId: string) {
    return requestValue<undefined>(PENDING_PROGRESS, 'readwrite', (store) =>
      store.delete(`${userId}:${entryId}`),
    );
  },
};

export function toPendingAttemptAnswers(questions: AttemptQuestion[]) {
  return questions.map((question) => ({
    question_id: question.id,
    selected_option_id: question.selected_option_id,
    is_marked_for_review: question.is_marked_for_review,
  }));
}

export function withLocalNotes(
  lesson: ClassroomLesson,
  notes: Record<string, string>,
): ClassroomLesson {
  const progress: ClassroomProgress = {
    ...lesson.progress,
    personal_notes: { ...lesson.progress.personal_notes, ...notes },
  };
  return { ...lesson, progress };
}

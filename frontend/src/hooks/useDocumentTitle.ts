import { useEffect } from 'react';
import { env } from '@/lib/env';

export function useDocumentTitle(title: string): void {
  useEffect(() => {
    document.title = `${title} | ${env.VITE_APP_NAME}`;
  }, [title]);
}

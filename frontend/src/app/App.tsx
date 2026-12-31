import { BrowserRouter } from 'react-router-dom';
import { ErrorBoundary } from '@/components/ui';
import { AppRoutes } from '@/routes';
import { PwaStatus } from '@/pwa/PwaStatus';

export function App() {
  return (
    <ErrorBoundary>
      <BrowserRouter>
        <PwaStatus />
        <AppRoutes />
      </BrowserRouter>
    </ErrorBoundary>
  );
}

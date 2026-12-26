import { Component, type ErrorInfo, type ReactNode } from 'react';
import { getErrorMessage } from '@/utils/errors';
import { ErrorState } from './ErrorState';

interface ErrorBoundaryProps {
  children: ReactNode;
}

interface ErrorBoundaryState {
  error: Error | null;
}

export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  override state: ErrorBoundaryState = { error: null };

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { error };
  }

  override componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error('Unhandled UI error:', error, info.componentStack);
  }

  private handleReset = (): void => {
    this.setState({ error: null });
  };

  override render(): ReactNode {
    if (this.state.error) {
      return (
        <ErrorState
          fullPage
          title="Application error"
          message={getErrorMessage(this.state.error)}
          onRetry={this.handleReset}
        />
      );
    }
    return this.props.children;
  }
}

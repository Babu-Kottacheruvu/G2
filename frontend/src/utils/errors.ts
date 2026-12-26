import axios from 'axios';
import type { ApiErrorBody } from '@/types';

export class AppClientError extends Error {
  readonly code: string;
  readonly status: number | null;
  readonly details: Record<string, unknown> | null;
  readonly requestId: string | null;

  constructor(
    message: string,
    options: {
      code?: string;
      status?: number | null;
      details?: Record<string, unknown> | null;
      requestId?: string | null;
    } = {},
  ) {
    super(message);
    this.name = 'AppClientError';
    this.code = options.code ?? 'unknown_error';
    this.status = options.status ?? null;
    this.details = options.details ?? null;
    this.requestId = options.requestId ?? null;
  }
}

export function normalizeError(error: unknown): AppClientError {
  if (error instanceof AppClientError) {
    return error;
  }

  if (axios.isAxiosError<ApiErrorBody>(error)) {
    const body = error.response?.data;
    return new AppClientError(body?.error?.message ?? error.message, {
      code: body?.error?.code ?? `http_${String(error.response?.status ?? 'network')}`,
      status: error.response?.status ?? null,
      details: body?.error?.details ?? null,
      requestId: body?.request_id ?? null,
    });
  }

  if (error instanceof Error) {
    return new AppClientError(error.message, { code: 'client_error' });
  }

  return new AppClientError('An unexpected error occurred', { code: 'unknown_error' });
}

export function getErrorMessage(error: unknown): string {
  return normalizeError(error).message;
}

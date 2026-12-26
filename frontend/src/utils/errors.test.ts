import axios, { AxiosError, AxiosHeaders } from 'axios';
import { describe, expect, it } from 'vitest';
import { AppClientError, getErrorMessage, normalizeError } from './errors';

describe('normalizeError', () => {
  it('returns an existing AppClientError unchanged', () => {
    const original = new AppClientError('Not allowed', { code: 'forbidden', status: 403 });
    expect(normalizeError(original)).toBe(original);
  });

  it('extracts structured API error payloads from Axios errors', () => {
    const axiosError = new AxiosError(
      'Request failed with status code 404',
      'ERR_BAD_REQUEST',
      undefined,
      undefined,
      {
        status: 404,
        statusText: 'Not Found',
        headers: new AxiosHeaders(),
        config: { headers: new AxiosHeaders() },
        data: {
          error: { code: 'not_found', message: 'Resource missing', details: { id: 7 } },
          request_id: 'req-123',
        },
      },
    );
    expect(axios.isAxiosError(axiosError)).toBe(true);

    const normalized = normalizeError(axiosError);
    expect(normalized).toBeInstanceOf(AppClientError);
    expect(normalized.message).toBe('Resource missing');
    expect(normalized.code).toBe('not_found');
    expect(normalized.status).toBe(404);
    expect(normalized.details).toEqual({ id: 7 });
    expect(normalized.requestId).toBe('req-123');
  });

  it('handles unknown error values', () => {
    expect(getErrorMessage('boom')).toBe('An unexpected error occurred');
  });
});

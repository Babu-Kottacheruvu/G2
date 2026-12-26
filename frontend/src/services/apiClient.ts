import axios, { type AxiosRequestConfig } from 'axios';
import { env } from '@/lib/env';
import { useAuthStore } from '@/stores/authStore';
import type { ApiSuccessBody } from '@/types';
import { AppClientError, normalizeError } from '@/utils/errors';

export const axiosInstance = axios.create({
  baseURL: env.VITE_API_BASE_URL,
  timeout: 15_000,
  headers: { 'Content-Type': 'application/json' },
});

axiosInstance.interceptors.request.use((config) => {
  const token = useAuthStore.getState().accessToken;
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) {
    config.headers['X-Request-ID'] = crypto.randomUUID();
  }
  return config;
});

axiosInstance.interceptors.response.use(
  (response) => response,
  (error: unknown) => {
    const normalized = normalizeError(error);
    if (normalized.status === 401) {
      useAuthStore.getState().clearSession();
    }
    return Promise.reject(normalized);
  },
);

async function request<T>(
  method: 'get' | 'post' | 'put' | 'patch' | 'delete',
  url: string,
  config?: AxiosRequestConfig,
): Promise<T> {
  try {
    const response = await axiosInstance.request<ApiSuccessBody<T>>({ method, url, ...config });
    return response.data.data;
  } catch (error) {
    throw error instanceof AppClientError ? error : normalizeError(error);
  }
}

export const apiClient = {
  get: <T>(url: string, config?: AxiosRequestConfig): Promise<T> => request<T>('get', url, config),
  post: <T>(url: string, data?: unknown, config?: AxiosRequestConfig): Promise<T> =>
    request<T>('post', url, { ...config, data }),
  put: <T>(url: string, data?: unknown, config?: AxiosRequestConfig): Promise<T> =>
    request<T>('put', url, { ...config, data }),
  patch: <T>(url: string, data?: unknown, config?: AxiosRequestConfig): Promise<T> =>
    request<T>('patch', url, { ...config, data }),
  delete: <T>(url: string, config?: AxiosRequestConfig): Promise<T> =>
    request<T>('delete', url, config),
};

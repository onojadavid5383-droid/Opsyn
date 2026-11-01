// ============================================================
// OPSYN API CLIENT
// Axios instance with JWT injection, refresh rotation, error normalisation
// ============================================================

import axios, { AxiosError, type AxiosInstance, type InternalAxiosRequestConfig } from 'axios';
import type { APIError } from '@shared';
import type { AuthUser } from '@shared';

const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000/api/v1';

// ── Singleton instance ────────────────────────────────────────
export const apiClient: AxiosInstance = axios.create({
  baseURL: BASE_URL,
  timeout: 30_000,
  headers: { 'Content-Type': 'application/json', 'X-Opsyn-CSRF': '1' },
});

// ── Token storage helpers ─────────────────────────────────────
let accessToken: string | null = null;

export const tokenStore = {
  get:   ()           => accessToken,
  set:   (t: string)  => { accessToken = t; },
  clear: ()           => { accessToken = null; },
};

// ── Request interceptor: inject JWT ──────────────────────────
apiClient.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const token = tokenStore.get();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

// ── Refresh queue — typed to handle both success and failure ──
interface QueueEntry {
  resolve: (token: string) => void;
  reject:  (err: unknown)  => void;
}

let isRefreshing   = false;
let refreshQueue:  QueueEntry[] = [];

const drainQueue = (error: unknown, token: string | null = null) => {
  refreshQueue.forEach(entry =>
    error ? entry.reject(error) : entry.resolve(token!)
  );
  refreshQueue = [];
};

// ── Response interceptor: 401 → refresh → retry ──────────────
apiClient.interceptors.response.use(
  res => res,
  async (error: AxiosError<APIError>) => {
    const original = error.config as (InternalAxiosRequestConfig & { _retry?: boolean }) | undefined;

    // Guard: no config, not a 401, already retried, or auth endpoint itself
    if (
      !original ||
      error.response?.status !== 401 ||
      original._retry ||
      original.url?.includes('/auth/')
    ) {
      return Promise.reject(normaliseError(error));
    }

    // Another request is already refreshing — queue this one
    if (isRefreshing) {
      return new Promise<unknown>((resolve, reject) => {
        refreshQueue.push({
          resolve: (token) => {
            original.headers.Authorization = `Bearer ${token}`;
            resolve(apiClient(original));
          },
          reject,
        });
      });
    }

    original._retry = true;
    isRefreshing    = true;

    try {
      await refreshSession();
      const newToken = tokenStore.get()!;
      drainQueue(null, newToken);
      original.headers.Authorization = `Bearer ${newToken}`;
      return apiClient(original);
    } catch (refreshError) {
      drainQueue(refreshError);
      const refreshStatus = axios.isAxiosError(refreshError)
        ? refreshError.response?.status
        : undefined;

      // Only discard the local session when the server has definitively
      // rejected the refresh credential. Network errors and server failures
      // are temporary; logging the user out on those loses their work and
      // guarantees the next request cannot recover.
      if (refreshStatus === 401 || refreshStatus === 403) {
        tokenStore.clear();
        window.dispatchEvent(new CustomEvent('opsyn:session-expired'));
      }
      return Promise.reject(normaliseError(error));
    } finally {
      isRefreshing = false;
    }
  }
);

// ── Error normalisation ───────────────────────────────────────
/**
 * What a rejected request hands an onError / .catch() callback.
 *
 * Requests rejected through this module pass normaliseError() below,
 * which attaches `detail` and `status`. A few call sites read the raw
 * axios shape instead, so `response` is included. Every field is
 * optional: this documents what may be present, it promises nothing.
 */
export interface ApiError extends Error {
  detail?:   string;
  status?:   number;
  response?: {
    status?: number;
    // The unvalidated wire payload. `detail` is a string from the
    // HTTPException handler and an array of field errors from the
    // validation handler, so this stays deliberately open.
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    data?: any;
  };
}

function normaliseError(error: AxiosError<APIError>): Error & { detail: string; status: number } {
  const status = error.response?.status ?? 0;
  const raw    = error.response?.data;
  let detail   = 'An unexpected error occurred';

  if (typeof raw?.detail === 'string') {
    detail = raw.detail;
  } else if (Array.isArray(raw?.detail)) {
    detail = raw.detail.map(e => e.message ?? e).join('; ');
  } else if (error.message) {
    detail = error.message;
  }

  const err    = new Error(detail) as Error & { detail: string; status: number };
  err.detail   = detail;
  err.status   = status;
  return err;
}

export default apiClient;

export async function refreshSession(): Promise<void> {
  const request = async () => {
    const { data } = await axios.post(`${BASE_URL}/auth/refresh`, {}, {
      withCredentials: true, headers: { 'X-Opsyn-CSRF': '1' },
    });
    tokenStore.set(data.data?.access_token ?? data.access_token);
  };
  const locks = (navigator as Navigator & { locks?: { request: (name: string, callback: () => Promise<void>) => Promise<void> } }).locks;
  if (locks) await locks.request('opsyn-refresh-rotation', request);
  else await request();
}

export async function bootstrapSession(): Promise<{ access_token: string; user: AuthUser; idle_timeout_minutes: number }> {
  if (!bootstrapPromise) {
    bootstrapPromise = (async () => {
      await refreshSession();
      const token = tokenStore.get()!;
      const me = await apiClient.get('/auth/me');
      const session = me.data.data;
      return { access_token: token, user: session?.user ?? me.data.user,
        idle_timeout_minutes: session?.session_idle_timeout_minutes ?? 30 };
    })().finally(() => { bootstrapPromise = null; });
  }
  return bootstrapPromise;
}

let bootstrapPromise: Promise<{ access_token: string; user: AuthUser; idle_timeout_minutes: number }> | null = null;

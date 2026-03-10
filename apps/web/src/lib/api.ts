/**
 * Central API client — Axios with JWT interceptors + auto-refresh.
 */
import axios, { AxiosError, type AxiosInstance } from "axios";

const BASE_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

// ─── Token helpers ────────────────────────────────────────────────────────────

export const TOKEN_KEY = "cl_access_token";
export const REFRESH_KEY = "cl_refresh_token";

export function getAccessToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
}
export function getRefreshToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(REFRESH_KEY);
}
export function saveTokens(access: string, refresh: string): void {
  localStorage.setItem(TOKEN_KEY, access);
  localStorage.setItem(REFRESH_KEY, refresh);
}
export function clearTokens(): void {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(REFRESH_KEY);
}

// ─── Axios instance ───────────────────────────────────────────────────────────

const api: AxiosInstance = axios.create({
  baseURL: BASE_URL,
  timeout: 30_000,
  headers: { "Content-Type": "application/json" },
});

// Attach access token on every request
api.interceptors.request.use((config) => {
  const token = getAccessToken();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Auto-refresh on 401
let refreshing: Promise<void> | null = null;

api.interceptors.response.use(
  (r) => r,
  async (error: AxiosError) => {
    const orig = error.config as typeof error.config & { _retry?: boolean };
    if (error.response?.status === 401 && !orig?._retry) {
      orig._retry = true;
      if (!refreshing) {
        refreshing = (async () => {
          try {
            const rt = getRefreshToken();
            if (!rt) throw new Error("no refresh token");
            const { data } = await axios.post(`${BASE_URL}/auth/refresh`, {
              refresh_token: rt,
            });
            saveTokens(data.access_token, data.refresh_token);
          } catch {
            clearTokens();
            window.location.href = "/login";
          } finally {
            refreshing = null;
          }
        })();
      }
      await refreshing;
      const newToken = getAccessToken();
      if (orig && newToken) {
        orig.headers = orig.headers ?? {};
        orig.headers.Authorization = `Bearer ${newToken}`;
        return api(orig);
      }
    }
    return Promise.reject(error);
  }
);

export default api;

// ─── Typed API helpers ────────────────────────────────────────────────────────

export const authApi = {
  register: (data: {
    email: string;
    username: string;
    full_name?: string;
    password: string;
    org_name: string;
    org_slug: string;
  }) =>
    api.post<{ access_token: string; refresh_token: string; expires_in: number }>(
      "/auth/register",
      data
    ),
  login: (email: string, password: string) =>
    api.post<{ access_token: string; refresh_token: string; expires_in: number }>(
      "/auth/login",
      { email, password }
    ),
  me: () => api.get("/auth/me"),
  logout: (refresh_token: string) => api.post("/auth/logout", { refresh_token }),
};

export const reposApi = {
  list: () => api.get("/repos"),
  get: (id: string) => api.get(`/repos/${id}`),
  add: (data: { remote_url: string; name?: string; default_branch?: string; access_token?: string }) =>
    api.post("/repos", data),
  delete: (id: string) => api.delete(`/repos/${id}`),
  reanalyze: (id: string) => api.post(`/repos/${id}/reanalyze`),
  listJobs: (id: string) => api.get(`/repos/${id}/jobs`),
};

export const analysisApi = {
  summary: (repoId: string) => api.get(`/analysis/${repoId}/summary`),
  callGraph: (repoId: string, entry?: string, depth?: number) =>
    api.get(`/analysis/${repoId}/graph`, { params: { entry_function: entry, max_depth: depth } }),
  architecture: (repoId: string) => api.get(`/analysis/${repoId}/architecture`),
  impact: (repoId: string, functions: string[]) =>
    api.get(`/analysis/${repoId}/impact`, { params: { functions: functions.join(",") } }),
  hotFiles: (repoId: string, limit = 10) =>
    api.get(`/metrics/${repoId}/hot-files`, { params: { limit } }),
  files: (repoId: string, skip = 0, limit = 50) =>
    api.get(`/metrics/${repoId}/files`, { params: { skip, limit } }),
  issues: (repoId: string, severity?: string) =>
    api.get(`/metrics/${repoId}/issues`, { params: { severity } }),
};

export const qaApi = {
  getSessions: (repoId: string) => api.get(`/qa/sessions/${repoId}`),
  ask: (repoId: string, question: string, sessionId?: string, topK = 10, useGraph = true) =>
    api.post(`/qa/ask/${repoId}`, { question, session_id: sessionId, top_k: topK, use_graph: useGraph }),
  getMessages: (repoId: string, sessionId: string) =>
    api.get(`/qa/sessions/${repoId}/${sessionId}/messages`),
  streamUrl: (repoId: string) => `${BASE_URL}/qa/stream/${repoId}`,
};

export const migrationApi = {
  start: (repoId: string, data: {
    migration_type: string;
    target_files: string[];
    options?: Record<string, unknown>;
  }) => api.post(`/migration/${repoId}`, data),
  list: (repoId: string) => api.get(`/migration/${repoId}`),
  get: (repoId: string, migId: string) => api.get(`/migration/${repoId}/${migId}`),
  diffs: (repoId: string, migId: string) => api.get(`/migration/${repoId}/${migId}/diffs`),
  accept: (repoId: string, migId: string) => api.post(`/migration/${repoId}/${migId}/accept`),
};

export const prApi = {
  submit: (repoId: string, data: {
    pr_number?: number;
    pr_url?: string;
    base_branch?: string;
    head_branch?: string;
    diff_content: string;
  }) => api.post(`/review/${repoId}`, data),
  list: (repoId: string) => api.get(`/review/${repoId}`),
  get: (repoId: string, reviewId: string) => api.get(`/review/${repoId}/${reviewId}`),
};

export const jobsApi = {
  get: (jobId: string) => api.get(`/jobs/${jobId}`),
  streamUrl: (jobId: string) => `${BASE_URL}/jobs/${jobId}/stream`,
};

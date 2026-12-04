import axios, { AxiosError, type AxiosRequestConfig } from 'axios';

const TOKEN_KEY = 'timepet.admin.token';

export interface ApiEnvelope<T> {
  code: number;
  data: T;
  msg: string;
}

export class AdminApiError extends Error {
  readonly code: number;

  constructor(code: number, message: string) {
    super(message);
    this.name = 'AdminApiError';
    this.code = code;
  }
}

export function getToken(): string | null {
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  window.localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  window.localStorage.removeItem(TOKEN_KEY);
}

export const httpClient = axios.create({ baseURL: '/admin/api', timeout: 15_000 });

httpClient.interceptors.request.use((config) => {
  const token = getToken();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

httpClient.interceptors.response.use(
  (response) => response,
  (error: AxiosError<ApiEnvelope<unknown>>) => {
    if (error.response?.status === 401) {
      clearToken();
      if (!window.location.pathname.endsWith('/login')) {
        window.location.assign('/login');
      }
    }
    const envelope = error.response?.data;
    const message = envelope?.msg ?? '请求失败，请稍后重试';
    const code = envelope?.code ?? error.response?.status ?? -1;
    return Promise.reject(new AdminApiError(code, message));
  },
);

async function unwrap<T>(request: Promise<{ data: ApiEnvelope<T> }>): Promise<T> {
  const response = await request;
  const envelope = response.data;
  if (envelope.code !== 0) {
    throw new AdminApiError(envelope.code, envelope.msg);
  }
  return envelope.data;
}

export function adminGet<T>(url: string, config?: AxiosRequestConfig): Promise<T> {
  return unwrap<T>(httpClient.get(url, config));
}

export function adminPost<T>(url: string, body?: unknown, config?: AxiosRequestConfig): Promise<T> {
  return unwrap<T>(httpClient.post(url, body, config));
}

export function adminPut<T>(url: string, body?: unknown, config?: AxiosRequestConfig): Promise<T> {
  return unwrap<T>(httpClient.put(url, body, config));
}

export function adminDelete<T>(url: string, config?: AxiosRequestConfig): Promise<T> {
  return unwrap<T>(httpClient.delete(url, config));
}

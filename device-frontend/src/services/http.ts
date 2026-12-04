import axios, { AxiosError, type AxiosRequestConfig } from 'axios';

/** 设备端统一响应信封。 */
export interface ApiEnvelope<T> {
  code: number;
  data: T;
  msg: string;
}

/** 面向儿童的错误：message 可直接展示（FR-023）。 */
export class ChildFriendlyError extends Error {
  readonly code: number;

  constructor(code: number, message: string) {
    super(message);
    this.name = 'ChildFriendlyError';
    this.code = code;
  }
}

export const httpClient = axios.create({ baseURL: '/', timeout: 10_000 });

httpClient.interceptors.response.use(
  (response) => response,
  (error: AxiosError<ApiEnvelope<unknown>>) => {
    const envelope = error.response?.data;
    const message = envelope?.msg ?? '网络好像断开了，等一下再试试';
    const code = envelope?.code ?? error.response?.status ?? -1;
    return Promise.reject(new ChildFriendlyError(code, message));
  },
);

async function unwrap<T>(request: Promise<{ data: ApiEnvelope<T> }>): Promise<T> {
  const response = await request;
  const envelope = response.data;
  if (envelope.code !== 0) {
    throw new ChildFriendlyError(envelope.code, envelope.msg);
  }
  return envelope.data;
}

export function apiGet<T>(url: string, config?: AxiosRequestConfig): Promise<T> {
  return unwrap<T>(httpClient.get(url, config));
}

export function apiPost<T>(url: string, body?: unknown, config?: AxiosRequestConfig): Promise<T> {
  return unwrap<T>(httpClient.post(url, body, config));
}

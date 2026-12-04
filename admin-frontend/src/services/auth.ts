import { adminGet, adminPost, setToken } from './http';

export interface LoginResult {
  access_token: string;
  role: string;
}

export interface AdminIdentity {
  username: string;
  role: string;
}

export async function login(username: string, password: string): Promise<LoginResult> {
  const result = await adminPost<LoginResult>('/auth/login', { username, password });
  setToken(result.access_token);
  return result;
}

export async function fetchMe(): Promise<AdminIdentity> {
  return adminGet<AdminIdentity>('/auth/me');
}

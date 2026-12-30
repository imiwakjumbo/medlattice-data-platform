import type { ApiError } from "./types";

export const API_BASE = "/api/v1";

export class ApiRequestError extends Error {
  code: string;
  status: number;
  requestId: string;
  details: { field: string; rule: string }[];
  runId?: string;

  constructor(status: number, body: ApiError | null, fallback: string) {
    super(body?.error?.message ?? fallback);
    this.name = "ApiRequestError";
    this.code = body?.error?.code ?? "UNKNOWN";
    this.status = status;
    this.requestId = body?.error?.request_id ?? "";
    this.details = (body?.error?.details as { field: string; rule: string }[] | undefined) ?? [];
    this.runId = body?.error?.run_id;
  }
}

const TOKEN_KEY = "medlattice.session";

export function readToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.sessionStorage.getItem(TOKEN_KEY);
}

export function storeToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) window.sessionStorage.setItem(TOKEN_KEY, token);
  else window.sessionStorage.removeItem(TOKEN_KEY);
}

export interface RequestOptions {
  method?: "GET" | "POST";
  body?: unknown;
  formData?: FormData;
  onUnauthorized?: () => void;
}

export async function apiFetch<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = {};
  const token = readToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  let body: BodyInit | undefined;
  if (options.formData) {
    body = options.formData;
  } else if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(options.body);
  }
  const response = await fetch(`${API_BASE}${path}`, { method: options.method ?? "GET", headers, body });
  if (response.status === 204) return undefined as T;
  const text = await response.text();
  let parsed: unknown = null;
  try {
    parsed = text ? JSON.parse(text) : null;
  } catch {
    parsed = null;
  }
  if (!response.ok) {
    if (response.status === 401) options.onUnauthorized?.();
    throw new ApiRequestError(response.status, parsed as ApiError | null, `Request failed (${response.status})`);
  }
  return parsed as T;
}

export async function fetchRaw(path: string): Promise<Response> {
  const token = readToken();
  return fetch(`${API_BASE}${path}`, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
}

export function queryString(params: Record<string, string | number | null | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") search.set(key, String(value));
  }
  const encoded = search.toString();
  return encoded ? `?${encoded}` : "";
}

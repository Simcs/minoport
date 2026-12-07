import { TokenStore } from "./auth";

export class ApiError extends Error {
  constructor(public status: number, public code: string | null, message: string, public detail?: unknown) {
    super(message);
    this.name = "ApiError";
  }
}

type UnauthorizedHandler = (hadToken: boolean) => void;
let unauthorizedHandler: UnauthorizedHandler | null = null;
export function setUnauthorizedHandler(h: UnauthorizedHandler | null) { unauthorizedHandler = h; }

const BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "";

function extractMessage(body: unknown, fallback: string): { code: string | null; message: string } {
  if (body && typeof body === "object") {
    const b = body as Record<string, unknown>;
    const d = (b.detail ?? b.error ?? b) as unknown;
    if (typeof d === "string") return { code: (b.code as string) ?? null, message: d };
    if (d && typeof d === "object") {
      const o = d as Record<string, unknown>;
      const msg = typeof o.message === "string" ? o.message : fallback;
      return { code: (o.code as string) ?? (b.code as string) ?? null, message: msg };
    }
    if (typeof b.message === "string") return { code: (b.code as string) ?? null, message: b.message };
  }
  return { code: null, message: fallback };
}

export interface RequestOptions { method?: string; body?: unknown; formData?: FormData; auth?: boolean }

export async function apiRequest<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = {};
  const token = TokenStore.getToken();
  if (token && opts.auth !== false) headers["Authorization"] = `Bearer ${token}`;
  let body: BodyInit | undefined;
  if (opts.formData) body = opts.formData;
  else if (opts.body !== undefined) { headers["Content-Type"] = "application/json"; body = JSON.stringify(opts.body); }

  const res = await fetch(`${BASE}${path}`, { method: opts.method ?? "GET", headers, body });

  if (res.status === 401 && opts.auth !== false) {
    const hadToken = Boolean(token);
    TokenStore.clear();
    unauthorizedHandler?.(hadToken);
    throw new ApiError(401, "UNAUTHORIZED", "세션이 만료되었거나 인증이 필요합니다.");
  }
  if (res.status === 204) return undefined as T;
  let data: unknown = null;
  const text = await res.text();
  if (text) { try { data = JSON.parse(text); } catch { data = text; } }
  if (!res.ok) {
    const { code, message } = extractMessage(data, `요청 실패 (${res.status})`);
    throw new ApiError(res.status, code, message, data);
  }
  return data as T;
}

export async function downloadFile(path: string, fallbackFilename: string): Promise<void> {
  const headers: Record<string, string> = {};
  const token = TokenStore.getToken();
  if (token) headers["Authorization"] = `Bearer ${token}`;

  const res = await fetch(`${BASE}${path}`, { method: "GET", headers });
  if (res.status === 401) {
    const hadToken = Boolean(token);
    TokenStore.clear();
    unauthorizedHandler?.(hadToken);
    throw new ApiError(401, "UNAUTHORIZED", "세션이 만료되었거나 인증이 필요합니다.");
  }
  if (!res.ok) {
    throw new ApiError(res.status, null, `다운로드 실패 (${res.status})`);
  }
  const blob = await res.blob();
  const disp = res.headers.get("Content-Disposition") ?? "";
  const match = disp.match(/filename="?([^"]+)"?/);
  const filename = match?.[1] ?? fallbackFilename;
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export const api = {
  get: <T,>(p: string) => apiRequest<T>(p),
  post: <T,>(p: string, body?: unknown, auth = true) => apiRequest<T>(p, { method: "POST", body: body ?? {}, auth }),
  put: <T,>(p: string, body?: unknown) => apiRequest<T>(p, { method: "PUT", body }),
  patch: <T,>(p: string, body?: unknown) => apiRequest<T>(p, { method: "PATCH", body }),
  del: <T,>(p: string) => apiRequest<T>(p, { method: "DELETE" }),
  upload: <T,>(p: string, fd: FormData) => apiRequest<T>(p, { method: "POST", formData: fd }),
  downloadFile,
};

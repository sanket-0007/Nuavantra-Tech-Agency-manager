/** Typed API client: attaches the Firebase ID token, parses the error envelope. */

import { getFirebaseAuth, getAppCheckToken } from "./firebase";
import { API_BASE_URL } from "./firebase";

export class ApiError extends Error {
  readonly code: string;
  readonly status: number;
  readonly details?: unknown;
  readonly requestId?: string;

  constructor(code: string, message: string, status: number, details?: unknown, requestId?: string) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.status = status;
    this.details = details;
    this.requestId = requestId;
  }
}

async function getToken(forceRefresh = false): Promise<string | null> {
  const user = getFirebaseAuth().currentUser;
  if (!user) return null;
  return user.getIdToken(forceRefresh);
}

export interface ApiOptions {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  body?: unknown;
  /** Skip auth header (only for truly public endpoints). */
  anonymous?: boolean;
  /** Force a token refresh (used right after email verification). */
  forceRefresh?: boolean;
}

export async function api<T = unknown>(path: string, options: ApiOptions = {}): Promise<T> {
  const { method = "GET", body, anonymous = false, forceRefresh = false } = options;
  const headers: Record<string, string> = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (!anonymous) {
    const token = await getToken(forceRefresh);
    if (token) headers["Authorization"] = `Bearer ${token}`;
    // Firebase App Check (reCAPTCHA v3) — verified server-side when enforced
    const appCheckToken = await getAppCheckToken();
    if (appCheckToken) headers["X-Firebase-AppCheck"] = appCheckToken;
  }

  const url = path.startsWith("http") ? path : `${API_BASE_URL}${path}`;
  let res: Response;
  try {
    res = await fetch(url, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined
    });
  } catch {
    throw new ApiError(
      "NETWORK_ERROR",
      "Could not reach the server. Check your connection and try again.",
      0
    );
  }

  if (res.status === 204) return undefined as T;

  const contentType = res.headers.get("content-type") || "";
  const isJson = contentType.includes("application/json");
  const payload = isJson ? await res.json().catch(() => null) : null;

  if (!res.ok) {
    const err = (payload as { error?: { code?: string; message?: string; details?: unknown; request_id?: string } })
      ?.error;
    throw new ApiError(
      err?.code || "UNKNOWN_ERROR",
      err?.message || `Request failed (${res.status}).`,
      res.status,
      err?.details,
      err?.request_id
    );
  }
  return payload as T;
}

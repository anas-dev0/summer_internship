const TOKEN_KEY = "rag_access_token";

let unauthorizedHandler: (() => void) | null = null;

/** Registered by AuthContext so any 401 anywhere drops the user back to login. */
export function setUnauthorizedHandler(fn: (() => void) | null) {
  unauthorizedHandler = fn;
}

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string | null): void {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function parseErrorBody(res: Response): Promise<string> {
  try {
    const body = await res.json();
    const detail = (body as { detail?: unknown }).detail;
    if (typeof detail === "string") return detail;
    return typeof body.message === "string" ? body.message : JSON.stringify(body);
  } catch {
    return res.statusText || "Request failed";
  }
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const token = getToken();
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  let res: Response;
  try {
    res = await fetch(path, { ...init, headers });
  } catch (err) {
    if ((err as Error).name === "AbortError") throw err;
    throw new ApiError(0, "Cannot reach the server. Is the API running on port 8000?");
  }

  if (!res.ok) {
    if (res.status === 401) {
      setToken(null);
      unauthorizedHandler?.();
    }
    throw new ApiError(res.status, await parseErrorBody(res));
  }
  return (await res.json()) as T;
}

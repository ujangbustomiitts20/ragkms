export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

const TOKEN_KEY = "ragkms_access_token";
const REFRESH_KEY = "ragkms_refresh_token";

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
}

export function getStoredRefreshToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(REFRESH_KEY);
}

export function setStoredToken(token: string | null, refreshToken?: string | null): void {
  if (typeof window === "undefined") return;
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
  if (refreshToken !== undefined) {
    if (refreshToken) localStorage.setItem(REFRESH_KEY, refreshToken);
    else localStorage.removeItem(REFRESH_KEY);
  }
}

export class ApiError extends Error {
  status: number;
  detail: unknown;
  constructor(status: number, message: string, detail?: unknown) {
    super(message);
    this.status = status;
    this.detail = detail;
  }
}

let refreshPromise: Promise<string | null> | null = null;

async function tryRefreshAccessToken(): Promise<string | null> {
  const refresh = getStoredRefreshToken();
  if (!refresh) return null;
  if (!refreshPromise) {
    refreshPromise = fetch(`${API_BASE}/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refresh }),
    })
      .then(async (r) => {
        if (!r.ok) {
          setStoredToken(null, null);
          return null;
        }
        const data = await r.json();
        if (data?.access_token) {
          setStoredToken(data.access_token);
          return data.access_token as string;
        }
        return null;
      })
      .catch(() => null)
      .finally(() => {
        refreshPromise = null;
      });
  }
  return refreshPromise;
}

export async function apiFetch<T = any>(
  path: string,
  options: RequestInit = {},
  _retry = true
): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(options.headers || {});
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (
    options.body &&
    !(options.body instanceof FormData) &&
    !headers.has("Content-Type")
  ) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  // Silent JWT auto-refresh once on 401 for non-auth endpoints
  if (res.status === 401 && _retry && !path.startsWith("/auth/")) {
    const newToken = await tryRefreshAccessToken();
    if (newToken) {
      const retryHeaders = new Headers(options.headers || {});
      retryHeaders.set("Authorization", `Bearer ${newToken}`);
      return apiFetch<T>(path, { ...options, headers: retryHeaders }, false);
    }
  }

  if (!res.ok) {
    let detail: any = res.statusText;
    try {
      const data = await res.json();
      detail = data?.detail ?? data;
    } catch {
      /* ignore parse error */
    }
    const msg =
      typeof detail === "string"
        ? detail
        : detail?.message || JSON.stringify(detail);
    throw new ApiError(res.status, msg, detail);
  }

  const ct = res.headers.get("content-type") || "";
  if (ct.includes("application/json")) {
    return (await res.json()) as T;
  }
  return (await res.text()) as unknown as T;
}

export function buildAuthedUrl(path: string): string {
  const token = getStoredToken();
  const sep = path.includes("?") ? "&" : "?";
  return token ? `${API_BASE}${path}${sep}token=${encodeURIComponent(token)}` : `${API_BASE}${path}`;
}

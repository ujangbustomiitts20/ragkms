"use client";

import React, { createContext, useContext, useEffect, useState } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AlertCircle, CheckCircle2, Info, X } from "lucide-react";
import { apiFetch, getStoredToken, setStoredToken } from "@/lib/api";
import { type Locale, translate } from "@/lib/i18n";

export interface CurrentUser {
  id: string;
  email: string;
  full_name: string;
  roles: string[];
  permissions: string[];
  locale: string;
}

interface ToastItem {
  id: number;
  message: string;
  type: "success" | "error" | "info";
}

interface AppContextValue {
  user: CurrentUser | null;
  loadingAuth: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
  locale: Locale;
  setLocale: (l: Locale) => void;
  t: (key: string) => string;
  notify: (message: string, type?: "success" | "error" | "info") => void;
}

const AppContext = createContext<AppContextValue | null>(null);

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useApp must be used inside Providers");
  return ctx;
}

export function Providers({ children }: { children: React.ReactNode }) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            retry: 1,
            staleTime: 10_000,
            refetchOnWindowFocus: false,
          },
        },
      })
  );

  const [user, setUser] = useState<CurrentUser | null>(null);
  const [loadingAuth, setLoadingAuth] = useState(true);
  const [locale, setLocaleState] = useState<Locale>("id");
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  useEffect(() => {
    const savedLocale = localStorage.getItem("ragkms_locale") as Locale | null;
    if (savedLocale === "id" || savedLocale === "en") setLocaleState(savedLocale);

    const token = getStoredToken();
    if (!token) {
      setLoadingAuth(false);
      return;
    }
    apiFetch<CurrentUser>("/auth/me")
      .then((me) => setUser(me))
      .catch(() => setStoredToken(null))
      .finally(() => setLoadingAuth(false));
  }, []);

  const setLocale = (l: Locale) => {
    setLocaleState(l);
    localStorage.setItem("ragkms_locale", l);
  };

  const dismissToast = (id: number) => {
    setToasts((prev) => prev.filter((item) => item.id !== id));
  };

  const notify = (message: string, type: "success" | "error" | "info" = "info") => {
    const id = Date.now() + Math.floor(Math.random() * 1000);
    setToasts((prev) => [...prev.slice(-3), { id, message, type }]);
    setTimeout(() => dismissToast(id), type === "error" ? 6500 : 4500);
  };

  const login = async (email: string, password: string) => {
    const data = await apiFetch<{ access_token: string; refresh_token?: string; user: CurrentUser }>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
    setStoredToken(data.access_token, data.refresh_token ?? null);
    setUser(data.user);
    notify(`Selamat datang, ${data.user.full_name}`, "success");
  };

  const logout = () => {
    setStoredToken(null, null);
    setUser(null);
    queryClient.clear();
  };

  const t = (key: string) => translate(locale, key);

  return (
    <QueryClientProvider client={queryClient}>
      <AppContext.Provider value={{ user, loadingAuth, login, logout, locale, setLocale, t, notify }}>
        {children}
        {toasts.length > 0 && (
          <div className="fixed bottom-5 right-5 z-50 flex flex-col gap-2 max-w-md w-full pointer-events-none px-4 sm:px-0">
            {toasts.map((toast) => (
              <div
                key={toast.id}
                role="status"
                className={`pointer-events-auto flex items-start gap-2.5 rounded-lg border px-3.5 py-3 text-xs font-medium shadow-lg bg-white ${
                  toast.type === "error"
                    ? "border-rose-200 text-rose-800"
                    : toast.type === "success"
                    ? "border-emerald-200 text-emerald-800"
                    : "border-slate-200 text-slate-800"
                }`}
              >
                {toast.type === "error" ? (
                  <AlertCircle className="h-4 w-4 shrink-0 text-rose-600 mt-0.5" />
                ) : toast.type === "success" ? (
                  <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600 mt-0.5" />
                ) : (
                  <Info className="h-4 w-4 shrink-0 text-blue-600 mt-0.5" />
                )}
                <div className="flex-1 leading-relaxed">{toast.message}</div>
                <button
                  type="button"
                  onClick={() => dismissToast(toast.id)}
                  aria-label="Tutup notifikasi"
                  className="text-slate-400 hover:text-slate-700"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
        )}
      </AppContext.Provider>
    </QueryClientProvider>
  );
}

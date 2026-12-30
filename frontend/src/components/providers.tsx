"use client";

import React, { createContext, useContext, useEffect, useState } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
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
  const [toast, setToast] = useState<{ message: string; type: "success" | "error" | "info" } | null>(null);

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

  const notify = (message: string, type: "success" | "error" | "info" = "info") => {
    setToast({ message, type });
    setTimeout(() => setToast(null), 4500);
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
        {toast && (
          <div className="fixed bottom-5 right-5 z-50 max-w-md rounded-lg border px-4 py-3 text-sm font-medium shadow-lg bg-white">
            <div
              className={
                toast.type === "error"
                  ? "text-rose-700"
                  : toast.type === "success"
                  ? "text-emerald-700"
                  : "text-slate-800"
              }
            >
              {toast.message}
            </div>
          </div>
        )}
      </AppContext.Provider>
    </QueryClientProvider>
  );
}

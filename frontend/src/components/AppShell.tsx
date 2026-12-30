"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  BookOpen,
  CheckCircle2,
  Cpu,
  Database,
  Eye,
  EyeOff,
  FileSearch,
  FileText,
  FolderKanban,
  HelpCircle,
  History,
  KeyRound,
  LayoutDashboard,
  LogOut,
  Menu,
  Scissors,
  Search,
  Settings,
  ShieldCheck,
  Tags,
  Upload,
  Users,
  X,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useApp } from "@/components/providers";
import { Button, Card, CardContent, Input } from "@/components/ui/primitives";

interface NavItem {
  href: string;
  key: string;
  icon: React.ComponentType<{ className?: string }>;
  roles?: string[]; // omit = all roles
  badgeKey?: "documents_needing_review" | "failed_jobs" | "pending_approvals";
  badgeTone?: "warning" | "danger";
}

interface NavGroup {
  groupKey: string;
  items: NavItem[];
}

const NAV_GROUPS: NavGroup[] = [
  {
    groupKey: "group_main",
    items: [
      { href: "/", key: "menu_dashboard", icon: LayoutDashboard },
      { href: "/knowledge-bases", key: "menu_kb", icon: FolderKanban },
      { href: "/manual", key: "menu_manual", icon: HelpCircle },
    ],
  },
  {
    groupKey: "group_curation",
    items: [
      { href: "/import", key: "menu_import", icon: Upload, roles: ["administrator", "operator"] },
      { href: "/documents", key: "menu_documents", icon: FileText, roles: ["administrator", "operator", "reviewer"] },
      {
        href: "/processing",
        key: "menu_processing",
        icon: Activity,
        roles: ["administrator", "operator", "reviewer"],
        badgeKey: "failed_jobs",
        badgeTone: "danger",
      },
      {
        href: "/review",
        key: "menu_review",
        icon: BookOpen,
        roles: ["administrator", "operator", "reviewer"],
        badgeKey: "documents_needing_review",
        badgeTone: "warning",
      },
      { href: "/chunks", key: "menu_chunks", icon: Scissors, roles: ["administrator", "operator", "reviewer"] },
      { href: "/metadata", key: "menu_metadata", icon: Tags, roles: ["administrator", "operator", "reviewer"] },
    ],
  },
  {
    groupKey: "group_index",
    items: [
      { href: "/embeddings", key: "menu_embeddings", icon: Cpu, roles: ["administrator", "operator"] },
      { href: "/vectors", key: "menu_vectors", icon: Database, roles: ["administrator", "operator"] },
      { href: "/retrieval", key: "menu_retrieval", icon: FileSearch },
      { href: "/quality", key: "menu_quality", icon: CheckCircle2 },
    ],
  },
  {
    groupKey: "group_governance",
    items: [
      {
        href: "/history",
        key: "menu_history",
        icon: History,
        roles: ["administrator", "operator", "reviewer"],
        badgeKey: "pending_approvals",
        badgeTone: "warning",
      },
      { href: "/api-integration", key: "menu_api", icon: KeyRound, roles: ["administrator", "developer"] },
      { href: "/users", key: "menu_users", icon: Users, roles: ["administrator"] },
      { href: "/settings", key: "menu_settings", icon: Settings, roles: ["administrator"] },
    ],
  },
];

const ALL_NAV_ITEMS: NavItem[] = NAV_GROUPS.flatMap((g) => g.items);

function LoginView() {
  const { login, t } = useApp();
  const [email, setEmail] = useState("admin@ragkms.local");
  const [password, setPassword] = useState("Admin@RagKms2026!");
  const [showPassword, setShowPassword] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    setBusy(true);
    try {
      await login(email, password);
    } catch (error: any) {
      setErr(error?.message || "Login gagal");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-slate-100 via-blue-50 to-slate-100 p-4">
      <Card className="w-full max-w-md shadow-xl">
        <CardContent className="p-7">
          <div className="mb-6 flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-primary text-white shadow">
              <Database className="h-6 w-6" />
            </div>
            <div>
              <h1 className="text-xl font-bold tracking-tight">{t("login_title")}</h1>
              <p className="text-xs text-muted-foreground">{t("app_subtitle")}</p>
            </div>
          </div>
          <p className="mb-5 text-sm text-muted-foreground">{t("login_desc")}</p>
          <form onSubmit={onSubmit} className="space-y-4">
            <div>
              <label className="mb-1 block text-xs font-medium">{t("email")}</label>
              <Input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium">{t("password")}</label>
              <div className="relative">
                <Input
                  type={showPassword ? "text" : "password"}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="pr-9"
                  required
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  aria-label="Tampilkan atau sembunyikan kata sandi"
                  className="absolute right-2.5 top-2.5 text-slate-400 hover:text-slate-700"
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>
            {err && (
              <div className="rounded-md border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700">
                {err}
              </div>
            )}
            <Button type="submit" className="w-full" disabled={busy}>
              {busy ? "Memproses..." : t("sign_in")}
            </Button>
          </form>

          <div className="mt-6 rounded-lg border bg-slate-50 p-3 text-xs text-slate-600">
            <div className="mb-1.5 font-semibold text-slate-800">Akun Development Seed (Klik untuk Isi Cepat):</div>
            <div className="grid grid-cols-2 gap-1.5">
              {[
                { role: "Administrator", em: "admin@ragkms.local", pw: "Admin@RagKms2026!" },
                { role: "Operator", em: "operator@ragkms.local", pw: "Operator@RagKms2026!" },
                { role: "Reviewer", em: "reviewer@ragkms.local", pw: "Reviewer@RagKms2026!" },
                { role: "Developer", em: "developer@ragkms.local", pw: "Developer@RagKms2026!" },
              ].map((acc) => (
                <button
                  key={acc.em}
                  type="button"
                  className="rounded border bg-white px-2 py-1 text-left hover:bg-blue-50 transition-colors"
                  onClick={() => {
                    setEmail(acc.em);
                    setPassword(acc.pw);
                  }}
                >
                  <div className="font-medium">{acc.role}</div>
                  <div className="text-[11px] text-slate-500">{acc.em}</div>
                </button>
              ))}
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const { user, loadingAuth, logout, locale, setLocale, t } = useApp();
  const pathname = usePathname();
  const router = useRouter();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [globalQuery, setGlobalQuery] = useState("");
  const searchInputRef = useRef<HTMLInputElement>(null);

  // Live counters for sidebar badges
  const statsQ = useQuery({
    queryKey: ["system-stats"],
    queryFn: () => apiFetch<any>("/system/stats"),
    enabled: !!user,
    refetchInterval: 15_000,
  });

  // Ctrl+K / Cmd+K shortcut to focus global search
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        searchInputRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  if (loadingAuth) {
    return (
      <div className="flex min-h-screen items-center justify-center text-sm text-muted-foreground">
        {t("loading")}
      </div>
    );
  }

  if (!user) {
    return <LoginView />;
  }

  const userRoles = (user.roles || []).map((r) => r.toLowerCase());
  const canSeeItem = (item: NavItem) => {
    if (!item.roles || item.roles.length === 0) return true;
    return item.roles.some((r) => userRoles.includes(r));
  };

  const currentNav = ALL_NAV_ITEMS.find((item) => item.href === pathname) || ALL_NAV_ITEMS[0];

  const handleGlobalSearch = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = globalQuery.trim();
    if (trimmed) {
      router.push(`/documents?q=${encodeURIComponent(trimmed)}`);
    } else {
      router.push("/documents");
    }
  };

  return (
    <div className="flex min-h-screen bg-background">
      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r bg-slate-900 text-slate-100 transition-transform lg:static lg:translate-x-0 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex h-14 items-center justify-between border-b border-slate-800 px-4">
          <Link href="/" className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary text-white">
              <Database className="h-4 w-4" />
            </div>
            <div>
              <div className="text-sm font-bold leading-none">RAG-KMS</div>
              <div className="mt-0.5 text-[10px] text-slate-400">Knowledge Platform v1.3</div>
            </div>
          </Link>
          <button
            className="lg:hidden text-slate-400 hover:text-white"
            onClick={() => setSidebarOpen(false)}
            aria-label="Tutup sidebar"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-2.5 py-3 space-y-4">
          {NAV_GROUPS.map((group) => {
            const visibleItems = group.items.filter(canSeeItem);
            if (visibleItems.length === 0) return null;
            return (
              <div key={group.groupKey}>
                <div className="px-3 mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                  {t(group.groupKey)}
                </div>
                <div className="space-y-0.5">
                  {visibleItems.map((item) => {
                    const Icon = item.icon;
                    const active = pathname === item.href;
                    const badgeVal = item.badgeKey ? Number(statsQ.data?.[item.badgeKey] ?? 0) : 0;
                    return (
                      <Link
                        key={item.href}
                        href={item.href}
                        onClick={() => setSidebarOpen(false)}
                        className={`flex items-center justify-between gap-2 rounded-md px-3 py-2 text-xs font-medium transition-colors ${
                          active
                            ? "bg-primary text-white shadow-xs"
                            : "text-slate-300 hover:bg-slate-800 hover:text-white"
                        }`}
                      >
                        <span className="flex items-center gap-2.5 truncate">
                          <Icon className="h-4 w-4 shrink-0" />
                          <span className="truncate">{t(item.key)}</span>
                        </span>
                        {badgeVal > 0 && (
                          <span
                            className={`rounded-full px-1.5 py-0.5 text-[10px] font-bold leading-none ${
                              item.badgeTone === "danger"
                                ? "bg-rose-500 text-white"
                                : "bg-amber-400 text-slate-950"
                            }`}
                          >
                            {badgeVal > 99 ? "99+" : badgeVal}
                          </span>
                        )}
                      </Link>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </nav>

        <div className="border-t border-slate-800 p-3 text-xs">
          <div className="mb-2 flex items-center gap-2 text-emerald-400">
            <ShieldCheck className="h-4 w-4 shrink-0" />
            <span className="truncate">{t("offline_local")}</span>
          </div>
          <div className="rounded-md bg-slate-800/80 p-2.5">
            <div className="font-medium text-white truncate">{user.full_name}</div>
            <div className="text-[11px] text-slate-400 truncate">{user.email}</div>
            <div className="mt-1.5 flex flex-wrap gap-1">
              {user.roles.map((r) => (
                <span
                  key={r}
                  className="rounded bg-slate-700 px-1.5 py-0.5 text-[10px] uppercase tracking-wider text-slate-200"
                >
                  {r}
                </span>
              ))}
            </div>
          </div>
        </div>
      </aside>

      {/* Main content */}
      <div className="flex flex-1 flex-col min-w-0">
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between gap-4 border-b bg-white/95 px-4 backdrop-blur lg:px-6">
          <div className="flex items-center gap-3 min-w-0">
            <button
              className="rounded-md p-1.5 hover:bg-slate-100 lg:hidden"
              onClick={() => setSidebarOpen(true)}
              aria-label="Buka menu navigasi"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="flex items-center gap-2 text-sm truncate">
              <span className="text-muted-foreground hidden sm:inline">RAG-KMS</span>
              <span className="text-muted-foreground hidden sm:inline">/</span>
              <span className="font-semibold text-foreground truncate">{t(currentNav.key)}</span>
            </div>
          </div>

          <form onSubmit={handleGlobalSearch} className="hidden md:flex items-center max-w-sm flex-1">
            <div className="relative w-full">
              <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
              <Input
                ref={searchInputRef}
                value={globalQuery}
                onChange={(e) => setGlobalQuery(e.target.value)}
                placeholder={t("search_placeholder")}
                className="pl-8 pr-14 h-9 bg-slate-50"
              />
              <kbd className="pointer-events-none absolute right-2 top-2 rounded border bg-white px-1.5 py-0.5 font-mono text-[10px] text-slate-400">
                Ctrl+K
              </kbd>
            </div>
          </form>

          <div className="flex items-center gap-2">
            <Link href="/manual">
              <Button variant="outline" size="sm" title="Buka User Manual Live & Unduh PDF">
                <HelpCircle className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Manual</span>
              </Button>
            </Link>
            <Button
              variant="outline"
              size="sm"
              onClick={() => setLocale(locale === "id" ? "en" : "id")}
              title="Ubah bahasa antarmuka (ID / EN)"
            >
              {locale.toUpperCase()}
            </Button>
            <Button variant="ghost" size="sm" onClick={logout} title={t("logout")}>
              <LogOut className="h-4 w-4" />
              <span className="hidden sm:inline">{t("logout")}</span>
            </Button>
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-6 max-w-[1600px] w-full mx-auto">{children}</main>
      </div>
    </div>
  );
}

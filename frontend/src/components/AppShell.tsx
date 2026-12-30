"use client";

import React, { useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  BookOpen,
  CheckCircle2,
  Cpu,
  Database,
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
import { useApp } from "@/components/providers";
import { Badge, Button, Card, CardContent, Input } from "@/components/ui/primitives";

const NAV_ITEMS = [
  { href: "/", key: "menu_dashboard", icon: LayoutDashboard },
  { href: "/knowledge-bases", key: "menu_kb", icon: FolderKanban },
  { href: "/import", key: "menu_import", icon: Upload },
  { href: "/documents", key: "menu_documents", icon: FileText },
  { href: "/processing", key: "menu_processing", icon: Activity },
  { href: "/review", key: "menu_review", icon: BookOpen },
  { href: "/chunks", key: "menu_chunks", icon: Scissors },
  { href: "/metadata", key: "menu_metadata", icon: Tags },
  { href: "/embeddings", key: "menu_embeddings", icon: Cpu },
  { href: "/vectors", key: "menu_vectors", icon: Database },
  { href: "/retrieval", key: "menu_retrieval", icon: FileSearch },
  { href: "/quality", key: "menu_quality", icon: CheckCircle2 },
  { href: "/history", key: "menu_history", icon: History },
  { href: "/api-integration", key: "menu_api", icon: KeyRound },
  { href: "/users", key: "menu_users", icon: Users },
  { href: "/settings", key: "menu_settings", icon: Settings },
  { href: "/manual", key: "menu_manual", icon: HelpCircle },
];

function LoginView() {
  const { login, t } = useApp();
  const [email, setEmail] = useState("admin@ragkms.local");
  const [password, setPassword] = useState("Admin@RagKms2026!");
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
              <Input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
              />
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
            <div className="mb-1.5 font-semibold text-slate-800">Akun Development Seed:</div>
            <div className="grid grid-cols-2 gap-1.5">
              <button
                type="button"
                className="rounded border bg-white px-2 py-1 text-left hover:bg-blue-50"
                onClick={() => {
                  setEmail("admin@ragkms.local");
                  setPassword("Admin@RagKms2026!");
                }}
              >
                <div className="font-medium">Administrator</div>
                <div className="text-[11px] text-slate-500">admin@ragkms.local</div>
              </button>
              <button
                type="button"
                className="rounded border bg-white px-2 py-1 text-left hover:bg-blue-50"
                onClick={() => {
                  setEmail("operator@ragkms.local");
                  setPassword("Operator@RagKms2026!");
                }}
              >
                <div className="font-medium">Operator</div>
                <div className="text-[11px] text-slate-500">operator@ragkms.local</div>
              </button>
              <button
                type="button"
                className="rounded border bg-white px-2 py-1 text-left hover:bg-blue-50"
                onClick={() => {
                  setEmail("reviewer@ragkms.local");
                  setPassword("Reviewer@RagKms2026!");
                }}
              >
                <div className="font-medium">Reviewer</div>
                <div className="text-[11px] text-slate-500">reviewer@ragkms.local</div>
              </button>
              <button
                type="button"
                className="rounded border bg-white px-2 py-1 text-left hover:bg-blue-50"
                onClick={() => {
                  setEmail("developer@ragkms.local");
                  setPassword("Developer@RagKms2026!");
                }}
              >
                <div className="font-medium">Developer</div>
                <div className="text-[11px] text-slate-500">developer@ragkms.local</div>
              </button>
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

  const currentNav = NAV_ITEMS.find((item) => item.href === pathname) || NAV_ITEMS[0];

  const handleGlobalSearch = (e: React.FormEvent) => {
    e.preventDefault();
    if (globalQuery.trim()) {
      router.push(`/documents?q=${encodeURIComponent(globalQuery.trim())}`);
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
              <div className="mt-0.5 text-[10px] text-slate-400">Knowledge Platform</div>
            </div>
          </Link>
          <button
            className="lg:hidden text-slate-400 hover:text-white"
            onClick={() => setSidebarOpen(false)}
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-2.5 py-3 space-y-0.5">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setSidebarOpen(false)}
                className={`flex items-center gap-2.5 rounded-md px-3 py-2 text-xs font-medium transition-colors ${
                  active
                    ? "bg-primary text-white shadow-xs"
                    : "text-slate-300 hover:bg-slate-800 hover:text-white"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span className="truncate">{t(item.key)}</span>
              </Link>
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
                value={globalQuery}
                onChange={(e) => setGlobalQuery(e.target.value)}
                placeholder={t("search_placeholder")}
                className="pl-8 h-9 bg-slate-50"
              />
            </div>
          </form>

          <div className="flex items-center gap-2">
            <Link href="/manual">
              <Button variant="outline" size="sm" title="Buka User Manual Live & Unduh PDF">
                <HelpCircle className="h-4 w-4 text-primary" />
                <span className="hidden lg:inline">Manual &amp; PDF</span>
              </Button>
            </Link>
            <div className="flex rounded-md border bg-slate-50 p-0.5 text-xs">
              <button
                onClick={() => setLocale("id")}
                className={`rounded px-2 py-1 font-medium ${locale === "id" ? "bg-white shadow-xs text-primary" : "text-slate-600"}`}
              >
                ID
              </button>
              <button
                onClick={() => setLocale("en")}
                className={`rounded px-2 py-1 font-medium ${locale === "en" ? "bg-white shadow-xs text-primary" : "text-slate-600"}`}
              >
                EN
              </button>
            </div>
            <Badge variant="outline" className="hidden sm:inline-flex">
              v1.0
            </Badge>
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

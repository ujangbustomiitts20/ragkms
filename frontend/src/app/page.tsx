"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  ArrowRight,
  CheckCircle2,
  Database,
  FileText,
  FolderKanban,
  Scissors,
  Server,
  Sparkles,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useApp } from "@/components/providers";
import { Badge, Button, Card, CardContent, CardHeader, ProgressBar, StatusBadge } from "@/components/ui/primitives";

const WIZARD_STEPS = [
  { step: 1, title: "Pilih / Buat Knowledge Base", desc: "Buat KB dari 8 template (Peraturan, SOP, Akademik, Scan, dll.)", href: "/knowledge-bases" },
  { step: 2, title: "Upload Dokumen", desc: "Unggah PDF digital/scan, DOCX, XLSX, PPTX, gambar, folder, atau ZIP.", href: "/import" },
  { step: 3, title: "Pilih Template Pemrosesan", desc: "Sesuaikan mode otomatis/semi-otomatis, OCR, dan normalisasi.", href: "/knowledge-bases" },
  { step: 4, title: "Lengkapi Metadata", desc: "Isi judul, nomor dokumen, kategori, tag, dan custom metadata.", href: "/metadata" },
  { step: 5, title: "Proses Dokumen (24-Stage)", desc: "Pantau parsing, OCR selektif, dan analisis struktur secara real-time.", href: "/processing" },
  { step: 6, title: "Review Hasil Ekstraksi", desc: "Periksa & koreksi teks pada editor visual 3 panel (raw tetap aman).", href: "/review" },
  { step: 7, title: "Review Chunk", desc: "Periksa, gabung, pisah, atau bandingkan strategi chunking.", href: "/chunks" },
  { step: 8, title: "Simpan ke Vector Database", desc: "Hasilkan embedding dan indeks ke Qdrant staging collection.", href: "/vectors" },
  { step: 9, title: "Uji Retrieval", desc: "Uji Dense, BM25, dan Hybrid search + provenance tanpa chatbot.", href: "/retrieval" },
  { step: 10, title: "Publikasikan Knowledge Base", desc: "Validasi Quality Gate, approval reviewer, dan aktifkan Retrieval API.", href: "/knowledge-bases" },
];

export default function DashboardPage() {
  const { t } = useApp();
  const [selectedStep, setSelectedStep] = useState<number | null>(null);

  const statsQ = useQuery({
    queryKey: ["system-stats"],
    queryFn: () => apiFetch<any>("/system/stats"),
    refetchInterval: 10_000,
  });

  const healthQ = useQuery({
    queryKey: ["system-health"],
    queryFn: () => apiFetch<any>("/system/health"),
    refetchInterval: 15_000,
  });

  const stats = statsQ.data;
  const health = healthQ.data;

  // Auto-detect real completed milestones from live stats
  const stepDoneMap: Record<number, boolean> = {
    1: (stats?.knowledge_bases_total ?? 0) > 0,
    2: (stats?.documents_total ?? 0) > 0,
    3: (stats?.knowledge_bases_total ?? 0) > 0,
    4: (stats?.documents_total ?? 0) > 0,
    5: (stats?.documents_total ?? 0) > 0 && (stats?.active_jobs ?? 0) === 0,
    6: (stats?.documents_total ?? 0) > 0 && (stats?.documents_needing_review ?? 0) === 0,
    7: (stats?.chunks_total ?? 0) > 0 && (stats?.chunks_stale ?? 0) === 0,
    8: (stats?.vectors_total ?? 0) > 0,
    9: (stats?.vectors_total ?? 0) > 0,
    10: (stats?.knowledge_bases_published ?? 0) > 0,
  };
  const completedCount = Object.values(stepDoneMap).filter(Boolean).length;
  const firstPendingStep = WIZARD_STEPS.find((w) => !stepDoneMap[w.step])?.step ?? 10;
  const activeStep = selectedStep ?? firstPendingStep;

  const statCards = [
    { label: "Knowledge Base", value: stats?.knowledge_bases_total ?? 0, sub: `${stats?.knowledge_bases_published ?? 0} Published`, icon: FolderKanban, href: "/knowledge-bases" },
    { label: "Total Dokumen", value: stats?.documents_total ?? 0, sub: `${stats?.documents_needing_review ?? 0} Perlu Review`, icon: FileText, href: "/documents" },
    { label: "Total Chunk", value: stats?.chunks_total ?? 0, sub: `${stats?.chunks_stale ?? 0} Stale`, icon: Scissors, href: "/chunks" },
    { label: "Vector Points (Qdrant)", value: stats?.vectors_total ?? 0, sub: `${stats?.active_embedding_models ?? 0} Embedding Models`, icon: Database, href: "/vectors" },
    { label: "Job Aktif / Gagal", value: stats?.active_jobs ?? 0, sub: `${stats?.failed_jobs ?? 0} Gagal · ${stats?.pending_approvals ?? 0} Approval`, icon: Activity, href: "/processing" },
  ];

  return (
    <div className="space-y-6">
      {/* Top KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        {statCards.map((c) => {
          const Icon = c.icon;
          return (
            <Link key={c.label} href={c.href}>
              <Card className="transition hover:border-primary/50 hover:shadow-md h-full">
                <CardContent className="p-4">
                  <div className="flex items-center justify-between text-muted-foreground">
                    <span className="text-xs font-medium">{c.label}</span>
                    <Icon className="h-4 w-4 text-primary" />
                  </div>
                  <div className="mt-2 text-2xl font-bold">{c.value}</div>
                  <div className="mt-1 text-xs text-muted-foreground">{c.sub}</div>
                </CardContent>
              </Card>
            </Link>
          );
        })}
      </div>

      {/* 10-Step Operator Onboarding Wizard */}
      <Card>
        <CardHeader
          title={
            <span className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-primary" />
              {t("wizard_title")}
            </span>
          }
          description={t("wizard_desc")}
          action={
            <div className="flex items-center gap-2">
              <Badge variant={completedCount === 10 ? "success" : "info"}>
                {completedCount}/10 Selesai
              </Badge>
              <Badge variant="outline">Aktif: Langkah {activeStep}</Badge>
            </div>
          }
        />
        <CardContent className="space-y-4">
          <ProgressBar value={completedCount * 10} />
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
            {WIZARD_STEPS.map((w) => {
              const isCurrent = w.step === activeStep;
              const isDone = Boolean(stepDoneMap[w.step]);
              return (
                <div
                  key={w.step}
                  onClick={() => setSelectedStep(w.step)}
                  className={`cursor-pointer rounded-lg border p-3 transition ${
                    isCurrent
                      ? "border-primary bg-blue-50/70 ring-1 ring-primary"
                      : isDone
                      ? "border-emerald-200 bg-emerald-50/40 hover:bg-emerald-50/70"
                      : "bg-white hover:bg-slate-50"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span
                      className={`inline-flex h-5 w-5 items-center justify-center rounded-full text-[11px] font-bold ${
                        isDone ? "bg-emerald-600 text-white" : "bg-primary/10 text-primary"
                      }`}
                    >
                      {isDone ? "✓" : w.step}
                    </span>
                    <Link
                      href={w.href}
                      className="text-xs font-medium text-primary hover:underline inline-flex items-center gap-0.5"
                    >
                      Buka <ArrowRight className="h-3 w-3" />
                    </Link>
                  </div>
                  <div className="mt-2 text-xs font-semibold text-slate-900">{w.title}</div>
                  <p className="mt-1 text-[11px] leading-relaxed text-muted-foreground">{w.desc}</p>
                </div>
              );
            })}
          </div>
          <div className="flex items-center justify-between pt-2">
            <Button
              variant="outline"
              size="sm"
              disabled={activeStep <= 1}
              onClick={() => setSelectedStep(Math.max(1, activeStep - 1))}
            >
              Sebelumnya
            </Button>
            <Link href={WIZARD_STEPS[activeStep - 1].href}>
              <Button size="sm">
                Jalankan Langkah {activeStep}: {WIZARD_STEPS[activeStep - 1].title}
                <ArrowRight className="h-3.5 w-3.5" />
              </Button>
            </Link>
            <Button
              variant="outline"
              size="sm"
              disabled={activeStep >= 10}
              onClick={() => setSelectedStep(Math.min(10, activeStep + 1))}
            >
              Berikutnya
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* Live Infrastructure & Services Status */}
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader
            title={
              <span className="flex items-center gap-2">
                <Server className="h-4 w-4 text-primary" />
                Status Layanan & Infrastruktur Lokal
              </span>
            }
            action={<StatusBadge status={health?.status} />}
          />
          <CardContent className="space-y-3 text-sm">
            {health ? (
              <>
                <div className="grid grid-cols-2 gap-3 text-xs">
                  <div className="rounded-lg border p-3">
                    <div className="text-muted-foreground">Database</div>
                    <div className="mt-1 font-semibold">
                      {health.services.database.dialect.toUpperCase()} —{" "}
                      {health.services.database.ok ? "Terhubung" : "Error"}
                    </div>
                  </div>
                  <div className="rounded-lg border p-3">
                    <div className="text-muted-foreground">Vector DB (Default)</div>
                    <div className="mt-1 font-semibold">
                      Qdrant ({health.services.vector_db.mode}) —{" "}
                      {health.services.vector_db.ok ? `${health.services.vector_db.collection_count} Collections` : "Error"}
                    </div>
                  </div>
                  <div className="rounded-lg border p-3">
                    <div className="text-muted-foreground">Object Storage</div>
                    <div className="mt-1 font-semibold">
                      {health.services.storage.backend.toUpperCase()} ({health.services.storage.status})
                    </div>
                  </div>
                  <div className="rounded-lg border p-3">
                    <div className="text-muted-foreground">Privasi & Cloud AI</div>
                    <div className="mt-1 font-semibold">
                      Offline: {health.offline_mode ? "Aktif" : "Nonaktif"} · Cloud AI:{" "}
                      {health.cloud_ai_enabled ? "Diizinkan" : "Dinonaktifkan"}
                    </div>
                  </div>
                </div>
                <div className="rounded-lg border p-3 text-xs">
                  <div className="font-medium mb-1.5">OCR & Converter Runtime:</div>
                  <div className="flex flex-wrap gap-2">
                    {health.services.ocr_engines?.map((e: any) => (
                      <Badge key={e.engine} variant={e.available ? "success" : "outline"}>
                        {e.engine}: {e.available ? "Tersedia" : "Tidak Terpasang"}
                      </Badge>
                    ))}
                    <Badge variant={health.services.libreoffice_converter ? "success" : "outline"}>
                      LibreOffice: {health.services.libreoffice_converter ? "Tersedia" : "Tidak Terpasang"}
                    </Badge>
                  </div>
                </div>
              </>
            ) : (
              <div className="text-xs text-muted-foreground">{t("loading")}</div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader
            title={
              <span className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-primary" />
                Telemetri Resource Server
              </span>
            }
          />
          <CardContent className="space-y-4 text-xs">
            {health?.telemetry ? (
              <>
                <div>
                  <div className="mb-1 flex justify-between">
                    <span>CPU Usage ({health.telemetry.cpu_cores} cores)</span>
                    <span className="font-semibold">{health.telemetry.cpu_percent}%</span>
                  </div>
                  <ProgressBar value={health.telemetry.cpu_percent} />
                </div>
                <div>
                  <div className="mb-1 flex justify-between">
                    <span>RAM Usage</span>
                    <span className="font-semibold">
                      {health.telemetry.ram_used_gb} / {health.telemetry.ram_total_gb} GB ({health.telemetry.ram_percent}%)
                    </span>
                  </div>
                  <ProgressBar value={health.telemetry.ram_percent} />
                </div>
                <div>
                  <div className="mb-1 flex justify-between">
                    <span>Disk Usage</span>
                    <span className="font-semibold">
                      {health.telemetry.disk_used_gb} / {health.telemetry.disk_total_gb} GB ({health.telemetry.disk_percent}%)
                    </span>
                  </div>
                  <ProgressBar value={health.telemetry.disk_percent} />
                </div>
                <div className="rounded-lg border bg-slate-50 p-3 flex items-center justify-between">
                  <div>
                    <div className="font-medium">GPU / Accelerator</div>
                    <div className="text-muted-foreground">{health.telemetry.gpu?.detail}</div>
                  </div>
                  <Badge variant={health.telemetry.gpu?.available ? "success" : "info"}>
                    Worker: {health.telemetry.worker_mode}
                  </Badge>
                </div>
              </>
            ) : (
              <div className="text-muted-foreground">{t("loading")}</div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

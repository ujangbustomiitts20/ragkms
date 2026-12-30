"use client";

import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArchiveRestore, Clock, Download, HardDriveDownload, Save, ShieldCheck } from "lucide-react";
import { apiFetch, buildAuthedUrl } from "@/lib/api";
import { useApp } from "@/components/providers";
import { Badge, Button, Card, CardContent, CardHeader, ConfirmDialog, Input } from "@/components/ui/primitives";

export default function SettingsPage() {
  const { notify, t } = useApp();
  const qc = useQueryClient();

  const [values, setValues] = useState<Record<string, any>>({});
  const [backupScheduleCron, setBackupScheduleCron] = useState("0 2 * * *");
  const [backupRetentionDays, setBackupRetentionDays] = useState(14);
  const [restoreTarget, setRestoreTarget] = useState<any | null>(null);

  const settingsQ = useQuery({
    queryKey: ["system-settings"],
    queryFn: () => apiFetch<any[]>("/settings"),
  });

  const backupsQ = useQuery({
    queryKey: ["backups"],
    queryFn: () => apiFetch<any[]>("/backups"),
  });

  useEffect(() => {
    if (settingsQ.data) {
      const map: Record<string, any> = {};
      settingsQ.data.forEach((s) => {
        map[s.key] = s.value;
      });
      setValues(map);
      if (typeof map.backup_schedule_cron === "string") setBackupScheduleCron(map.backup_schedule_cron);
      if (typeof map.backup_retention_days === "number") setBackupRetentionDays(map.backup_retention_days);
    }
  }, [settingsQ.data]);

  const saveSettingsMut = useMutation({
    mutationFn: () =>
      apiFetch("/settings", {
        method: "PUT",
        body: JSON.stringify({
          ...values,
          backup_schedule_cron: backupScheduleCron,
          backup_retention_days: Number(backupRetentionDays),
        }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["system-settings"] });
      notify("Pengaturan sistem & kebijakan jadwal backup disimpan.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const createBackupMut = useMutation({
    mutationFn: () => apiFetch("/backups?label=manual", { method: "POST" }),
    onSuccess: (res: any) => {
      qc.invalidateQueries({ queryKey: ["backups"] });
      notify(`Backup '${res.backup_id}' berhasil dibuat.`, "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const verifyBackupMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/backups/${id}/verify`, { method: "POST" }),
    onSuccess: (res: any) =>
      notify(
        `Verifikasi backup '${res.backup_id}': ${res.verified ? "VALID (SHA-256 cocok)" : "CORRUPT"}`,
        res.verified ? "success" : "error"
      ),
    onError: (e: any) => notify(e.message, "error"),
  });

  const restoreBackupMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/backups/${id}/restore`, { method: "POST" }),
    onSuccess: (res: any) => {
      setRestoreTarget(null);
      notify(`Restore '${res.backup_id}' selesai (${res.restored_components.join(", ")}).`, "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold">{t("settings_title")}</h1>
        <p className="text-xs text-muted-foreground">{t("settings_subtitle")}</p>
      </div>

      <Card>
        <CardHeader
          title="Pengaturan Sistem, Privasi & Jadwal Backup"
          action={
            <Button size="sm" onClick={() => saveSettingsMut.mutate()} disabled={saveSettingsMut.isPending}>
              <Save className="h-3.5 w-3.5" /> Simpan Pengaturan
            </Button>
          }
        />
        <CardContent className="space-y-3 text-xs">
          {(settingsQ.data || [])
            .filter((s) => s.key !== "backup_schedule_cron" && s.key !== "backup_retention_days")
            .map((s) => (
              <div key={s.key} className="grid gap-2 sm:grid-cols-3 items-center border-b pb-3">
                <div>
                  <div className="font-semibold font-mono">{s.key}</div>
                  <div className="text-[11px] text-muted-foreground">{s.description}</div>
                </div>
                <div className="sm:col-span-2">
                  {typeof values[s.key] === "boolean" ? (
                    <label className="inline-flex items-center gap-2 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={Boolean(values[s.key])}
                        onChange={(e) => setValues((p) => ({ ...p, [s.key]: e.target.checked }))}
                      />
                      <span>{values[s.key] ? "Aktif" : "Nonaktif"}</span>
                    </label>
                  ) : (
                    <Input
                      value={String(values[s.key] ?? "")}
                      onChange={(e) => {
                        const raw = e.target.value;
                        const parsed = typeof s.value === "number" ? Number(raw) : raw;
                        setValues((p) => ({ ...p, [s.key]: parsed }));
                      }}
                    />
                  )}
                </div>
              </div>
            ))}

          {/* Scheduled Backup Policy UI */}
          <div className="rounded-lg border bg-slate-50 p-3 space-y-2">
            <div className="font-semibold flex items-center gap-1.5 text-slate-800">
              <Clock className="h-3.5 w-3.5 text-primary" /> Kebijakan Backup Terjadwal (Celery Beat)
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block font-medium">Jadwal Cron (UTC)</label>
                <Input value={backupScheduleCron} onChange={(e) => setBackupScheduleCron(e.target.value)} placeholder="0 2 * * *" />
              </div>
              <div>
                <label className="mb-1 block font-medium">Retensi Arsip Backup (Hari)</label>
                <Input
                  type="number"
                  min={1}
                  max={365}
                  value={backupRetentionDays}
                  onChange={(e) => setBackupRetentionDays(Number(e.target.value))}
                />
              </div>
            </div>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader
          title="Backup & Recovery"
          description="Mencakup Database, file asli, intermediate JSON, chunks, konfigurasi, dan Qdrant local snapshot dengan verifikasi SHA-256."
          action={
            <Button size="sm" onClick={() => createBackupMut.mutate()} disabled={createBackupMut.isPending}>
              <HardDriveDownload className="h-3.5 w-3.5" /> Buat Backup Sekarang
            </Button>
          }
        />
        <CardContent className="space-y-2 text-xs">
          {(backupsQ.data || []).map((b) => (
            <div key={b.backup_id} className="flex flex-wrap items-center justify-between gap-2 rounded border p-3">
              <div>
                <div className="font-semibold font-mono">{b.backup_id}</div>
                <div className="text-[11px] text-muted-foreground">
                  {b.created_at} · KB: {b.counts?.knowledge_bases ?? 0} · Dok: {b.counts?.documents ?? 0} · Chunk: {b.counts?.chunks ?? 0}
                </div>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant="outline">{Object.keys(b.files || {}).length} arsip</Badge>
                <a href={buildAuthedUrl(`/backups/${b.backup_id}/download`)} target="_blank" rel="noreferrer">
                  <Button size="sm" variant="outline">
                    <Download className="h-3.5 w-3.5" /> Unduh (.tar.gz)
                  </Button>
                </a>
                <Button size="sm" variant="outline" onClick={() => verifyBackupMut.mutate(b.backup_id)}>
                  <ShieldCheck className="h-3.5 w-3.5" /> Verifikasi
                </Button>
                <Button size="sm" variant="destructive" onClick={() => setRestoreTarget(b)}>
                  <ArchiveRestore className="h-3.5 w-3.5" /> Restore
                </Button>
              </div>
            </div>
          ))}
          {(backupsQ.data || []).length === 0 && (
            <p className="text-muted-foreground">Belum ada backup tersimpan.</p>
          )}
        </CardContent>
      </Card>

      <ConfirmDialog
        open={!!restoreTarget}
        title="Pulihkan Sistem dari Backup?"
        description={`Sistem akan memverifikasi SHA-256 terlebih dahulu lalu memulihkan database, storage dokumen, dan index lokal dari snapshot '${restoreTarget?.backup_id || ""}'.`}
        confirmLabel="Ya, Jalankan Restore"
        busy={restoreBackupMut.isPending}
        onCancel={() => setRestoreTarget(null)}
        onConfirm={() => restoreTarget && restoreBackupMut.mutate(restoreTarget.backup_id)}
      />
    </div>
  );
}

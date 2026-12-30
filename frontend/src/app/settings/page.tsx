"use client";

import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArchiveRestore, HardDriveDownload, Save, ShieldCheck } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useApp } from "@/components/providers";
import { Badge, Button, Card, CardContent, CardHeader, Input } from "@/components/ui/primitives";

export default function SettingsPage() {
  const { notify } = useApp();
  const qc = useQueryClient();

  const [values, setValues] = useState<Record<string, any>>({});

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
    }
  }, [settingsQ.data]);

  const saveSettingsMut = useMutation({
    mutationFn: () =>
      apiFetch("/settings", { method: "PUT", body: JSON.stringify(values) }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["system-settings"] });
      notify("Pengaturan sistem disimpan.", "success");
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
    onSuccess: (res: any) => notify(`Verifikasi backup '${res.backup_id}': ${res.verified ? "VALID (SHA-256 cocok)" : "CORRUPT"}`, res.verified ? "success" : "error"),
    onError: (e: any) => notify(e.message, "error"),
  });

  const restoreBackupMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/backups/${id}/restore`, { method: "POST" }),
    onSuccess: (res: any) => notify(`Restore '${res.backup_id}' selesai (${res.restored_components.join(", ")}).`, "success"),
    onError: (e: any) => notify(e.message, "error"),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold">Settings, Privacy & Backup / Recovery</h1>
        <p className="text-xs text-muted-foreground">
          Konfigurasi mode lokal/offline, kunci pengiriman data ke cloud AI, ambang batas Quality Gate, serta backup & restore terverifikasi.
        </p>
      </div>

      <Card>
        <CardHeader
          title="Pengaturan Sistem & Privasi"
          action={
            <Button size="sm" onClick={() => saveSettingsMut.mutate()} disabled={saveSettingsMut.isPending}>
              <Save className="h-3.5 w-3.5" /> Simpan Pengaturan
            </Button>
          }
        />
        <CardContent className="space-y-3 text-xs">
          {(settingsQ.data || []).map((s) => (
            <div key={s.key} className="grid gap-2 sm:grid-cols-3 items-center border-b pb-3 last:border-0">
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
              <div className="flex items-center gap-2">
                <Badge variant="outline">{Object.keys(b.files || {}).length} arsip</Badge>
                <Button size="sm" variant="outline" onClick={() => verifyBackupMut.mutate(b.backup_id)}>
                  <ShieldCheck className="h-3.5 w-3.5" /> Verifikasi
                </Button>
                <Button
                  size="sm"
                  variant="destructive"
                  onClick={() => {
                    if (confirm(`Pulihkan sistem dari backup '${b.backup_id}'?`)) {
                      restoreBackupMut.mutate(b.backup_id);
                    }
                  }}
                >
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
    </div>
  );
}

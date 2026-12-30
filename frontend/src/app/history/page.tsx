"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, X } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useApp } from "@/components/providers";
import { Button, Card, CardContent, StatusBadge } from "@/components/ui/primitives";

export default function HistoryPage() {
  const { notify } = useApp();
  const qc = useQueryClient();
  const [tab, setTab] = useState<"audit" | "approvals" | "jobs">("approvals");

  const auditQ = useQuery({ queryKey: ["audit-logs"], queryFn: () => apiFetch<any[]>("/audit-logs?limit=100") });
  const approvalsQ = useQuery({ queryKey: ["approvals"], queryFn: () => apiFetch<any[]>("/approvals") });
  const jobsQ = useQuery({ queryKey: ["jobs-hist"], queryFn: () => apiFetch<any>("/jobs?limit=100") });

  const decideMut = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: "approved" | "rejected" }) =>
      apiFetch(`/approvals/${id}/decide`, {
        method: "POST",
        body: JSON.stringify({ decision, notes: `Diputuskan via GUI (${decision})` }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["approvals"] });
      notify("Keputusan approval berhasil disimpan.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-bold">Processing History, Approvals & Audit Trail</h1>
        <p className="text-xs text-muted-foreground">
          Persetujuan Reviewer, riwayat eksekusi pipeline, dan jejak audit lengkap seluruh aksi pengguna.
        </p>
      </div>

      <div className="flex gap-2">
        {[
          { id: "approvals", label: `Approval Workflow (${(approvalsQ.data || []).length})` },
          { id: "jobs", label: `Riwayat Jobs (${(jobsQ.data?.items || []).length})` },
          { id: "audit", label: `Audit Logs (${(auditQ.data || []).length})` },
        ].map((t) => (
          <Button key={t.id} size="sm" variant={tab === t.id ? "primary" : "outline"} onClick={() => setTab(t.id as any)}>
            {t.label}
          </Button>
        ))}
      </div>

      {tab === "approvals" && (
        <Card>
          <CardContent className="p-0 overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b bg-slate-50 text-left text-muted-foreground">
                  <th className="p-3">Target</th>
                  <th className="p-3">Policy</th>
                  <th className="p-3">Status</th>
                  <th className="p-3">Catatan</th>
                  <th className="p-3 text-right">Keputusan Reviewer</th>
                </tr>
              </thead>
              <tbody>
                {(approvalsQ.data || []).map((a) => (
                  <tr key={a.id} className="border-b last:border-0">
                    <td className="p-3 font-mono">{a.target_type}: {a.target_id.slice(0, 8)}</td>
                    <td className="p-3">{a.policy}</td>
                    <td className="p-3"><StatusBadge status={a.decision} /></td>
                    <td className="p-3 text-muted-foreground">{a.notes || "-"}</td>
                    <td className="p-3 text-right space-x-1.5">
                      {a.decision === "pending" && (
                        <>
                          <Button size="sm" onClick={() => decideMut.mutate({ id: a.id, decision: "approved" })}>
                            <Check className="h-3 w-3" /> Setujui
                          </Button>
                          <Button size="sm" variant="destructive" onClick={() => decideMut.mutate({ id: a.id, decision: "rejected" })}>
                            <X className="h-3 w-3" /> Tolak
                          </Button>
                        </>
                      )}
                    </td>
                  </tr>
                ))}
                {(approvalsQ.data || []).length === 0 && (
                  <tr><td colSpan={5} className="p-8 text-center text-muted-foreground">Belum ada permintaan approval.</td></tr>
                )}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}

      {tab === "jobs" && (
        <Card>
          <CardContent className="p-0 overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b bg-slate-50 text-left text-muted-foreground">
                  <th className="p-3">Dokumen</th>
                  <th className="p-3">Mode</th>
                  <th className="p-3">Stage</th>
                  <th className="p-3">Progress</th>
                  <th className="p-3">Status</th>
                  <th className="p-3">Durasi</th>
                </tr>
              </thead>
              <tbody>
                {(jobsQ.data?.items || []).map((j: any) => (
                  <tr key={j.id} className="border-b last:border-0">
                    <td className="p-3 font-medium">{j.filename || j.id.slice(0, 8)}</td>
                    <td className="p-3">{j.mode}</td>
                    <td className="p-3">{j.current_stage_number}/24 ({j.current_stage_name})</td>
                    <td className="p-3">{j.progress_percent}%</td>
                    <td className="p-3"><StatusBadge status={j.status} /></td>
                    <td className="p-3">{j.duration_ms != null ? `${j.duration_ms} ms` : "-"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}

      {tab === "audit" && (
        <Card>
          <CardContent className="p-0 overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b bg-slate-50 text-left text-muted-foreground">
                  <th className="p-3">Waktu (UTC)</th>
                  <th className="p-3">Aksi</th>
                  <th className="p-3">Resource</th>
                  <th className="p-3">Detail</th>
                </tr>
              </thead>
              <tbody>
                {(auditQ.data || []).map((l) => (
                  <tr key={l.id} className="border-b last:border-0">
                    <td className="p-3 font-mono text-[11px]">{l.created_at}</td>
                    <td className="p-3 font-semibold">{l.action}</td>
                    <td className="p-3">{l.resource_type} ({l.resource_id ? l.resource_id.slice(0, 8) : "-"})</td>
                    <td className="p-3 font-mono text-[11px] text-muted-foreground">{JSON.stringify(l.details)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}
    </div>
  );
}

"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Download, Search, X } from "lucide-react";
import { apiFetch, buildAuthedUrl } from "@/lib/api";
import { useApp } from "@/components/providers";
import {
  Button,
  Card,
  CardContent,
  EmptyState,
  Input,
  Modal,
  Select,
  Skeleton,
  StatusBadge,
  Textarea,
} from "@/components/ui/primitives";

export default function HistoryPage() {
  const { notify, t } = useApp();
  const qc = useQueryClient();
  const [tab, setTab] = useState<"approvals" | "jobs" | "audit">("approvals");

  // Reviewer decision modal state
  const [decisionTarget, setDecisionTarget] = useState<{ item: any; decision: "approved" | "rejected" } | null>(null);
  const [decisionNotes, setDecisionNotes] = useState("");

  // Audit & Job filter state
  const [auditSearch, setAuditSearch] = useState("");
  const [auditResource, setAuditResource] = useState("");
  const [jobSearch, setJobSearch] = useState("");

  const auditQ = useQuery({
    queryKey: ["audit-logs", auditSearch, auditResource],
    queryFn: () => {
      const p = new URLSearchParams({ limit: "200" });
      if (auditSearch.trim()) p.set("q", auditSearch.trim());
      if (auditResource) p.set("resource_type", auditResource);
      return apiFetch<any[]>(`/audit-logs?${p.toString()}`);
    },
  });
  const approvalsQ = useQuery({ queryKey: ["approvals"], queryFn: () => apiFetch<any[]>("/approvals") });
  const jobsQ = useQuery({ queryKey: ["jobs-hist"], queryFn: () => apiFetch<any>("/jobs?limit=150") });

  const decideMut = useMutation({
    mutationFn: ({ id, decision, notes }: { id: string; decision: "approved" | "rejected"; notes: string }) =>
      apiFetch(`/approvals/${id}/decide`, {
        method: "POST",
        body: JSON.stringify({
          decision,
          notes: notes.trim() || `Diputuskan via GUI (${decision})`,
        }),
      }),
    onSuccess: () => {
      setDecisionTarget(null);
      setDecisionNotes("");
      qc.invalidateQueries({ queryKey: ["approvals"] });
      qc.invalidateQueries({ queryKey: ["system-stats"] });
      notify("Keputusan approval beserta catatan Reviewer berhasil disimpan.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const filteredJobs = (jobsQ.data?.items || []).filter((j: any) => {
    if (!jobSearch.trim()) return true;
    const kw = jobSearch.trim().toLowerCase();
    return (
      String(j.filename || "").toLowerCase().includes(kw) ||
      String(j.status || "").toLowerCase().includes(kw) ||
      String(j.current_stage_name || "").toLowerCase().includes(kw)
    );
  });

  const exportCsvUrl = (() => {
    const p = new URLSearchParams();
    if (auditResource) p.set("resource_type", auditResource);
    const qs = p.toString();
    return buildAuthedUrl(`/audit-logs/export${qs ? `?${qs}` : ""}`);
  })();

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-bold">{t("history_title")}</h1>
        <p className="text-xs text-muted-foreground">{t("history_subtitle")}</p>
      </div>

      <div className="flex flex-wrap gap-2">
        {[
          { id: "approvals", label: `Approval Workflow (${(approvalsQ.data || []).length})` },
          { id: "jobs", label: `Riwayat Jobs (${(jobsQ.data?.items || []).length})` },
          { id: "audit", label: `Audit Logs (${(auditQ.data || []).length})` },
        ].map((item) => (
          <Button key={item.id} size="sm" variant={tab === item.id ? "primary" : "outline"} onClick={() => setTab(item.id as any)}>
            {item.label}
          </Button>
        ))}
      </div>

      {tab === "approvals" && (
        <Card>
          <CardContent className="p-0 overflow-x-auto">
            {approvalsQ.isLoading ? (
              <div className="p-4 space-y-2">
                <Skeleton className="h-8 w-full" />
                <Skeleton className="h-8 w-full" />
              </div>
            ) : (approvalsQ.data || []).length === 0 ? (
              <div className="p-6">
                <EmptyState
                  title="Belum ada permintaan approval"
                  description="Operator dapat mengajukan publikasi Knowledge Base dari halaman Knowledge Base."
                />
              </div>
            ) : (
              <table className="w-full text-xs">
                <thead>
                  <tr className="border-b bg-slate-50 text-left text-muted-foreground">
                    <th className="p-3">Target & Knowledge Base</th>
                    <th className="p-3">Policy</th>
                    <th className="p-3">Status</th>
                    <th className="p-3">Catatan Pengajuan / Reviewer</th>
                    <th className="p-3 text-right">Keputusan Reviewer</th>
                  </tr>
                </thead>
                <tbody>
                  {(approvalsQ.data || []).map((a) => (
                    <tr key={a.id} className="border-b last:border-0 hover:bg-slate-50/70">
                      <td className="p-3">
                        <div className="font-semibold text-slate-900">{a.target_name || a.target_id.slice(0, 8)}</div>
                        <div className="text-[11px] text-muted-foreground">
                          {a.target_type} · {a.kb_name || a.knowledge_base_id.slice(0, 8)}
                        </div>
                      </td>
                      <td className="p-3">{a.policy}</td>
                      <td className="p-3"><StatusBadge status={a.decision} /></td>
                      <td className="p-3 text-muted-foreground max-w-xs">{a.notes || "-"}</td>
                      <td className="p-3 text-right space-x-1.5">
                        {a.decision === "pending" ? (
                          <>
                            <Button
                              size="sm"
                              onClick={() => {
                                setDecisionTarget({ item: a, decision: "approved" });
                                setDecisionNotes("Validasi OCR, chunk, dan retrieval telah lulus pemeriksaan.");
                              }}
                            >
                              <Check className="h-3 w-3" /> Setujui
                            </Button>
                            <Button
                              size="sm"
                              variant="destructive"
                              onClick={() => {
                                setDecisionTarget({ item: a, decision: "rejected" });
                                setDecisionNotes("");
                              }}
                            >
                              <X className="h-3 w-3" /> Tolak
                            </Button>
                          </>
                        ) : (
                          <span className="text-[11px] text-muted-foreground">
                            {a.decided_at ? new Date(a.decided_at).toLocaleString("id-ID") : "Selesai"}
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </CardContent>
        </Card>
      )}

      {tab === "jobs" && (
        <Card>
          <CardContent className="p-4 space-y-3">
            <div className="relative max-w-sm">
              <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
              <Input
                value={jobSearch}
                onChange={(e) => setJobSearch(e.target.value)}
                placeholder="Filter nama berkas, stage, atau status..."
                className="pl-8"
              />
            </div>
            <div className="overflow-x-auto border rounded-lg">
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
                  {filteredJobs.map((j: any) => (
                    <tr key={j.id} className="border-b last:border-0">
                      <td className="p-3 font-medium">{j.filename || j.id.slice(0, 8)}</td>
                      <td className="p-3">{j.mode}</td>
                      <td className="p-3">{j.current_stage_number}/24 ({j.current_stage_name})</td>
                      <td className="p-3">{j.progress_percent}%</td>
                      <td className="p-3"><StatusBadge status={j.status} /></td>
                      <td className="p-3">{j.duration_ms != null ? `${j.duration_ms} ms` : "-"}</td>
                    </tr>
                  ))}
                  {filteredJobs.length === 0 && (
                    <tr><td colSpan={6} className="p-6 text-center text-muted-foreground">Tidak ada riwayat job yang cocok.</td></tr>
                  )}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}

      {tab === "audit" && (
        <Card>
          <CardContent className="p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2 flex-1">
                <div className="relative max-w-xs flex-1">
                  <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
                  <Input
                    value={auditSearch}
                    onChange={(e) => setAuditSearch(e.target.value)}
                    placeholder="Cari aksi atau resource ID..."
                    className="pl-8"
                  />
                </div>
                <Select value={auditResource} onChange={(e) => setAuditResource(e.target.value)} className="w-48">
                  <option value="">Semua Resource</option>
                  <option value="knowledge_base">knowledge_base</option>
                  <option value="document">document</option>
                  <option value="approval">approval</option>
                  <option value="api_key">api_key</option>
                  <option value="webhook">webhook</option>
                  <option value="embedding_model">embedding_model</option>
                  <option value="backup">backup</option>
                  <option value="user">user</option>
                </Select>
              </div>
              <a href={exportCsvUrl} target="_blank" rel="noreferrer">
                <Button size="sm" variant="outline">
                  <Download className="h-3.5 w-3.5" /> Export Audit CSV
                </Button>
              </a>
            </div>
            <div className="overflow-x-auto border rounded-lg">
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
                      <td className="p-3 font-mono text-[11px] whitespace-nowrap">{l.created_at}</td>
                      <td className="p-3 font-semibold">{l.action}</td>
                      <td className="p-3">{l.resource_type} ({l.resource_id ? l.resource_id.slice(0, 8) : "-"})</td>
                      <td className="p-3 font-mono text-[11px] text-muted-foreground">{JSON.stringify(l.details)}</td>
                    </tr>
                  ))}
                  {(auditQ.data || []).length === 0 && (
                    <tr><td colSpan={4} className="p-6 text-center text-muted-foreground">Tidak ada audit log yang cocok.</td></tr>
                  )}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Reviewer Decision Notes Modal */}
      <Modal
        open={!!decisionTarget}
        title={
          decisionTarget?.decision === "approved"
            ? `Setujui Permintaan — ${decisionTarget?.item?.target_name || ""}`
            : `Tolak Permintaan — ${decisionTarget?.item?.target_name || ""}`
        }
        onClose={() => setDecisionTarget(null)}
      >
        {decisionTarget && (
          <div className="space-y-4 text-xs">
            <div className="rounded-lg border bg-slate-50 p-3">
              <div><strong>Target:</strong> {decisionTarget.item.target_name} ({decisionTarget.item.target_type})</div>
              <div><strong>Knowledge Base:</strong> {decisionTarget.item.kb_name || decisionTarget.item.knowledge_base_id}</div>
              <div><strong>Policy:</strong> {decisionTarget.item.policy}</div>
            </div>
            <div>
              <label className="mb-1 block font-medium">
                {decisionTarget.decision === "rejected"
                  ? "Alasan Penolakan (Wajib Diisi untuk Panduan Perbaikan Operator) *"
                  : "Catatan Persetujuan Reviewer"}
              </label>
              <Textarea
                rows={4}
                value={decisionNotes}
                onChange={(e) => setDecisionNotes(e.target.value)}
                placeholder={
                  decisionTarget.decision === "rejected"
                    ? "Misal: Halaman 4 hasil OCR masih terpotong, mohon lakukan Re-OCR dan perbaiki Pasal 5."
                    : "Catatan hasil pemeriksaan..."
                }
              />
            </div>
            <div className="flex justify-end gap-2">
              <Button variant="outline" onClick={() => setDecisionTarget(null)}>Batal</Button>
              <Button
                variant={decisionTarget.decision === "rejected" ? "destructive" : "primary"}
                disabled={
                  decideMut.isPending ||
                  (decisionTarget.decision === "rejected" && decisionNotes.trim().length < 3)
                }
                onClick={() =>
                  decideMut.mutate({
                    id: decisionTarget.item.id,
                    decision: decisionTarget.decision,
                    notes: decisionNotes,
                  })
                }
              >
                {decisionTarget.decision === "approved" ? "Konfirmasi Setujui" : "Konfirmasi Tolak"}
              </Button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}

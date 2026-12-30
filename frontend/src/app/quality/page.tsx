"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Play, Plus, RefreshCw, ShieldAlert } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useApp } from "@/components/providers";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  Input,
  ProgressBar,
  Select,
  StatusBadge,
} from "@/components/ui/primitives";

export default function QualityPage() {
  const { notify } = useApp();
  const qc = useQueryClient();

  const [kbId, setKbId] = useState("");
  const [dsName, setDsName] = useState("");
  const [selectedDsId, setSelectedDsId] = useState("");
  const [queryText, setQueryText] = useState("");
  const [expectedDocId, setExpectedDocId] = useState("");
  const [expectedSection, setExpectedSection] = useState("");
  const [evalRunResult, setEvalRunResult] = useState<any | null>(null);

  const kbsQ = useQuery({ queryKey: ["knowledge-bases"], queryFn: () => apiFetch<any[]>("/knowledge-bases") });
  const docsQ = useQuery({
    queryKey: ["docs-quality", kbId],
    queryFn: () => apiFetch<any>(`/documents?knowledge_base_id=${kbId}&page_size=100`),
    enabled: !!kbId,
  });
  const qualityQ = useQuery({
    queryKey: ["kb-quality", kbId],
    queryFn: () => apiFetch<any>(`/quality/knowledge-bases/${kbId}`),
    enabled: !!kbId,
  });
  const datasetsQ = useQuery({
    queryKey: ["eval-datasets", kbId],
    queryFn: () => apiFetch<any[]>(`/quality/datasets?knowledge_base_id=${kbId}`),
    enabled: !!kbId,
  });
  const analyticsQ = useQuery({
    queryKey: ["kb-analytics", kbId],
    queryFn: () => apiFetch<any>(`/quality/knowledge-bases/${kbId}/analytics`),
    enabled: !!kbId,
  });

  const createDsMut = useMutation({
    mutationFn: () =>
      apiFetch("/quality/datasets", {
        method: "POST",
        body: JSON.stringify({ knowledge_base_id: kbId, name: dsName }),
      }),
    onSuccess: (res: any) => {
      setDsName("");
      setSelectedDsId(res.id);
      qc.invalidateQueries({ queryKey: ["eval-datasets", kbId] });
      notify("Evaluation dataset dibuat.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const addQueryMut = useMutation({
    mutationFn: () =>
      apiFetch(`/quality/datasets/${selectedDsId}/queries`, {
        method: "POST",
        body: JSON.stringify({
          query_text: queryText,
          expected_document_id: expectedDocId || undefined,
          expected_section: expectedSection || undefined,
          relevance_grade: 2,
        }),
      }),
    onSuccess: () => {
      setQueryText("");
      setExpectedSection("");
      qc.invalidateQueries({ queryKey: ["eval-datasets", kbId] });
      notify("Query uji & relevance judgment ditambahkan.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const runEvalMut = useMutation({
    mutationFn: (dsId: string) =>
      apiFetch(`/quality/datasets/${dsId}/run`, {
        method: "POST",
        body: JSON.stringify({ search_type: "hybrid", top_k: 5, scope: "staging" }),
      }),
    onSuccess: (res: any) => {
      setEvalRunResult(res);
      qc.invalidateQueries({ queryKey: ["kb-quality", kbId] });
      qc.invalidateQueries({ queryKey: ["eval-datasets", kbId] });
      notify(`Evaluasi IR selesai (${res.status}).`, "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const qr = qualityQ.data?.quality_report;
  const retEval = qualityQ.data?.retrieval_evaluation;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">Data Quality & Retrieval Evaluation</h1>
          <p className="text-xs text-muted-foreground">
            Skor kualitas transparan 4 pilar + Quality Gate publikasi. Metrik IR hanya dihitung jika tersedia evaluation query & relevance judgment (bila belum ada: NOT EVALUATED).
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Select value={kbId} onChange={(e) => setKbId(e.target.value)} className="w-72">
            <option value="">-- Pilih Knowledge Base --</option>
            {(kbsQ.data || []).map((kb) => (
              <option key={kb.id} value={kb.id}>{kb.name}</option>
            ))}
          </Select>
          {kbId && (
            <Button size="sm" variant="outline" onClick={() => qualityQ.refetch()}>
              <RefreshCw className="h-3.5 w-3.5" /> Evaluasi Ulang
            </Button>
          )}
        </div>
      </div>

      {!kbId ? (
        <Card>
          <CardContent className="py-14 text-center text-xs text-muted-foreground">
            Pilih Knowledge Base untuk memeriksa skor kualitas 4 pilar, Quality Gate, dan evaluasi IR.
          </CardContent>
        </Card>
      ) : (
        <>
          {qr && (
            <>
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
                {[
                  { label: "Overall Quality", score: qr.overall_score, sub: `Min ${qr.thresholds?.min_overall}` },
                  { label: "Document Quality (25%)", score: qr.document_score, sub: `Min ${qr.thresholds?.min_document}` },
                  { label: "Metadata Quality (20%)", score: qr.metadata_score, sub: "Completeness" },
                  { label: "Chunk Quality (30%)", score: qr.chunk_score, sub: `Min ${qr.thresholds?.min_chunk}` },
                  { label: "Vector Quality (25%)", score: qr.vector_score, sub: `Min ${qr.thresholds?.min_vector}` },
                ].map((c) => (
                  <Card key={c.label}>
                    <CardContent className="p-4 space-y-2">
                      <div className="text-xs text-muted-foreground">{c.label}</div>
                      <div className="text-2xl font-bold">{c.score}</div>
                      <ProgressBar value={c.score} />
                      <div className="text-[11px] text-muted-foreground">{c.sub}</div>
                    </CardContent>
                  </Card>
                ))}
              </div>

              <Card>
                <CardHeader
                  title={
                    <span className="flex items-center gap-2">
                      {qr.gate_passed ? (
                        <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                      ) : (
                        <ShieldAlert className="h-4 w-4 text-amber-600" />
                      )}
                      Quality Gate Sebelum Publikasi
                    </span>
                  }
                  description={`Formula: ${qr.formula?.expression}`}
                  action={
                    <Badge variant={qr.gate_passed ? "success" : "danger"}>
                      {qr.gate_passed ? "PASSED" : "BLOCKED"}
                    </Badge>
                  }
                />
                <CardContent className="space-y-2 text-xs">
                  {(qr.issues || []).length === 0 ? (
                    <div className="text-emerald-700 font-medium">Tidak ada issue kualitas yang menghalangi publikasi.</div>
                  ) : (
                    qr.issues.map((iss: any, i: number) => (
                      <div key={i} className="flex items-center gap-2 rounded border border-amber-200 bg-amber-50 p-2.5 text-amber-900">
                        <Badge variant={iss.severity === "error" ? "danger" : "warning"}>{iss.pillar}</Badge>
                        <span>{iss.message}</span>
                      </div>
                    ))
                  )}
                </CardContent>
              </Card>
            </>
          )}

          {/* Retrieval IR Evaluation */}
          <div className="grid gap-5 lg:grid-cols-2">
            <Card>
              <CardHeader
                title="Retrieval Quality Metrics"
                description="Dihitung murni dari evaluation dataset & relevance judgment nyata."
                action={<StatusBadge status={retEval?.status || "NOT_EVALUATED"} />}
              />
              <CardContent>
                {retEval?.status === "EVALUATED" ? (
                  <div className="grid grid-cols-3 gap-3 text-center text-xs">
                    {[
                      { k: "Precision@K", v: retEval.precision_at_k },
                      { k: "Recall@K", v: retEval.recall_at_k },
                      { k: "Hit Rate@K", v: retEval.hit_rate_at_k },
                      { k: "MRR", v: retEval.mrr },
                      { k: "nDCG", v: retEval.ndcg },
                      { k: "Avg Latency", v: `${retEval.avg_latency_ms} ms` },
                    ].map((m) => (
                      <div key={m.k} className="rounded border p-3 bg-slate-50">
                        <div className="text-muted-foreground">{m.k}</div>
                        <div className="mt-1 text-lg font-bold">{m.v}</div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="rounded-lg border border-dashed p-6 text-center text-xs text-muted-foreground">
                    <div className="font-bold text-slate-700 mb-1">NOT EVALUATED</div>
                    Belum ada evaluation dataset dengan relevance judgment yang dijalankan pada Knowledge Base ini.
                  </div>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader title="Kelola Evaluation Dataset & Relevance Judgment" />
              <CardContent className="space-y-4 text-xs">
                <div className="flex gap-2">
                  <Input
                    value={dsName}
                    onChange={(e) => setDsName(e.target.value)}
                    placeholder="Nama dataset evaluasi baru..."
                  />
                  <Button size="sm" onClick={() => createDsMut.mutate()} disabled={!dsName}>
                    <Plus className="h-3.5 w-3.5" /> Buat
                  </Button>
                </div>

                <div className="space-y-2">
                  {(datasetsQ.data || []).map((ds) => (
                    <div
                      key={ds.id}
                      onClick={() => setSelectedDsId(ds.id)}
                      className={`cursor-pointer flex items-center justify-between rounded border p-2.5 ${
                        selectedDsId === ds.id ? "border-primary bg-blue-50" : "hover:bg-slate-50"
                      }`}
                    >
                      <div>
                        <div className="font-semibold">{ds.name}</div>
                        <div className="text-[11px] text-muted-foreground">
                          {ds.query_count} query · Status: {ds.latest_result?.status || "NOT_EVALUATED"}
                        </div>
                      </div>
                      <Button
                        size="sm"
                        onClick={(e) => {
                          e.stopPropagation();
                          runEvalMut.mutate(ds.id);
                        }}
                      >
                        <Play className="h-3 w-3" /> Jalankan
                      </Button>
                    </div>
                  ))}
                </div>

                {selectedDsId && (
                  <div className="space-y-2 border-t pt-3">
                    <div className="font-semibold">Tambah Query Uji & Relevance Judgment</div>
                    <Input
                      value={queryText}
                      onChange={(e) => setQueryText(e.target.value)}
                      placeholder="Query uji (mis: Apa syarat pengajuan izin usaha?)"
                    />
                    <div className="grid grid-cols-2 gap-2">
                      <Select value={expectedDocId} onChange={(e) => setExpectedDocId(e.target.value)}>
                        <option value="">Expected Document (Opsional)</option>
                        {(docsQ.data?.items || []).map((d: any) => (
                          <option key={d.id} value={d.id}>{d.title}</option>
                        ))}
                      </Select>
                      <Input
                        value={expectedSection}
                        onChange={(e) => setExpectedSection(e.target.value)}
                        placeholder="Expected Section / Pasal"
                      />
                    </div>
                    <Button size="sm" variant="secondary" onClick={() => addQueryMut.mutate()} disabled={!queryText}>
                      Tambah Judgment
                    </Button>
                  </div>
                )}

                {evalRunResult && (
                  <pre className="rounded bg-slate-950 p-3 text-[10px] text-emerald-300 overflow-x-auto">
                    {JSON.stringify(evalRunResult, null, 2)}
                  </pre>
                )}
              </CardContent>
            </Card>
          </div>

          {/* Retrieval Observability & Missed-Query Analytics */}
          {analyticsQ.data && (
            <Card>
              <CardHeader
                title="Retrieval Observability, Missed-Query Analytics & Feedback Loop"
                description="Pantau volume query dari Retrieval API/Playground, zero-hit rate, pertanyaan belum terjawab, dan rasio feedback relevansi."
              />
              <CardContent className="space-y-4 text-xs">
                <div className="grid gap-3 grid-cols-2 sm:grid-cols-5">
                  <div className="rounded border p-3 bg-slate-50">
                    <div className="text-muted-foreground">Total Queries</div>
                    <div className="mt-1 text-lg font-bold">{analyticsQ.data.total_queries}</div>
                  </div>
                  <div className="rounded border p-3 bg-slate-50">
                    <div className="text-muted-foreground">Avg Latency</div>
                    <div className="mt-1 text-lg font-bold">{analyticsQ.data.avg_latency_ms} ms</div>
                  </div>
                  <div className="rounded border p-3 bg-slate-50">
                    <div className="text-muted-foreground">Zero-Hit Queries</div>
                    <div className="mt-1 text-lg font-bold">{analyticsQ.data.zero_hit_count} ({(analyticsQ.data.zero_hit_rate * 100).toFixed(1)}%)</div>
                  </div>
                  <div className="rounded border p-3 bg-slate-50">
                    <div className="text-muted-foreground">Low Confidence</div>
                    <div className="mt-1 text-lg font-bold">{analyticsQ.data.low_confidence_count}</div>
                  </div>
                  <div className="rounded border p-3 bg-slate-50">
                    <div className="text-muted-foreground">Feedback Approval</div>
                    <div className="mt-1 text-lg font-bold">
                      {analyticsQ.data.feedback_summary?.approval_rate != null
                        ? `${(analyticsQ.data.feedback_summary.approval_rate * 100).toFixed(0)}% (${analyticsQ.data.feedback_summary.relevant}/${analyticsQ.data.feedback_summary.total})`
                        : "Belum ada"}
                    </div>
                  </div>
                </div>

                {(analyticsQ.data.top_missed_queries || []).length > 0 && (
                  <div>
                    <div className="font-semibold mb-1.5">Top Pertanyaan Zero-Hit / Skor Rendah (Perlu Penambahan Dokumen / Chunk):</div>
                    <div className="space-y-1">
                      {analyticsQ.data.top_missed_queries.map((m: any, idx: number) => (
                        <div key={idx} className="flex items-center justify-between rounded border border-amber-200 bg-amber-50 px-3 py-1.5 text-amber-900">
                          <span>{m.query}</span>
                          <Badge variant="warning">{m.count}x</Badge>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </CardContent>
            </Card>
          )}
        </>
      )}
    </div>
  );
}

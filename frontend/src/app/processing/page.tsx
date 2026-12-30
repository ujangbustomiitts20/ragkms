"use client";

import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Pause, Play, RefreshCw, RotateCcw, XCircle } from "lucide-react";
import { apiFetch, buildAuthedUrl } from "@/lib/api";
import { useApp } from "@/components/providers";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  ProgressBar,
  StatusBadge,
} from "@/components/ui/primitives";

export default function ProcessingCenterPage() {
  const { notify } = useApp();
  const qc = useQueryClient();
  const [selectedJobId, setSelectedJobId] = useState<string | null>(null);
  const [liveJob, setLiveJob] = useState<any | null>(null);
  const [dlqOnly, setDlqOnly] = useState(false);

  const jobsQ = useQuery({
    queryKey: ["jobs"],
    queryFn: () => apiFetch<any>("/jobs"),
    refetchInterval: 4_000,
  });

  const dlqQ = useQuery({
    queryKey: ["jobs-dlq"],
    queryFn: () => apiFetch<any[]>("/jobs/dead-letter"),
    refetchInterval: 8_000,
  });

  const retryAllDlqMut = useMutation({
    mutationFn: () => apiFetch<any>("/jobs/dead-letter/retry-all", { method: "POST" }),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ["jobs"] });
      qc.invalidateQueries({ queryKey: ["jobs-dlq"] });
      notify(`${res.retried_count} failed jobs di-retry ulang.`, "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const jobDetailQ = useQuery({
    queryKey: ["job-detail", selectedJobId],
    queryFn: () => apiFetch<any>(`/jobs/${selectedJobId}`),
    enabled: !!selectedJobId,
  });

  // SSE subscription for real-time progress when inspecting a running job
  useEffect(() => {
    if (!selectedJobId) {
      setLiveJob(null);
      return;
    }
    const url = buildAuthedUrl(`/jobs/${selectedJobId}/stream`);
    const es = new EventSource(url);
    es.addEventListener("progress", (ev: MessageEvent) => {
      try {
        setLiveJob(JSON.parse(ev.data));
      } catch {
        /* ignore */
      }
    });
    es.onerror = () => es.close();
    return () => es.close();
  }, [selectedJobId]);

  const jobActionMut = useMutation({
    mutationFn: ({ id, action, stage }: { id: string; action: string; stage?: number }) => {
      if (action === "retry-stage" && stage) {
        return apiFetch(`/jobs/${id}/stages/${stage}/retry`, {
          method: "POST",
          body: JSON.stringify({ run_sync: false }),
        });
      }
      return apiFetch(`/jobs/${id}/${action}`, { method: "POST" });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["jobs"] });
      qc.invalidateQueries({ queryKey: ["job-detail", selectedJobId] });
      notify("Aksi job berhasil dijalankan.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const summary = jobsQ.data?.summary || {};
  const telemetry = jobsQ.data?.telemetry;
  const activeDetail = liveJob?.id === selectedJobId ? liveJob : jobDetailQ.data;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">Processing Center (24-Stage Pipeline)</h1>
          <p className="text-xs text-muted-foreground">
            Pemantauan real-time (SSE) antrean job, 24 stage pemrosesan, log, retry per stage, dan pemakaian resource.
          </p>
        </div>
        <Button size="sm" variant="outline" onClick={() => jobsQ.refetch()}>
          <RefreshCw className="h-3.5 w-3.5" /> Muat Ulang
        </Button>
      </div>

      {/* Summary KPIs */}
      <div className="grid gap-3 grid-cols-2 sm:grid-cols-3 lg:grid-cols-6">
        {[
          { label: "Total Jobs", val: summary.total ?? 0 },
          { label: "Queued", val: summary.queued ?? 0 },
          { label: "Running", val: summary.running ?? 0 },
          { label: "Need Review", val: summary.review_required ?? 0 },
          { label: "Completed", val: summary.successful ?? 0 },
          { label: "Failed / Cancelled", val: (summary.failed ?? 0) + (summary.cancelled ?? 0) },
        ].map((s) => (
          <Card key={s.label}>
            <CardContent className="p-3.5">
              <div className="text-[11px] text-muted-foreground">{s.label}</div>
              <div className="mt-1 text-xl font-bold">{s.val}</div>
            </CardContent>
          </Card>
        ))}
      </div>

      {/* Resource Telemetry Bar */}
      {telemetry && (
        <Card>
          <CardContent className="p-3.5 grid gap-4 sm:grid-cols-4 text-xs">
            <div>
              <div className="flex justify-between mb-1">
                <span>CPU</span>
                <span className="font-semibold">{telemetry.cpu_percent}%</span>
              </div>
              <ProgressBar value={telemetry.cpu_percent} />
            </div>
            <div>
              <div className="flex justify-between mb-1">
                <span>RAM</span>
                <span className="font-semibold">
                  {telemetry.ram_used_gb}/{telemetry.ram_total_gb} GB
                </span>
              </div>
              <ProgressBar value={telemetry.ram_percent} />
            </div>
            <div>
              <div className="flex justify-between mb-1">
                <span>Storage</span>
                <span className="font-semibold">{telemetry.disk_percent}%</span>
              </div>
              <ProgressBar value={telemetry.disk_percent} />
            </div>
            <div className="flex items-center justify-between">
              <div>
                <div className="font-medium">Worker ({telemetry.worker_mode})</div>
                <div className="text-muted-foreground text-[11px]">{telemetry.gpu?.detail}</div>
              </div>
              <Badge variant="info">x{telemetry.worker_concurrency}</Badge>
            </div>
          </CardContent>
        </Card>
      )}

      <div className="grid gap-5 lg:grid-cols-12">
        {/* Jobs List / Dead-Letter Queue */}
        <Card className="lg:col-span-5">
          <CardHeader
            title={dlqOnly ? `Dead-Letter Queue (${(dlqQ.data || []).length})` : "Daftar Processing Jobs"}
            action={
              <div className="flex items-center gap-1.5">
                <Button size="sm" variant={!dlqOnly ? "primary" : "outline"} onClick={() => setDlqOnly(false)}>
                  Semua
                </Button>
                <Button size="sm" variant={dlqOnly ? "destructive" : "outline"} onClick={() => setDlqOnly(true)}>
                  DLQ ({(dlqQ.data || []).length})
                </Button>
                {dlqOnly && (dlqQ.data || []).length > 0 && (
                  <Button size="sm" variant="secondary" onClick={() => retryAllDlqMut.mutate()}>
                    Retry All
                  </Button>
                )}
              </div>
            }
          />
          <CardContent className="p-3 space-y-2 max-h-[620px] overflow-y-auto">
            {(dlqOnly ? (dlqQ.data || []) : (jobsQ.data?.items || [])).map((j: any) => (
              <div
                key={j.id}
                onClick={() => setSelectedJobId(j.id)}
                className={`cursor-pointer rounded-lg border p-3 text-xs transition ${
                  selectedJobId === j.id ? "border-primary bg-blue-50/70" : "hover:bg-slate-50"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold truncate">{j.filename || j.document_title || j.id.slice(0, 8)}</span>
                  <StatusBadge status={j.status} />
                </div>
                <div className="mt-1.5 flex items-center justify-between text-[11px] text-muted-foreground">
                  <span>
                    Stage {j.current_stage_number}/24: {j.current_stage_name}
                  </span>
                  <span>{j.progress_percent}%</span>
                </div>
                <ProgressBar value={j.progress_percent} className="mt-1.5 h-1.5" />
                {j.error_detail && (
                  <div className="mt-1.5 text-[11px] text-rose-600 line-clamp-2">{j.error_detail}</div>
                )}
              </div>
            ))}
            {(jobsQ.data?.items || []).length === 0 && (
              <div className="py-10 text-center text-xs text-muted-foreground">Belum ada processing job.</div>
            )}
          </CardContent>
        </Card>

        {/* Job Detail: 24 Stages + Logs */}
        <Card className="lg:col-span-7">
          <CardHeader
            title={
              activeDetail
                ? `Detail Job — ${activeDetail.filename || activeDetail.id.slice(0, 8)}`
                : "Pilih Job untuk Melihat 24 Stage & Log"
            }
            action={
              activeDetail && (
                <div className="flex flex-wrap gap-1.5">
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => jobActionMut.mutate({ id: activeDetail.id, action: "pause" })}
                  >
                    <Pause className="h-3 w-3" /> Pause
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => jobActionMut.mutate({ id: activeDetail.id, action: "resume" })}
                  >
                    <Play className="h-3 w-3" /> Resume
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => jobActionMut.mutate({ id: activeDetail.id, action: "retry" })}
                  >
                    <RotateCcw className="h-3 w-3" /> Retry
                  </Button>
                  <Button
                    size="sm"
                    variant="destructive"
                    onClick={() => jobActionMut.mutate({ id: activeDetail.id, action: "cancel" })}
                  >
                    <XCircle className="h-3 w-3" /> Cancel
                  </Button>
                </div>
              )
            }
          />
          <CardContent className="space-y-4">
            {activeDetail ? (
              <>
                <div className="grid gap-1.5 max-h-[340px] overflow-y-auto pr-1">
                  {(activeDetail.stages || []).map((st: any) => (
                    <div
                      key={st.stage_number}
                      className="flex items-center justify-between gap-2 rounded border px-3 py-2 text-xs"
                    >
                      <div className="min-w-0">
                        <span className="font-mono text-[11px] text-muted-foreground mr-2">
                          {String(st.stage_number).padStart(2, "0")}
                        </span>
                        <span className="font-medium">{st.stage_name}</span>
                        {st.is_checkpoint && (
                          <Badge variant="outline" className="ml-2 text-[10px]">
                            Checkpoint
                          </Badge>
                        )}
                        {st.error_detail && (
                          <div className="text-[11px] text-rose-600 mt-0.5">{st.error_detail}</div>
                        )}
                        {st.warnings?.length > 0 && (
                          <div className="text-[11px] text-amber-700 mt-0.5">{st.warnings.join(" · ")}</div>
                        )}
                      </div>
                      <div className="flex items-center gap-2 shrink-0">
                        {st.duration_ms != null && (
                          <span className="text-[11px] text-muted-foreground">{st.duration_ms} ms</span>
                        )}
                        <StatusBadge status={st.status} />
                        {st.status === "FAILED" && (
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() =>
                              jobActionMut.mutate({
                                id: activeDetail.id,
                                action: "retry-stage",
                                stage: st.stage_number,
                              })
                            }
                          >
                            Retry
                          </Button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>

                <div>
                  <div className="mb-1.5 text-xs font-semibold">Processing Logs</div>
                  <div className="max-h-48 overflow-y-auto rounded-lg bg-slate-950 p-3 font-mono text-[11px] text-slate-200 space-y-1">
                    {(activeDetail.logs || []).map((lg: any) => (
                      <div key={lg.id}>
                        <span className="text-slate-500">[{lg.level}]</span>{" "}
                        {lg.stage_number ? <span className="text-blue-400">S{lg.stage_number} </span> : null}
                        {lg.message}
                      </div>
                    ))}
                  </div>
                </div>
              </>
            ) : (
              <div className="py-16 text-center text-xs text-muted-foreground">
                Klik salah satu job di panel kiri untuk memantau 24 stage secara real-time.
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

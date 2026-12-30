"use client";

import React, { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, CheckCheck, Columns2, Database, Eye, Merge, Plus, Scissors, Split, Trash2 } from "lucide-react";
import { apiFetch, buildAuthedUrl } from "@/lib/api";
import { useApp } from "@/components/providers";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  Input,
  Modal,
  Select,
  StatusBadge,
  Textarea,
} from "@/components/ui/primitives";

function ChunkEditorInner() {
  const searchParams = useSearchParams();
  const { notify } = useApp();
  const qc = useQueryClient();

  const [docId, setDocId] = useState(searchParams.get("docId") || "");
  const [strategy, setStrategy] = useState("recursive");
  const [chunkSize, setChunkSize] = useState(512);
  const [chunkOverlap, setChunkOverlap] = useState(64);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [editingChunk, setEditingChunk] = useState<any | null>(null);
  const [editContent, setEditContent] = useState("");
  const [editSection, setEditSection] = useState("");
  const [editArticle, setEditArticle] = useState("");
  const [editPageStart, setEditPageStart] = useState(1);
  const [editMetaJson, setEditMetaJson] = useState("{}");
  const [previewPageNum, setPreviewPageNum] = useState<number | null>(null);
  const [addOpen, setAddOpen] = useState(false);
  const [newContent, setNewContent] = useState("");
  const [compareOpen, setCompareOpen] = useState(false);
  const [compareStrategyB, setCompareStrategyB] = useState("article_aware");
  const [compareResult, setCompareResult] = useState<any | null>(null);

  const docsQ = useQuery({
    queryKey: ["documents-all-chunks"],
    queryFn: () => apiFetch<any>("/documents?page_size=100"),
  });

  const strategiesQ = useQuery({
    queryKey: ["chunk-strategies"],
    queryFn: () => apiFetch<any[]>("/chunking/strategies"),
  });

  const chunksQ = useQuery({
    queryKey: ["doc-chunks", docId],
    queryFn: () => apiFetch<any>(`/documents/${docId}/chunks`),
    enabled: !!docId,
  });

  const runChunkMut = useMutation({
    mutationFn: () =>
      apiFetch(`/documents/${docId}/chunk`, {
        method: "POST",
        body: JSON.stringify({
          config: { strategy, chunk_size: Number(chunkSize), chunk_overlap: Number(chunkOverlap) },
        }),
      }),
    onSuccess: (res: any) => {
      qc.invalidateQueries({ queryKey: ["doc-chunks", docId] });
      notify(`Chunking selesai (${res.chunks.length} chunk dengan strategi ${res.strategy}).`, "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const compareMut = useMutation({
    mutationFn: () =>
      apiFetch(`/documents/${docId}/chunk/compare`, {
        method: "POST",
        body: JSON.stringify({
          config_a: { strategy, chunk_size: Number(chunkSize), chunk_overlap: Number(chunkOverlap) },
          config_b: { strategy: compareStrategyB, chunk_size: Number(chunkSize), chunk_overlap: Number(chunkOverlap) },
        }),
      }),
    onSuccess: (res: any) => setCompareResult(res),
    onError: (e: any) => notify(e.message, "error"),
  });

  const saveEditMut = useMutation({
    mutationFn: () => {
      let parsedMeta: any = undefined;
      try {
        parsedMeta = JSON.parse(editMetaJson || "{}");
      } catch {
        throw new Error("Format JSON metadata chunk tidak valid.");
      }
      return apiFetch(`/chunks/${editingChunk.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          content: editContent,
          section_title: editSection || null,
          article_ref: editArticle || null,
          page_start: Number(editPageStart),
          metadata: parsedMeta,
        }),
      });
    },
    onSuccess: () => {
      setEditingChunk(null);
      qc.invalidateQueries({ queryKey: ["doc-chunks", docId] });
      notify("Chunk & metadata diperbarui (ditandai STALE agar vector diperbarui).", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const reorderMut = useMutation({
    mutationFn: (orderedIds: string[]) =>
      apiFetch(`/documents/${docId}/chunks/reorder`, {
        method: "POST",
        body: JSON.stringify({ ordered_chunk_ids: orderedIds }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["doc-chunks", docId] });
      notify("Urutan chunk diperbarui.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const addChunkMut = useMutation({
    mutationFn: () =>
      apiFetch(`/documents/${docId}/chunks`, {
        method: "POST",
        body: JSON.stringify({ content: newContent }),
      }),
    onSuccess: () => {
      setAddOpen(false);
      setNewContent("");
      qc.invalidateQueries({ queryKey: ["doc-chunks", docId] });
      notify("Chunk manual ditambahkan.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const mergeMut = useMutation({
    mutationFn: () =>
      apiFetch("/chunks/merge", { method: "POST", body: JSON.stringify({ chunk_ids: selectedIds }) }),
    onSuccess: () => {
      setSelectedIds([]);
      qc.invalidateQueries({ queryKey: ["doc-chunks", docId] });
      notify("Chunk berhasil digabungkan.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const splitMut = useMutation({
    mutationFn: ({ id, pos }: { id: string; pos: number }) =>
      apiFetch(`/chunks/${id}/split`, { method: "POST", body: JSON.stringify({ split_position: pos }) }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["doc-chunks", docId] });
      notify("Chunk berhasil dipisahkan menjadi 2 bagian.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const deleteMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/chunks/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["doc-chunks", docId] });
      notify("Chunk dihapus.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const approveAllMut = useMutation({
    mutationFn: () => apiFetch(`/documents/${docId}/chunks/approve`, { method: "POST" }),
    onSuccess: (res: any) => {
      qc.invalidateQueries({ queryKey: ["doc-chunks", docId] });
      notify(`${res.approved_chunks} chunk disetujui.`, "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const embedIndexMut = useMutation({
    mutationFn: () => apiFetch(`/documents/${docId}/embed-index`, { method: "POST" }),
    onSuccess: (res: any) => {
      qc.invalidateQueries({ queryKey: ["doc-chunks", docId] });
      notify(
        `Berhasil embedding & indexing ${res.indexed_count} vector ke Qdrant (${res.collection_name}, reused cache=${res.reused_from_cache}).`,
        "success"
      );
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const stats = chunksQ.data?.statistics;
  const chunks = chunksQ.data?.chunks || [];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">Chunk Editor & Configurable Chunking Engine</h1>
          <p className="text-xs text-muted-foreground">
            14 strategi chunking (termasuk Article-Aware BAB/Pasal/Ayat & Parent-Child), edit visual, merge, split, bandingkan strategi, dan indeks ke Qdrant.
          </p>
        </div>
        <Select value={docId} onChange={(e) => setDocId(e.target.value)} className="w-80">
          <option value="">-- Pilih Dokumen --</option>
          {(docsQ.data?.items || []).map((d: any) => (
            <option key={d.id} value={d.id}>
              {d.title} ({d.chunk_count} chunk)
            </option>
          ))}
        </Select>
      </div>

      {docId && (
        <>
          {/* Controls */}
          <Card>
            <CardContent className="p-4 flex flex-wrap items-end gap-3">
              <div className="w-56">
                <label className="mb-1 block text-xs font-medium">Strategi Chunking (14 Strategi)</label>
                <Select value={strategy} onChange={(e) => setStrategy(e.target.value)}>
                  {(strategiesQ.data || []).map((s) => (
                    <option key={s.key} value={s.key}>
                      {s.name}
                    </option>
                  ))}
                </Select>
              </div>
              <div className="w-28">
                <label className="mb-1 block text-xs font-medium">Chunk Size</label>
                <Input type="number" value={chunkSize} onChange={(e) => setChunkSize(Number(e.target.value))} />
              </div>
              <div className="w-28">
                <label className="mb-1 block text-xs font-medium">Overlap</label>
                <Input type="number" value={chunkOverlap} onChange={(e) => setChunkOverlap(Number(e.target.value))} />
              </div>
              <Button size="sm" onClick={() => runChunkMut.mutate()} disabled={runChunkMut.isPending}>
                <Scissors className="h-3.5 w-3.5" /> Jalankan Chunking
              </Button>
              <Button size="sm" variant="outline" onClick={() => setCompareOpen(true)}>
                <Columns2 className="h-3.5 w-3.5" /> Bandingkan Strategi
              </Button>
              <Button size="sm" variant="outline" onClick={() => setAddOpen(true)}>
                <Plus className="h-3.5 w-3.5" /> Tambah Chunk
              </Button>
              {selectedIds.length >= 2 && (
                <Button size="sm" variant="secondary" onClick={() => mergeMut.mutate()}>
                  <Merge className="h-3.5 w-3.5" /> Gabungkan ({selectedIds.length})
                </Button>
              )}
              <Button size="sm" variant="outline" onClick={() => approveAllMut.mutate()}>
                <CheckCheck className="h-3.5 w-3.5" /> Setujui Semua
              </Button>
              <Button
                size="sm"
                className="ml-auto"
                onClick={() => embedIndexMut.mutate()}
                disabled={embedIndexMut.isPending || chunks.length === 0}
              >
                <Database className="h-3.5 w-3.5" />
                {embedIndexMut.isPending ? "Mengindeks..." : "Embed & Index ke Qdrant"}
              </Button>
            </CardContent>
          </Card>

          {/* Statistics */}
          {stats && (
            <div className="grid gap-3 grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 text-xs">
              {[
                { label: "Total Chunk", val: stats.total_chunks },
                { label: "Avg Token", val: stats.avg_token_count },
                { label: "Min / Max Token", val: `${stats.min_token_count} / ${stats.max_token_count}` },
                { label: "Oversized", val: stats.oversized_chunks },
                { label: "Empty", val: stats.empty_chunks },
                { label: "Duplicate", val: stats.duplicate_chunks },
                { label: "Stale Vector", val: stats.stale_chunks },
              ].map((st) => (
                <Card key={st.label}>
                  <CardContent className="p-3">
                    <div className="text-[11px] text-muted-foreground">{st.label}</div>
                    <div className="mt-1 text-base font-bold">{st.val}</div>
                  </CardContent>
                </Card>
              ))}
            </div>
          )}

          {/* Chunk List */}
          <div className="space-y-3">
            {chunks.map((c: any) => (
              <Card key={c.id}>
                <CardContent className="p-4 space-y-2.5 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <input
                        type="checkbox"
                        checked={selectedIds.includes(c.id)}
                        onChange={() =>
                          setSelectedIds((prev) =>
                            prev.includes(c.id) ? prev.filter((x) => x !== c.id) : [...prev, c.id]
                          )
                        }
                      />
                      <span className="font-bold">Chunk #{c.chunk_index}</span>
                      {c.is_parent && <Badge variant="info">PARENT</Badge>}
                      {c.parent_chunk_id && <Badge variant="outline">CHILD</Badge>}
                      <Badge variant="outline">Hal {c.page_start}{c.page_end !== c.page_start ? `-${c.page_end}` : ""}</Badge>
                      {c.section_title && <Badge variant="outline">{c.section_title}</Badge>}
                      {c.article_ref && <Badge variant="info">{c.article_ref}</Badge>}
                      <span className="text-muted-foreground">
                        {c.token_count} tok · {c.char_count} char
                      </span>
                      {c.is_stale && <Badge variant="warning">STALE VECTOR</Badge>}
                      {c.is_approved && <Badge variant="success">APPROVED</Badge>}
                      {(c.quality_flags || []).map((f: string) => (
                        <Badge key={f} variant="danger">
                          {f}
                        </Badge>
                      ))}
                    </div>
                    <div className="flex items-center gap-1.5">
                      <StatusBadge status={c.status} />
                      <Button
                        size="sm"
                        variant="ghost"
                        title="Lihat Halaman Sumber"
                        onClick={() => setPreviewPageNum(c.page_start || 1)}
                      >
                        <Eye className="h-3 w-3" />
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        title="Geser Naik"
                        disabled={chunks.indexOf(c) === 0}
                        onClick={() => {
                          const ids = chunks.map((x: any) => x.id);
                          const pos = ids.indexOf(c.id);
                          if (pos > 0) {
                            [ids[pos - 1], ids[pos]] = [ids[pos], ids[pos - 1]];
                            reorderMut.mutate(ids);
                          }
                        }}
                      >
                        <ArrowUp className="h-3 w-3" />
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        title="Geser Turun"
                        disabled={chunks.indexOf(c) === chunks.length - 1}
                        onClick={() => {
                          const ids = chunks.map((x: any) => x.id);
                          const pos = ids.indexOf(c.id);
                          if (pos < ids.length - 1) {
                            [ids[pos + 1], ids[pos]] = [ids[pos], ids[pos + 1]];
                            reorderMut.mutate(ids);
                          }
                        }}
                      >
                        <ArrowDown className="h-3 w-3" />
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => {
                          setEditingChunk(c);
                          setEditContent(c.content);
                          setEditSection(c.section_title || "");
                          setEditArticle(c.article_ref || "");
                          setEditPageStart(c.page_start || 1);
                          setEditMetaJson(JSON.stringify(c.metadata || {}, null, 2));
                        }}
                      >
                        Edit
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        title="Pisahkan di tengah"
                        onClick={() => splitMut.mutate({ id: c.id, pos: Math.max(10, Math.floor(c.content.length / 2)) })}
                      >
                        <Split className="h-3 w-3" />
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        className="text-rose-600"
                        onClick={() => deleteMut.mutate(c.id)}
                      >
                        <Trash2 className="h-3 w-3" />
                      </Button>
                    </div>
                  </div>
                  <pre className="whitespace-pre-wrap rounded-md border bg-slate-50 p-3 font-sans text-xs text-slate-800">
                    {c.content}
                  </pre>
                </CardContent>
              </Card>
            ))}
          </div>
        </>
      )}

      {/* Edit Chunk & Metadata Modal */}
      <Modal open={!!editingChunk} title={`Edit Chunk #${editingChunk?.chunk_index ?? ""} & Metadata`} onClose={() => setEditingChunk(null)}>
        <div className="space-y-3 text-xs">
          <div className="grid grid-cols-3 gap-2">
            <div>
              <label className="mb-1 block font-medium">Section</label>
              <Input value={editSection} onChange={(e) => setEditSection(e.target.value)} />
            </div>
            <div>
              <label className="mb-1 block font-medium">Article / Pasal</label>
              <Input value={editArticle} onChange={(e) => setEditArticle(e.target.value)} />
            </div>
            <div>
              <label className="mb-1 block font-medium">Halaman Awal</label>
              <Input type="number" value={editPageStart} onChange={(e) => setEditPageStart(Number(e.target.value))} />
            </div>
          </div>
          <div>
            <label className="mb-1 block font-medium">Konten Chunk</label>
            <Textarea value={editContent} onChange={(e) => setEditContent(e.target.value)} className="min-h-[200px]" />
          </div>
          <div>
            <label className="mb-1 block font-medium">Metadata Chunk (JSON)</label>
            <Textarea value={editMetaJson} onChange={(e) => setEditMetaJson(e.target.value)} className="min-h-[80px] font-mono text-[11px]" />
          </div>
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => setEditingChunk(null)}>Batal</Button>
            <Button onClick={() => saveEditMut.mutate()} disabled={saveEditMut.isPending}>Simpan Perubahan</Button>
          </div>
        </div>
      </Modal>

      {/* Source Page Preview Modal */}
      <Modal open={previewPageNum !== null} title={`Preview Halaman Sumber — Hal. ${previewPageNum ?? 1}`} onClose={() => setPreviewPageNum(null)}>
        <div className="flex justify-center bg-slate-100 rounded p-3">
          {previewPageNum !== null && (
            <img
              src={buildAuthedUrl(`/documents/${docId}/pages/${previewPageNum}/preview`)}
              alt={`Halaman ${previewPageNum}`}
              className="max-h-[70vh] rounded shadow bg-white"
            />
          )}
        </div>
      </Modal>

      {/* Add Manual Chunk Modal */}
      <Modal open={addOpen} title="Tambah Chunk Manual" onClose={() => setAddOpen(false)}>
        <div className="space-y-3">
          <Textarea value={newContent} onChange={(e) => setNewContent(e.target.value)} placeholder="Isi teks chunk..." className="min-h-[180px]" />
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => setAddOpen(false)}>Batal</Button>
            <Button onClick={() => addChunkMut.mutate()} disabled={!newContent.trim()}>Tambah</Button>
          </div>
        </div>
      </Modal>

      {/* Compare Strategies Modal */}
      <Modal open={compareOpen} title="Bandingkan Strategi Chunking (A vs B)" onClose={() => setCompareOpen(false)}>
        <div className="space-y-4 text-xs">
          <div className="flex items-end gap-3">
            <div className="flex-1">
              <label className="mb-1 block font-medium">Strategi A</label>
              <Input value={strategy} disabled />
            </div>
            <div className="flex-1">
              <label className="mb-1 block font-medium">Strategi B</label>
              <Select value={compareStrategyB} onChange={(e) => setCompareStrategyB(e.target.value)}>
                {(strategiesQ.data || []).map((s) => (
                  <option key={s.key} value={s.key}>{s.name}</option>
                ))}
              </Select>
            </div>
            <Button onClick={() => compareMut.mutate()} disabled={compareMut.isPending}>Bandingkan</Button>
          </div>
          {compareResult && (
            <div className="grid grid-cols-2 gap-3">
              <div className="rounded border p-3">
                <div className="font-bold mb-1">A: {compareResult.strategy_a.config.strategy}</div>
                <div>Total: {compareResult.strategy_a.statistics.total_chunks} chunk · Avg {compareResult.strategy_a.statistics.avg_token_count} tok</div>
              </div>
              <div className="rounded border p-3">
                <div className="font-bold mb-1">B: {compareResult.strategy_b.config.strategy}</div>
                <div>Total: {compareResult.strategy_b.statistics.total_chunks} chunk · Avg {compareResult.strategy_b.statistics.avg_token_count} tok</div>
              </div>
            </div>
          )}
        </div>
      </Modal>
    </div>
  );
}

export default function ChunksPage() {
  return (
    <Suspense fallback={<div className="p-6 text-xs text-muted-foreground">Memuat Chunk Editor...</div>}>
      <ChunkEditorInner />
    </Suspense>
  );
}

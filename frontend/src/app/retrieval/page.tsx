"use client";

import React, { useEffect, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Bookmark, Columns2, Download, Search, ThumbsDown, ThumbsUp, Trash2 } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useApp } from "@/components/providers";
import { Badge, Button, Card, CardContent, CardHeader, Input, Select } from "@/components/ui/primitives";

export default function RetrievalPlaygroundPage() {
  const { notify } = useApp();

  const [kbId, setKbId] = useState("");
  const [query, setQuery] = useState("");
  const [topK, setTopK] = useState(5);
  const [searchType, setSearchType] = useState("hybrid");
  const [scope, setScope] = useState("staging");
  const [docTypeFilter, setDocTypeFilter] = useState("");
  const [useReranker, setUseReranker] = useState(false);
  const [includeParent, setIncludeParent] = useState(true);
  const [useGlossary, setUseGlossary] = useState(true);
  const [useMmr, setUseMmr] = useState(false);
  const [expandNeighbors, setExpandNeighbors] = useState(0);
  const [expandRefs, setExpandRefs] = useState(false);
  const [onlyActiveEffective, setOnlyActiveEffective] = useState(false);
  const [recencyBoost, setRecencyBoost] = useState(false);
  const [compareMode, setCompareMode] = useState(false);
  const [result, setResult] = useState<any | null>(null);
  const [compareRes, setCompareRes] = useState<any | null>(null);
  const [ratedChunks, setRatedChunks] = useState<Record<string, string>>({});
  const [presets, setPresets] = useState<Array<{ id: string; name: string; query: string; searchType: string; kbId: string }>>([]);

  useEffect(() => {
    try {
      const raw = localStorage.getItem("ragkms_retrieval_presets");
      if (raw) setPresets(JSON.parse(raw));
    } catch {
      // ignore storage errors
    }
  }, []);

  const savePreset = () => {
    if (!query.trim()) return;
    const item = {
      id: String(Date.now()),
      name: query.trim().slice(0, 42),
      query: query.trim(),
      searchType,
      kbId,
    };
    const next = [item, ...presets.filter((p) => p.query !== item.query)].slice(0, 12);
    setPresets(next);
    localStorage.setItem("ragkms_retrieval_presets", JSON.stringify(next));
    notify("Preset query uji disimpan.", "success");
  };

  const deletePreset = (id: string) => {
    const next = presets.filter((p) => p.id !== id);
    setPresets(next);
    localStorage.setItem("ragkms_retrieval_presets", JSON.stringify(next));
  };

  const exportResults = (format: "json" | "csv") => {
    if (!result?.results) return;
    let blob: Blob;
    let filename = `retrieval_${result.search_type || "results"}.${format}`;
    if (format === "json") {
      blob = new Blob([JSON.stringify(result, null, 2)], { type: "application/json;charset=utf-8" });
    } else {
      const header = ["rank", "score", "document_title", "filename", "page_start", "section", "article", "content"];
      const esc = (v: any) => `"${String(v ?? "").replace(/"/g, '""').replace(/\n/g, " ")}"`;
      const rows = (result.results || []).map((r: any) =>
        [r.rank, r.score, r.document_title, r.filename, r.page_start, r.section, r.article, r.content].map(esc).join(",")
      );
      blob = new Blob([[header.join(","), ...rows].join("\n")], { type: "text/csv;charset=utf-8" });
    }
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  const kbsQ = useQuery({
    queryKey: ["knowledge-bases"],
    queryFn: () => apiFetch<any[]>("/knowledge-bases"),
  });

  const searchMut = useMutation({
    mutationFn: () => {
      if (!kbId) throw new Error("Pilih Knowledge Base terlebih dahulu.");
      const filters = docTypeFilter ? { document_type: docTypeFilter } : undefined;
      if (compareMode) {
        return apiFetch("/retrieval/compare", {
          method: "POST",
          body: JSON.stringify({
            knowledge_base_id: kbId,
            query,
            top_k: Number(topK),
            scope,
            filters,
            left_search_type: "dense",
            left_reranker: false,
            right_search_type: "hybrid",
            right_reranker: true,
          }),
        });
      }
      return apiFetch("/retrieval/search", {
        method: "POST",
        body: JSON.stringify({
          knowledge_base_id: kbId,
          query,
          top_k: Number(topK),
          search_type: searchType,
          scope,
          filters,
          use_reranker: useReranker,
          include_parent_context: includeParent,
          use_glossary_expansion: useGlossary,
          use_mmr: useMmr,
          expand_neighbors: Number(expandNeighbors),
          expand_references: expandRefs,
          only_active_effective: onlyActiveEffective,
          recency_boost: recencyBoost,
        }),
      });
    },
    onSuccess: (data: any) => {
      setRatedChunks({});
      if (compareMode) {
        setCompareRes(data);
        setResult(null);
      } else {
        setResult(data);
        setCompareRes(null);
      }
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const feedbackMut = useMutation({
    mutationFn: ({ chunkId, rating }: { chunkId: string; rating: "relevant" | "irrelevant" }) =>
      apiFetch("/retrieval/feedback", {
        method: "POST",
        body: JSON.stringify({
          knowledge_base_id: kbId,
          query_log_id: result?.query_log_id || null,
          chunk_id: chunkId,
          query_text: query,
          rating,
        }),
      }),
    onSuccess: (_res, vars) => {
      setRatedChunks((p) => ({ ...p, [vars.chunkId]: vars.rating }));
      notify("Feedback relevansi dicatat ke analitik Data Quality.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const renderHits = (hits: any[], showFeedback = false) => (
    <div className="space-y-3">
      {hits.map((h) => (
        <div key={h.chunk_id} className="rounded-lg border p-3.5 text-xs space-y-2 bg-white">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-1.5">
              <Badge variant="info">#{h.rank}</Badge>
              <span className="font-semibold">{h.document_title}</span>
              <Badge variant="outline">Hal. {h.page_start}</Badge>
              {h.section && <Badge variant="outline">{h.section}</Badge>}
              {h.article && <Badge variant="success">{h.article}</Badge>}
              {h.mmr_score != null && <Badge variant="info">MMR: {h.mmr_score}</Badge>}
            </div>
            <div className="flex items-center gap-2 font-mono text-[11px]">
              <span>Score: <strong>{h.score}</strong></span>
              {h.rerank_score != null && <Badge variant="warning">Rerank: {h.rerank_score}</Badge>}
              {showFeedback && (
                <div className="flex items-center gap-1 ml-1">
                  <button
                    onClick={() => feedbackMut.mutate({ chunkId: h.chunk_id, rating: "relevant" })}
                    className={`rounded p-1 border ${ratedChunks[h.chunk_id] === "relevant" ? "bg-emerald-100 border-emerald-400 text-emerald-700" : "hover:bg-slate-100"}`}
                    title="Tandai Relevan"
                  >
                    <ThumbsUp className="h-3 w-3" />
                  </button>
                  <button
                    onClick={() => feedbackMut.mutate({ chunkId: h.chunk_id, rating: "irrelevant" })}
                    className={`rounded p-1 border ${ratedChunks[h.chunk_id] === "irrelevant" ? "bg-rose-100 border-rose-400 text-rose-700" : "hover:bg-slate-100"}`}
                    title="Tandai Tidak Relevan"
                  >
                    <ThumbsDown className="h-3 w-3" />
                  </button>
                </div>
              )}
            </div>
          </div>
          <p className="whitespace-pre-wrap text-slate-800 leading-relaxed">{h.content}</p>
          {h.parent_content && (
            <details className="rounded bg-slate-50 p-2 border">
              <summary className="cursor-pointer font-medium text-primary">Lihat Parent Context</summary>
              <p className="mt-1.5 whitespace-pre-wrap text-[11px] text-slate-700">{h.parent_content}</p>
            </details>
          )}
          {((h.neighbor_before || []).length > 0 || (h.neighbor_after || []).length > 0) && (
            <details className="rounded bg-blue-50/60 p-2 border border-blue-200">
              <summary className="cursor-pointer font-medium text-blue-800">
                Neighbor Context Window ({(h.neighbor_before || []).length} sebelum · {(h.neighbor_after || []).length} sesudah)
              </summary>
              <div className="mt-1.5 space-y-1.5 text-[11px]">
                {(h.neighbor_before || []).map((n: any) => (
                  <div key={n.chunk_id} className="rounded bg-white p-2 border">
                    <div className="font-semibold text-muted-foreground">Chunk #{n.chunk_index} (Sebelum)</div>
                    <p className="whitespace-pre-wrap">{n.content}</p>
                  </div>
                ))}
                {(h.neighbor_after || []).map((n: any) => (
                  <div key={n.chunk_id} className="rounded bg-white p-2 border">
                    <div className="font-semibold text-muted-foreground">Chunk #{n.chunk_index} (Sesudah)</div>
                    <p className="whitespace-pre-wrap">{n.content}</p>
                  </div>
                ))}
              </div>
            </details>
          )}
          {(h.referenced_chunks || []).length > 0 && (
            <details className="rounded bg-emerald-50/70 p-2 border border-emerald-200">
              <summary className="cursor-pointer font-medium text-emerald-800">
                Cross-References Terkait ({h.referenced_chunks.length} Pasal Rujukan)
              </summary>
              <div className="mt-1.5 space-y-1.5 text-[11px]">
                {h.referenced_chunks.map((rc: any, idx: number) => (
                  <div key={idx} className="rounded bg-white p-2 border">
                    <div className="font-semibold text-emerald-700">Rujukan: {rc.reference} (Hal. {rc.page_start})</div>
                    <p className="whitespace-pre-wrap">{rc.content}</p>
                  </div>
                ))}
              </div>
            </details>
          )}
          <div className="text-[10px] text-muted-foreground">
            Sumber: {h.filename} · Chunk ID: {h.chunk_id.slice(0, 8)} · Pub v{h.citation?.publication_version ?? 0}
          </div>
        </div>
      ))}
      {hits.length === 0 && (
        <div className="rounded border p-6 text-center text-xs text-muted-foreground">
          Tidak ada hasil retrieval yang cocok.
        </div>
      )}
    </div>
  );

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-bold">Retrieval Playground (Non-Chatbot)</h1>
        <p className="text-xs text-muted-foreground">
          Uji Dense, BM25 (Indonesian Stemming), Hybrid (RRF), Glossary Expansion, MMR Diversity, Neighbor Window, Cross-Reference Expansion, &amp; Temporal Filter.
        </p>
      </div>

      <Card>
        <CardContent className="p-4 space-y-4">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-6">
            <div className="lg:col-span-2">
              <label className="mb-1 block text-xs font-medium">Knowledge Base *</label>
              <Select value={kbId} onChange={(e) => setKbId(e.target.value)}>
                <option value="">-- Pilih Knowledge Base --</option>
                {(kbsQ.data || []).map((kb) => (
                  <option key={kb.id} value={kb.id}>
                    {kb.name} ({kb.status}, v{kb.active_publication_version})
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium">Scope Indeks</label>
              <Select value={scope} onChange={(e) => setScope(e.target.value)}>
                <option value="staging">Staging (Uji Sebelum Publish)</option>
                <option value="published">Published (Produksi Eksternal)</option>
              </Select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium">Metode Pencarian</label>
              <Select value={searchType} onChange={(e) => setSearchType(e.target.value)} disabled={compareMode}>
                <option value="hybrid">Hybrid (Dense + BM25 RRF)</option>
                <option value="dense">Dense Vector (Qdrant)</option>
                <option value="bm25">BM25 Lexical (ID Stem)</option>
              </Select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium">Top-K</label>
              <Input type="number" min={1} max={30} value={topK} onChange={(e) => setTopK(Number(e.target.value))} />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium">Neighbors (±N)</label>
              <Select value={String(expandNeighbors)} onChange={(e) => setExpandNeighbors(Number(e.target.value))}>
                <option value="0">0 (Off)</option>
                <option value="1">±1 Chunk</option>
                <option value="2">±2 Chunk</option>
              </Select>
            </div>
          </div>

          <div className="flex flex-wrap gap-3 items-center">
            <Input
              className="flex-1 min-w-[260px]"
              placeholder="Masukkan query uji (mis: syarat NIB di PTSP sesuai Perda)"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && query.trim()) searchMut.mutate();
              }}
            />
            <Input
              className="w-44"
              placeholder="Filter tipe (mis: regulation)"
              value={docTypeFilter}
              onChange={(e) => setDocTypeFilter(e.target.value)}
            />
            <Button onClick={() => searchMut.mutate()} disabled={!query.trim() || searchMut.isPending}>
              {compareMode ? <Columns2 className="h-4 w-4" /> : <Search className="h-4 w-4" />}
              {searchMut.isPending ? "Mencari..." : compareMode ? "Bandingkan A vs B" : "Uji Retrieval"}
            </Button>
            <Button type="button" variant="outline" onClick={savePreset} disabled={!query.trim()} title="Simpan Query Preset">
              <Bookmark className="h-4 w-4" /> Simpan Preset
            </Button>
          </div>

          {presets.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
              <span className="text-muted-foreground font-medium">Preset Tersimpan:</span>
              {presets.map((p) => (
                <span key={p.id} className="inline-flex items-center gap-1 rounded-full border bg-slate-50 px-2.5 py-0.5">
                  <button
                    type="button"
                    className="hover:text-primary font-medium"
                    onClick={() => {
                      setQuery(p.query);
                      setSearchType(p.searchType);
                      if (p.kbId) setKbId(p.kbId);
                    }}
                  >
                    {p.name}
                  </button>
                  <button type="button" onClick={() => deletePreset(p.id)} className="text-slate-400 hover:text-rose-600" aria-label="Hapus preset">
                    <Trash2 className="h-3 w-3" />
                  </button>
                </span>
              ))}
            </div>
          )}

          <div className="flex flex-wrap gap-x-4 gap-y-2 text-xs">
            <label className="flex items-center gap-1.5 cursor-pointer">
              <input type="checkbox" checked={useGlossary} onChange={(e) => setUseGlossary(e.target.checked)} />
              Glossary / Singkatan Expansion
            </label>
            <label className="flex items-center gap-1.5 cursor-pointer">
              <input type="checkbox" checked={useReranker} onChange={(e) => setUseReranker(e.target.checked)} />
              Reranker
            </label>
            <label className="flex items-center gap-1.5 cursor-pointer">
              <input type="checkbox" checked={useMmr} onChange={(e) => setUseMmr(e.target.checked)} />
              MMR Diversity
            </label>
            <label className="flex items-center gap-1.5 cursor-pointer">
              <input type="checkbox" checked={includeParent} onChange={(e) => setIncludeParent(e.target.checked)} />
              Parent-Child Context
            </label>
            <label className="flex items-center gap-1.5 cursor-pointer">
              <input type="checkbox" checked={expandRefs} onChange={(e) => setExpandRefs(e.target.checked)} />
              Expand Cross-References (Pasal)
            </label>
            <label className="flex items-center gap-1.5 cursor-pointer">
              <input type="checkbox" checked={onlyActiveEffective} onChange={(e) => setOnlyActiveEffective(e.target.checked)} />
              Hanya Dokumen Aktif/Berlaku
            </label>
            <label className="flex items-center gap-1.5 cursor-pointer">
              <input type="checkbox" checked={recencyBoost} onChange={(e) => setRecencyBoost(e.target.checked)} />
              Recency Boost
            </label>
            <label className="flex items-center gap-1.5 cursor-pointer font-medium text-primary">
              <input type="checkbox" checked={compareMode} onChange={(e) => setCompareMode(e.target.checked)} />
              Side-by-Side (Dense vs Hybrid)
            </label>
          </div>
        </CardContent>
      </Card>

      {result && (
        <Card>
          <CardHeader
            title={`Hasil Retrieval (${result.results?.length ?? 0} ditemukan)`}
            description={`Metode: ${result.search_type} · Scope: ${result.scope} · Model: ${result.embedding_model || "-"} · Latency: ${result.latency_ms} ms`}
            action={
              <div className="flex items-center gap-1.5">
                <Button size="sm" variant="outline" onClick={() => exportResults("json")}>
                  <Download className="h-3 w-3" /> JSON
                </Button>
                <Button size="sm" variant="outline" onClick={() => exportResults("csv")}>
                  <Download className="h-3 w-3" /> CSV
                </Button>
                <Badge variant="info">Pub v{result.publication_version}</Badge>
              </div>
            }
          />
          <CardContent className="space-y-3">
            {result.expanded_query && (
              <div className="rounded border border-blue-200 bg-blue-50 p-2.5 text-xs text-blue-900">
                <strong>Query Expansion (Glossary):</strong> {result.expanded_query}
              </div>
            )}
            {result.note && <div className="rounded bg-amber-50 p-2.5 text-xs text-amber-800">{result.note}</div>}
            {renderHits(result.results || [], true)}
          </CardContent>
        </Card>
      )}

      {compareRes && (
        <div className="space-y-3">
          <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
            {compareRes.score_comparability_notice}
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader title="Sisi A: Dense Vector (Tanpa Rerank)" description={`Latency: ${compareRes.left.latency_ms} ms`} />
              <CardContent>{renderHits(compareRes.left.results || [])}</CardContent>
            </Card>
            <Card>
              <CardHeader title="Sisi B: Hybrid (Dense + BM25 RRF) + Rerank" description={`Latency: ${compareRes.right.latency_ms} ms`} />
              <CardContent>{renderHits(compareRes.right.results || [])}</CardContent>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}

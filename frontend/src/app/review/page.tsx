"use client";

import React, { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BoxSelect, Check, Download, RefreshCw, Save, ScanLine, Sparkles, Wand2, ZoomIn, ZoomOut } from "lucide-react";
import { apiFetch, buildAuthedUrl } from "@/lib/api";
import { useApp } from "@/components/providers";
import { Badge, Button, Card, CardContent, Modal, Select, StatusBadge, Textarea } from "@/components/ui/primitives";

function DocumentReviewInner() {
  const searchParams = useSearchParams();
  const { notify } = useApp();
  const qc = useQueryClient();

  const [docId, setDocId] = useState(searchParams.get("docId") || "");
  const [selectedPage, setSelectedPage] = useState(1);
  const [zoom, setZoom] = useState(100);
  const [activeTab, setActiveTab] = useState<"editor" | "markdown" | "raw" | "blocks" | "revisions">("editor");
  const [editedText, setEditedText] = useState("");
  const [editedMarkdown, setEditedMarkdown] = useState("");
  const [changeNote, setChangeNote] = useState("Koreksi hasil ekstraksi/OCR");
  const [showBboxes, setShowBboxes] = useState(false);
  const [aiDiffData, setAiDiffData] = useState<any | null>(null);

  const docsQ = useQuery({
    queryKey: ["documents-all-review"],
    queryFn: () => apiFetch<any>("/documents?page_size=100"),
  });

  const contentQ = useQuery({
    queryKey: ["doc-content", docId],
    queryFn: () => apiFetch<any>(`/documents/${docId}/content`),
    enabled: !!docId,
  });

  const revisionsQ = useQuery({
    queryKey: ["doc-revisions", docId],
    queryFn: () => apiFetch<any[]>(`/documents/${docId}/revisions`),
    enabled: !!docId,
  });

  useEffect(() => {
    const layers = contentQ.data?.layers;
    if (layers) {
      const preferred = layers.reviewed || layers.normalized || layers.raw_extracted;
      setEditedText(preferred?.plain_text || "");
      setEditedMarkdown(preferred?.markdown_text || "");
    }
  }, [contentQ.data]);

  const saveMut = useMutation({
    mutationFn: (approve: boolean) =>
      apiFetch(`/documents/${docId}/review`, {
        method: "PUT",
        body: JSON.stringify({
          plain_text: editedText,
          markdown_text: editedMarkdown,
          change_note: changeNote,
          approve_review: approve,
        }),
      }),
    onSuccess: (res: any) => {
      qc.invalidateQueries({ queryKey: ["doc-content", docId] });
      qc.invalidateQueries({ queryKey: ["doc-revisions", docId] });
      notify(`Revisi #${res.revision_number} tersimpan di layer 'reviewed' (raw_extracted tidak ditimpa).`, "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const reOcrMut = useMutation({
    mutationFn: (pageNum: number) =>
      apiFetch(`/documents/${docId}/pages/${pageNum}/re-ocr`, {
        method: "POST",
        body: JSON.stringify({ engine: "rapidocr", languages: ["id", "en"], dpi: 250, deskew: true, denoise: true, contrast: true }),
      }),
    onSuccess: (res: any) => {
      qc.invalidateQueries({ queryKey: ["doc-content", docId] });
      notify(
        `Re-OCR halaman ${res.page_number} selesai (${res.ocr_engine}, confidence=${res.ocr_confidence ?? "N/A"}).`,
        "success"
      );
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const markIrrelMut = useMutation({
    mutationFn: ({ pageNum, is_irrelevant }: { pageNum: number; is_irrelevant: boolean }) =>
      apiFetch(`/documents/${docId}/pages/${pageNum}`, {
        method: "PATCH",
        body: JSON.stringify({ is_irrelevant }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["doc-content", docId] });
      notify("Status relevansi halaman diperbarui.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const aiNormMut = useMutation({
    mutationFn: () => apiFetch<any>(`/documents/${docId}/suggest-normalization`, { method: "POST" }),
    onSuccess: (res) => {
      if (!res.available) {
        notify(res.message || "Ollama lokal tidak tersedia.", "error");
        return;
      }
      setAiDiffData(res);
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const pages = contentQ.data?.pages || [];
  const sections = contentQ.data?.sections || [];
  const blocks = contentQ.data?.blocks || [];
  const currentPageObj = pages.find((p: any) => p.page_number === selectedPage) || pages[0];
  const rawLayer = contentQ.data?.layers?.raw_extracted;

  // Keyboard navigation (← / →) across document pages when not editing text
  useEffect(() => {
    if (!pages.length) return;
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if (e.key === "ArrowLeft") {
        setSelectedPage((p) => Math.max(1, p - 1));
      } else if (e.key === "ArrowRight") {
        setSelectedPage((p) => Math.min(pages.length, p + 1));
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [pages.length]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">Document Review (Visual 3-Panel Editor)</h1>
          <p className="text-xs text-muted-foreground">
            Bandingkan dokumen asli dengan hasil ekstraksi/OCR. Edit tersimpan di layer <strong>reviewed</strong> tanpa menimpa <strong>raw_extracted</strong>.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Select value={docId} onChange={(e) => { setDocId(e.target.value); setSelectedPage(1); }} className="w-72">
            <option value="">-- Pilih Dokumen --</option>
            {(docsQ.data?.items || []).map((d: any) => (
              <option key={d.id} value={d.id}>
                {d.title} ({d.filename}) [{d.status}]
              </option>
            ))}
          </Select>
          {docId && (
            <>
              <a href={buildAuthedUrl(`/documents/${docId}/download`)} target="_blank" rel="noreferrer">
                <Button size="sm" variant="outline">
                  <Download className="h-3.5 w-3.5" /> File Asli
                </Button>
              </a>
              <a href={buildAuthedUrl(`/documents/${docId}/export?format=md`)} target="_blank" rel="noreferrer">
                <Button size="sm" variant="outline">
                  <Download className="h-3.5 w-3.5" /> Export MD
                </Button>
              </a>
              <Button size="sm" variant="outline" onClick={() => saveMut.mutate(false)} disabled={saveMut.isPending}>
                <Save className="h-3.5 w-3.5" /> Simpan Revisi
              </Button>
              <Button size="sm" onClick={() => saveMut.mutate(true)} disabled={saveMut.isPending}>
                <Check className="h-3.5 w-3.5" /> Simpan & Setujui Review
              </Button>
            </>
          )}
        </div>
      </div>

      {!docId ? (
        <Card>
          <CardContent className="py-16 text-center text-sm text-muted-foreground">
            Pilih dokumen pada dropdown di atas untuk membuka Visual 3-Panel Document Editor.
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-4 lg:grid-cols-12">
          {/* PANEL KIRI: Halaman & Outline */}
          <Card className="lg:col-span-3">
            <CardContent className="p-3 space-y-4 max-h-[720px] overflow-y-auto">
              <div>
                <div className="mb-2 flex items-center justify-between text-xs font-semibold">
                  <span>Daftar Halaman ({pages.length})</span>
                  {contentQ.data?.ocr_summary?.ocr_pages_count > 0 && (
                    <Badge variant="info">OCR: {contentQ.data.ocr_summary.ocr_pages_count}</Badge>
                  )}
                </div>
                <div className="space-y-1">
                  {pages.map((p: any) => (
                    <button
                      key={p.page_number}
                      onClick={() => setSelectedPage(p.page_number)}
                      className={`w-full rounded border px-2.5 py-2 text-left text-xs transition ${
                        selectedPage === p.page_number ? "border-primary bg-blue-50" : "hover:bg-slate-50"
                      } ${p.is_irrelevant ? "opacity-50 line-through" : ""}`}
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-semibold">Hal. {p.page_number}</span>
                        <Badge variant={p.page_type === "scanned" ? "warning" : "outline"}>{p.page_type}</Badge>
                      </div>
                      <div className="mt-0.5 text-[11px] text-muted-foreground">
                        {p.ocr_applied
                          ? `OCR: ${p.ocr_engine} (conf: ${p.ocr_confidence != null ? (p.ocr_confidence * 100).toFixed(1) + "%" : "N/A"})`
                          : `Text layer: ${p.text_layer_quality != null ? (p.text_layer_quality * 100).toFixed(0) + "%" : "-"}`}
                      </div>
                    </button>
                  ))}
                </div>
              </div>

              <div className="border-t pt-3">
                <div className="mb-2 text-xs font-semibold">Outline & Struktur ({sections.length})</div>
                <div className="space-y-1">
                  {sections.map((s: any) => (
                    <button
                      key={s.id}
                      onClick={() => setSelectedPage(s.page_start)}
                      className="block w-full truncate rounded px-2 py-1 text-left text-xs hover:bg-slate-100"
                      style={{ paddingLeft: `${Math.min(s.level, 4) * 10}px` }}
                    >
                      <span className="text-[10px] uppercase text-primary mr-1">{s.section_type}</span>
                      {s.title}
                    </button>
                  ))}
                  {sections.length === 0 && (
                    <div className="text-[11px] text-muted-foreground">Tidak ada outline heading terdeteksi.</div>
                  )}
                </div>
              </div>
            </CardContent>
          </Card>

          {/* PANEL TENGAH: Preview Dokumen Asli */}
          <Card className="lg:col-span-4">
            <CardContent className="p-3 space-y-3">
              <div className="flex items-center justify-between gap-2 border-b pb-2">
                <div className="text-xs font-semibold">
                  Preview Asli — Hal. {currentPageObj?.page_number ?? 1}
                </div>
                <div className="flex items-center gap-1">
                  <Button size="sm" variant="ghost" onClick={() => setZoom((z) => Math.max(50, z - 20))}>
                    <ZoomOut className="h-3.5 w-3.5" />
                  </Button>
                  <span className="text-[11px] w-10 text-center">{zoom}%</span>
                  <Button size="sm" variant="ghost" onClick={() => setZoom((z) => Math.min(200, z + 20))}>
                    <ZoomIn className="h-3.5 w-3.5" />
                  </Button>
                </div>
              </div>

              <div className="h-[520px] overflow-auto rounded-lg border bg-slate-100 p-2 flex items-start justify-center">
                {currentPageObj?.has_preview ? (
                  <img
                    src={buildAuthedUrl(`/documents/${docId}/pages/${currentPageObj.page_number}/preview`)}
                    alt={`Page ${currentPageObj.page_number}`}
                    style={{ width: `${zoom}%` }}
                    className="rounded shadow bg-white"
                  />
                ) : (
                  <div className="p-6 text-center text-xs text-muted-foreground space-y-3">
                    <p>Preview gambar halaman hanya tersedia untuk PDF & berkas gambar.</p>
                    <pre className="max-h-96 overflow-auto whitespace-pre-wrap rounded bg-white p-3 text-left text-[11px] text-slate-800 border">
                      {currentPageObj?.raw_text || "(Tidak ada teks mentah pada halaman ini)"}
                    </pre>
                  </div>
                )}
              </div>

              {currentPageObj && (
                <div className="space-y-2 pt-1">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => reOcrMut.mutate(currentPageObj.page_number)}
                      disabled={reOcrMut.isPending}
                    >
                      <ScanLine className="h-3.5 w-3.5" />
                      {reOcrMut.isPending ? "Menjalankan OCR..." : "OCR Ulang Halaman"}
                    </Button>
                    {(currentPageObj.bounding_boxes || []).length > 0 && (
                      <Button
                        size="sm"
                        variant={showBboxes ? "primary" : "outline"}
                        onClick={() => setShowBboxes((v) => !v)}
                      >
                        <BoxSelect className="h-3.5 w-3.5" /> BBox ({currentPageObj.bounding_boxes.length})
                      </Button>
                    )}
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() =>
                        markIrrelMut.mutate({
                          pageNum: currentPageObj.page_number,
                          is_irrelevant: !currentPageObj.is_irrelevant,
                        })
                      }
                    >
                      {currentPageObj.is_irrelevant ? "Tandai Relevan" : "Tidak Relevan"}
                    </Button>
                  </div>
                  {showBboxes && (currentPageObj.bounding_boxes || []).length > 0 && (
                    <div className="max-h-36 overflow-y-auto rounded border bg-slate-50 p-2 text-[11px] space-y-1">
                      <div className="font-semibold text-slate-700">Koordinat &amp; Confidence OCR per Baris:</div>
                      {currentPageObj.bounding_boxes.map((bb: any, idx: number) => (
                        <div key={idx} className="flex items-center justify-between gap-2 border-b pb-1 last:border-0">
                          <span className="truncate">{bb.text}</span>
                          <Badge variant={bb.confidence != null && bb.confidence < 0.7 ? "warning" : "success"}>
                            {bb.confidence != null ? `${(bb.confidence * 100).toFixed(1)}%` : "N/A"}
                          </Badge>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </CardContent>
          </Card>

          {/* PANEL KANAN: Editor Teks, Markdown, Raw (Immutable), Blocks & Revisi */}
          <Card className="lg:col-span-5">
            <CardContent className="p-3 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b pb-2">
                <div className="flex flex-wrap gap-1">
                  {[
                    { id: "editor", label: "Reviewed Editor" },
                    { id: "markdown", label: "Markdown" },
                    { id: "raw", label: "Raw (Immutable)" },
                    { id: "blocks", label: `Blocks (${blocks.length})` },
                    { id: "revisions", label: `Revisi (${(revisionsQ.data || []).length})` },
                  ].map((tab) => (
                    <button
                      key={tab.id}
                      onClick={() => setActiveTab(tab.id as any)}
                      className={`rounded px-2.5 py-1 text-xs font-medium ${
                        activeTab === tab.id ? "bg-primary text-white" : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                      }`}
                    >
                      {tab.label}
                    </button>
                  ))}
                </div>
                <StatusBadge status={contentQ.data?.document?.status} />
              </div>

              {activeTab === "editor" && (
                <div className="space-y-2">
                  <div className="flex flex-wrap gap-1.5">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() =>
                        setEditedText((txt) =>
                          txt
                            .replace(/\n{3,}/g, "\n\n")
                            .replace(/[ \t]+/g, " ")
                            .trim()
                        )
                      }
                    >
                      <Wand2 className="h-3 w-3" /> Rapikan Spasi/Baris
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() =>
                        setEditedText((txt) => txt.replace(/([^\n])\n([^\n#(0-9-])/g, "$1 $2"))
                      }
                    >
                      Gabung Paragraf Terputus
                    </Button>
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => aiNormMut.mutate()}
                      disabled={aiNormMut.isPending}
                    >
                      <Sparkles className="h-3 w-3" />
                      {aiNormMut.isPending ? "Menganalisis (Ollama)..." : "Saran AI Lokal (Diff)"}
                    </Button>
                  </div>
                  <Textarea
                    value={editedText}
                    onChange={(e) => setEditedText(e.target.value)}
                    className="min-h-[440px] font-mono text-xs leading-relaxed"
                  />
                  <div className="flex items-center gap-2">
                    <input
                      className="flex-1 rounded border px-2.5 py-1.5 text-xs"
                      value={changeNote}
                      onChange={(e) => setChangeNote(e.target.value)}
                      placeholder="Catatan revisi..."
                    />
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => {
                        const norm = contentQ.data?.layers?.normalized;
                        if (norm) setEditedText(norm.plain_text);
                      }}
                    >
                      <RefreshCw className="h-3.5 w-3.5" /> Reset ke Normalized
                    </Button>
                  </div>
                </div>
              )}

              {activeTab === "markdown" && (
                <Textarea
                  value={editedMarkdown}
                  onChange={(e) => setEditedMarkdown(e.target.value)}
                  className="min-h-[520px] font-mono text-xs leading-relaxed"
                />
              )}

              {activeTab === "raw" && (
                <div className="space-y-2">
                  <div className="rounded bg-amber-50 border border-amber-200 p-2 text-[11px] text-amber-800">
                    Layer <strong>raw_extracted</strong> bersifat read-only dan tidak pernah ditimpa oleh edit operator.
                  </div>
                  <pre className="h-[480px] overflow-auto whitespace-pre-wrap rounded border bg-slate-50 p-3 font-mono text-xs">
                    {rawLayer?.plain_text || "Belum ada raw_extracted content."}
                  </pre>
                </div>
              )}

              {activeTab === "blocks" && (
                <div className="max-h-[520px] overflow-y-auto space-y-2">
                  {blocks.map((b: any) => (
                    <div key={b.id} className="rounded border p-2.5 text-xs">
                      <div className="flex items-center justify-between text-[11px] text-muted-foreground mb-1">
                        <Badge variant="outline">{b.type}</Badge>
                        <span>
                          Hal {b.page_start} · {(b.section_path || []).join(" > ")}
                        </span>
                      </div>
                      <p className="whitespace-pre-wrap">{b.content}</p>
                    </div>
                  ))}
                </div>
              )}

              {activeTab === "revisions" && (
                <div className="max-h-[520px] overflow-y-auto space-y-2">
                  {(revisionsQ.data || []).map((r: any) => (
                    <div key={r.id} className="flex items-center justify-between rounded border p-2.5 text-xs">
                      <div>
                        <div className="font-semibold">
                          Layer: {r.layer} (Rev #{r.revision_number})
                        </div>
                        <div className="text-[11px] text-muted-foreground">
                          {r.change_note} · {r.char_count} karakter
                        </div>
                      </div>
                      <span className="font-mono text-[10px] text-muted-foreground">
                        {(r.content_hash || "").slice(0, 10)}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      )}

      {/* AI Normalization Suggestion Diff Modal (Human-Approved Only) */}
      <Modal
        open={!!aiDiffData}
        title={`Saran Normalisasi AI Lokal (${aiDiffData?.model || "Ollama"}) — Wajib Persetujuan Operator`}
        onClose={() => setAiDiffData(null)}
      >
        <div className="space-y-3 text-xs">
          <div className="rounded border border-amber-200 bg-amber-50 p-2.5 text-amber-900">
            Sistem <strong>tidak pernah menulis ulang dokumen secara otomatis</strong>. Periksa perubahan di bawah sebelum memutuskan apakah akan menerapkannya ke editor.
          </div>
          <div>
            <div className="font-semibold mb-1">Unified Diff:</div>
            <pre className="max-h-56 overflow-auto rounded bg-slate-950 p-3 font-mono text-[11px] text-emerald-300 whitespace-pre-wrap">
              {aiDiffData?.unified_diff || "(Tidak ada perubahan yang disarankan)"}
            </pre>
          </div>
          <div className="flex justify-end gap-2 pt-2 border-t">
            <Button variant="outline" onClick={() => setAiDiffData(null)}>Tolak Saran</Button>
            <Button
              onClick={() => {
                if (aiDiffData?.suggested_text) {
                  setEditedText(aiDiffData.suggested_text);
                  setChangeNote(`Terapkan saran normalisasi (${aiDiffData.model}) — disetujui operator`);
                  notify("Saran diterapkan ke editor. Klik 'Simpan & Setujui Review' untuk menyimpan permanen.", "info");
                }
                setAiDiffData(null);
              }}
            >
              Terapkan ke Editor (Belum Disimpan)
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}

export default function ReviewPage() {
  return (
    <Suspense fallback={<div className="p-6 text-xs text-muted-foreground">Memuat Document Review...</div>}>
      <DocumentReviewInner />
    </Suspense>
  );
}

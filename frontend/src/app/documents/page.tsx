"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen, Download, FileDown, History, Play, RefreshCw, Scissors, Trash2, Upload } from "lucide-react";
import { apiFetch, buildAuthedUrl } from "@/lib/api";
import { useApp } from "@/components/providers";
import {
  Badge,
  Button,
  Card,
  CardContent,
  ConfirmDialog,
  EmptyState,
  Input,
  Modal,
  Select,
  Skeleton,
  StatusBadge,
} from "@/components/ui/primitives";

function DocumentsContent() {
  const { notify, t } = useApp();
  const qc = useQueryClient();
  const searchParams = useSearchParams();
  const urlQ = searchParams.get("q") || "";

  const [kbId, setKbId] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [q, setQ] = useState(urlQ);
  const [page, setPage] = useState(1);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);

  // Sync URL ?q= from Global Search in Header
  useEffect(() => {
    setQ(urlQ);
    setPage(1);
  }, [urlQ]);

  // Modals & Confirm Dialogs
  const [versionModalDocId, setVersionModalDocId] = useState<string | null>(null);
  const [uploadV2Doc, setUploadV2Doc] = useState<any | null>(null);
  const [v2File, setV2File] = useState<File | null>(null);
  const [exportDoc, setExportDoc] = useState<any | null>(null);
  const [confirmDeleteDoc, setConfirmDeleteDoc] = useState<any | null>(null);
  const [confirmBulkDelete, setConfirmBulkDelete] = useState(false);

  const kbsQ = useQuery({
    queryKey: ["knowledge-bases"],
    queryFn: () => apiFetch<any[]>("/knowledge-bases"),
  });

  const docsQ = useQuery({
    queryKey: ["documents", kbId, statusFilter, q, page],
    queryFn: () => {
      const params = new URLSearchParams({ page: String(page), page_size: "25" });
      if (kbId) params.set("knowledge_base_id", kbId);
      if (statusFilter) params.set("status_filter", statusFilter);
      if (q) params.set("q", q);
      return apiFetch<any>(`/documents?${params.toString()}`);
    },
  });

  const docDetailQ = useQuery({
    queryKey: ["doc-detail-versions", versionModalDocId],
    queryFn: () => apiFetch<any>(`/documents/${versionModalDocId}`),
    enabled: !!versionModalDocId,
  });

  const processMut = useMutation({
    mutationFn: (docId: string) =>
      apiFetch(`/documents/${docId}/process`, {
        method: "POST",
        body: JSON.stringify({ run_sync: false }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["documents"] });
      notify("Pemrosesan dokumen dimulai.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const uploadV2Mut = useMutation({
    mutationFn: () => {
      if (!uploadV2Doc || !v2File) throw new Error("Pilih berkas versi baru terlebih dahulu.");
      const form = new FormData();
      form.append("knowledge_base_id", uploadV2Doc.knowledge_base_id);
      form.append("target_document_id", uploadV2Doc.id);
      form.append("auto_process", "true");
      form.append("file", v2File);
      return apiFetch<any>("/documents/upload", { method: "POST", body: form });
    },
    onSuccess: (res) => {
      setUploadV2Doc(null);
      setV2File(null);
      qc.invalidateQueries({ queryKey: ["documents"] });
      notify(`Versi baru v${res.version_number} berhasil diunggah dan mulai diproses.`, "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const deleteMut = useMutation({
    mutationFn: (docId: string) => apiFetch(`/documents/${docId}`, { method: "DELETE" }),
    onSuccess: () => {
      setConfirmDeleteDoc(null);
      qc.invalidateQueries({ queryKey: ["documents"] });
      qc.invalidateQueries({ queryKey: ["system-stats"] });
      notify("Dokumen beserta vector Qdrant terkait berhasil dihapus.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const bulkMut = useMutation({
    mutationFn: (action: string) =>
      apiFetch("/documents/bulk-action", {
        method: "POST",
        body: JSON.stringify({ document_ids: selectedIds, action }),
      }),
    onSuccess: (res: any) => {
      setConfirmBulkDelete(false);
      setSelectedIds([]);
      qc.invalidateQueries({ queryKey: ["documents"] });
      qc.invalidateQueries({ queryKey: ["system-stats"] });
      notify(`Bulk action '${res.action}' selesai pada ${res.count} dokumen.`, "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const items = docsQ.data?.items || [];

  const toggleSelect = (id: string) => {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">{t("docs_title")}</h1>
          <p className="text-xs text-muted-foreground">{t("docs_subtitle")}</p>
        </div>
        <div className="flex items-center gap-2">
          {selectedIds.length > 0 && (
            <>
              <Button size="sm" variant="secondary" onClick={() => bulkMut.mutate("process")}>
                Proses ({selectedIds.length})
              </Button>
              <Button size="sm" variant="destructive" onClick={() => setConfirmBulkDelete(true)}>
                Hapus ({selectedIds.length})
              </Button>
            </>
          )}
          <Button size="sm" variant="outline" onClick={() => docsQ.refetch()}>
            <RefreshCw className="h-3.5 w-3.5" /> {t("refresh")}
          </Button>
        </div>
      </div>

      {/* Filters */}
      <Card>
        <CardContent className="p-4 grid gap-3 sm:grid-cols-4">
          <Input
            placeholder="Cari judul atau nama berkas..."
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setPage(1);
            }}
          />
          <Select value={kbId} onChange={(e) => { setKbId(e.target.value); setPage(1); }}>
            <option value="">Semua Knowledge Base</option>
            {(kbsQ.data || []).map((kb) => (
              <option key={kb.id} value={kb.id}>{kb.name}</option>
            ))}
          </Select>
          <Select value={statusFilter} onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}>
            <option value="">Semua Status</option>
            {["UPLOADED", "QUEUED", "PROCESSING", "OCR_REQUIRED", "EXTRACTED", "REVIEW_REQUIRED", "CHUNKED", "EMBEDDING", "INDEXED", "READY_FOR_APPROVAL", "PUBLISHED", "FAILED", "ARCHIVED"].map((st) => (
              <option key={st} value={st}>{st}</option>
            ))}
          </Select>
          <div className="flex items-center justify-end text-xs text-muted-foreground">
            Total: <strong className="ml-1 text-foreground">{docsQ.data?.total ?? 0}</strong> dokumen
          </div>
        </CardContent>
      </Card>

      {/* Table */}
      <Card>
        <CardContent className="p-0 overflow-x-auto">
          {docsQ.isLoading ? (
            <div className="p-4 space-y-2.5">
              <Skeleton className="h-10 w-full" />
              <Skeleton className="h-10 w-full" />
              <Skeleton className="h-10 w-full" />
            </div>
          ) : items.length === 0 ? (
            <div className="p-6">
              <EmptyState
                title="Belum ada dokumen yang cocok"
                description={
                  q
                    ? `Tidak ditemukan dokumen untuk kata kunci "${q}". Coba ubah kata kunci atau bersihkan filter.`
                    : "Unggah dokumen pertama Anda di halaman Import Dokumen untuk memulai pipeline 24-stage."
                }
                action={
                  <Link href="/import">
                    <Button size="sm">Buka Import Dokumen</Button>
                  </Link>
                }
              />
            </div>
          ) : (
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b bg-slate-50 text-left text-muted-foreground">
                  <th className="p-3 w-8">
                    <input
                      type="checkbox"
                      checked={items.length > 0 && selectedIds.length === items.length}
                      onChange={(e) => setSelectedIds(e.target.checked ? items.map((d: any) => d.id) : [])}
                    />
                  </th>
                  <th className="p-3">Dokumen</th>
                  <th className="p-3">Tipe / Bahasa</th>
                  <th className="p-3">Versi</th>
                  <th className="p-3">Hal / Chunk</th>
                  <th className="p-3">Status</th>
                  <th className="p-3 text-right">Aksi</th>
                </tr>
              </thead>
              <tbody>
                {items.map((doc: any) => (
                  <tr key={doc.id} className="border-b last:border-0 hover:bg-slate-50/70">
                    <td className="p-3">
                      <input type="checkbox" checked={selectedIds.includes(doc.id)} onChange={() => toggleSelect(doc.id)} />
                    </td>
                    <td className="p-3">
                      <div className="font-semibold text-slate-900">{doc.title}</div>
                      <div className="text-[11px] text-muted-foreground">
                        {doc.filename} · {(doc.file_size_bytes / 1024).toFixed(1)} KB
                        {doc.is_supported === false && (
                          <span className="ml-2 text-rose-600 font-medium">UNSUPPORTED: {doc.unsupported_reason}</span>
                        )}
                      </div>
                    </td>
                    <td className="p-3">
                      <div>{doc.document_type}</div>
                      <div className="text-[11px] text-muted-foreground uppercase">{doc.language}</div>
                    </td>
                    <td className="p-3">
                      <button
                        onClick={() => setVersionModalDocId(doc.id)}
                        className="inline-flex items-center gap-1 rounded bg-slate-100 px-2 py-0.5 font-semibold hover:bg-blue-100 text-primary"
                        title="Lihat Riwayat Versi"
                      >
                        v{doc.current_version_number} <History className="h-3 w-3" />
                      </button>
                    </td>
                    <td className="p-3">{doc.page_count} hal · {doc.chunk_count} chunk</td>
                    <td className="p-3"><StatusBadge status={doc.status} /></td>
                    <td className="p-3 text-right">
                      <div className="inline-flex flex-wrap items-center justify-end gap-1">
                        <Button size="sm" variant="outline" title="Proses Pipeline" onClick={() => processMut.mutate(doc.id)}>
                          <Play className="h-3 w-3" />
                        </Button>
                        <Button size="sm" variant="outline" title="Upload Versi Baru (v2)" onClick={() => setUploadV2Doc(doc)}>
                          <Upload className="h-3 w-3" />
                        </Button>
                        <Link href={`/review?docId=${doc.id}`}>
                          <Button size="sm" variant="outline" title="Document Review">
                            <BookOpen className="h-3 w-3" />
                          </Button>
                        </Link>
                        <Link href={`/chunks?docId=${doc.id}`}>
                          <Button size="sm" variant="outline" title="Chunk Editor">
                            <Scissors className="h-3 w-3" />
                          </Button>
                        </Link>
                        <a href={buildAuthedUrl(`/documents/${doc.id}/download`)} target="_blank" rel="noreferrer">
                          <Button size="sm" variant="ghost" title="Unduh File Asli (Immutable)">
                            <FileDown className="h-3 w-3" />
                          </Button>
                        </a>
                        <Button size="sm" variant="ghost" title="Export 6 Format (TXT/MD/JSON/JSONL/CSV/HTML)" onClick={() => setExportDoc(doc)}>
                          <Download className="h-3 w-3" />
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          className="text-rose-600 hover:bg-rose-50"
                          title="Hapus Dokumen & Vector"
                          onClick={() => setConfirmDeleteDoc(doc)}
                        >
                          <Trash2 className="h-3 w-3" />
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </CardContent>
      </Card>

      {/* Pagination */}
      {(docsQ.data?.total ?? 0) > 25 && (
        <div className="flex items-center justify-between text-xs">
          <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Sebelumnya</Button>
          <span>Halaman {page}</span>
          <Button size="sm" variant="outline" disabled={page * 25 >= (docsQ.data?.total ?? 0)} onClick={() => setPage((p) => p + 1)}>Berikutnya</Button>
        </div>
      )}

      {/* Upload New Version (v2) Modal */}
      <Modal open={!!uploadV2Doc} title={`Upload Versi Baru — ${uploadV2Doc?.title || ""}`} onClose={() => setUploadV2Doc(null)}>
        <div className="space-y-4 text-xs">
          <p className="text-muted-foreground">
            Saat ini versi aktif: <strong>v{uploadV2Doc?.current_version_number}</strong>. File revisi yang diunggah akan tersimpan sebagai versi baru (<strong>v{(uploadV2Doc?.current_version_number || 1) + 1}</strong>) tanpa menimpa versi sebelumnya dan tanpa menggandakan vector.
          </p>
          <input type="file" onChange={(e) => setV2File(e.target.files?.[0] || null)} className="block w-full text-xs" />
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => setUploadV2Doc(null)}>Batal</Button>
            <Button onClick={() => uploadV2Mut.mutate()} disabled={!v2File || uploadV2Mut.isPending}>
              {uploadV2Mut.isPending ? "Mengunggah..." : "Unggah & Proses Versi Baru"}
            </Button>
          </div>
        </div>
      </Modal>

      {/* Version History Modal */}
      <Modal open={!!versionModalDocId} title={`Riwayat Versi — ${docDetailQ.data?.title || ""}`} onClose={() => setVersionModalDocId(null)}>
        <div className="space-y-2 text-xs">
          {(docDetailQ.data?.versions || []).map((v: any) => (
            <div key={v.id} className="flex items-center justify-between gap-2 rounded border p-3">
              <div>
                <div className="font-semibold">Versi v{v.version_number} — {v.filename}</div>
                <div className="text-[11px] text-muted-foreground font-mono">
                  SHA-256: {v.sha256_checksum.slice(0, 24)}... · {(v.file_size_bytes / 1024).toFixed(1)} KB · {v.page_count} hal
                </div>
              </div>
              <div className="flex items-center gap-2">
                <a
                  href={buildAuthedUrl(`/documents/${versionModalDocId}/download?version_number=${v.version_number}`)}
                  target="_blank"
                  rel="noreferrer"
                >
                  <Button size="sm" variant="outline"><FileDown className="h-3 w-3" /> Unduh</Button>
                </a>
                <StatusBadge status={v.status} />
              </div>
            </div>
          ))}
        </div>
      </Modal>

      {/* Export 6 Format Modal */}
      <Modal open={!!exportDoc} title={`Export Intermediate Format — ${exportDoc?.title || ""}`} onClose={() => setExportDoc(null)}>
        <div className="space-y-3 text-xs">
          <p className="text-muted-foreground">Pilih salah satu dari 6 format ekspor Intermediate Document Representation (atau unduh berkas asli):</p>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
            {[
              { fmt: "txt", label: "Plain Text (.txt)" },
              { fmt: "md", label: "Markdown (.md)" },
              { fmt: "json", label: "Intermediate JSON (.json)" },
              { fmt: "jsonl", label: "Chunks JSONL (.jsonl)" },
              { fmt: "csv", label: "Chunks/Blocks CSV (.csv)" },
              { fmt: "html", label: "Clean HTML (.html)" },
            ].map((item) => (
              <a
                key={item.fmt}
                href={buildAuthedUrl(`/documents/${exportDoc?.id}/export?format=${item.fmt}`)}
                target="_blank"
                rel="noreferrer"
              >
                <Button variant="outline" size="sm" className="w-full justify-start">
                  <Download className="h-3.5 w-3.5" /> {item.label}
                </Button>
              </a>
            ))}
          </div>
          <div className="pt-2 border-t flex items-center justify-between">
            <a href={buildAuthedUrl(`/documents/${exportDoc?.id}/download`)} target="_blank" rel="noreferrer">
              <Badge variant="info">Unduh File Asli (Immutable)</Badge>
            </a>
            <Button size="sm" variant="ghost" onClick={() => setExportDoc(null)}>Tutup</Button>
          </div>
        </div>
      </Modal>

      <ConfirmDialog
        open={!!confirmDeleteDoc}
        title="Hapus Dokumen & Vector Terkait?"
        description={`Dokumen '${confirmDeleteDoc?.filename || ""}' beserta seluruh chunk dan vector point Qdrant terkait akan dihapus bersih tanpa meninggalkan orphan vector.`}
        confirmLabel="Ya, Hapus Dokumen"
        busy={deleteMut.isPending}
        onCancel={() => setConfirmDeleteDoc(null)}
        onConfirm={() => confirmDeleteDoc && deleteMut.mutate(confirmDeleteDoc.id)}
      />

      <ConfirmDialog
        open={confirmBulkDelete}
        title={`Hapus ${selectedIds.length} Dokumen Terpilih?`}
        description="Seluruh dokumen yang dicentang beserta chunk dan vector terkait akan dihapus. Tindakan ini tidak dapat dibatalkan."
        confirmLabel={`Ya, Hapus ${selectedIds.length} Dokumen`}
        busy={bulkMut.isPending}
        onCancel={() => setConfirmBulkDelete(false)}
        onConfirm={() => bulkMut.mutate("delete")}
      />
    </div>
  );
}

export default function DocumentsPage() {
  return (
    <Suspense fallback={<div className="p-6 text-xs text-muted-foreground">Memuat Document Library...</div>}>
      <DocumentsContent />
    </Suspense>
  );
}

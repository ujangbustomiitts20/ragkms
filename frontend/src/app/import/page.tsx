"use client";

import React, { useRef, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { FolderInput, FolderUp, UploadCloud, X } from "lucide-react";
import { API_BASE, apiFetch, getStoredToken } from "@/lib/api";
import { useApp } from "@/components/providers";
import { Badge, Button, Card, CardContent, CardHeader, Input, ProgressBar, Select } from "@/components/ui/primitives";

export default function ImportPage() {
  const { notify } = useApp();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const folderInputRef = useRef<HTMLInputElement>(null);

  const [kbId, setKbId] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [docType, setDocType] = useState("general");
  const [language, setLanguage] = useState("id");
  const [autoProcess, setAutoProcess] = useState(true);
  const [mode, setMode] = useState("semi_automatic");
  const [localDir, setLocalDir] = useState("/home/llm/appvectordata/sample_data");
  const [results, setResults] = useState<any[]>([]);
  const [uploadPct, setUploadPct] = useState<number | null>(null);

  const kbsQ = useQuery({
    queryKey: ["knowledge-bases"],
    queryFn: () => apiFetch<any[]>("/knowledge-bases"),
  });

  const uploadWithProgress = (url: string, form: FormData): Promise<any> =>
    new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", `${API_BASE}${url}`);
      const token = getStoredToken();
      if (token) xhr.setRequestHeader("Authorization", `Bearer ${token}`);
      xhr.upload.onprogress = (ev) => {
        if (ev.lengthComputable) {
          setUploadPct(Math.round((ev.loaded / ev.total) * 100));
        }
      };
      xhr.onload = () => {
        setUploadPct(null);
        try {
          const parsed = JSON.parse(xhr.responseText || "{}");
          if (xhr.status >= 200 && xhr.status < 300) resolve(parsed);
          else reject(new Error(parsed.detail || `HTTP ${xhr.status}`));
        } catch {
          reject(new Error(`Upload gagal (HTTP ${xhr.status})`));
        }
      };
      xhr.onerror = () => {
        setUploadPct(null);
        reject(new Error("Koneksi jaringan gagal saat mengunggah."));
      };
      xhr.send(form);
    });

  const uploadMut = useMutation({
    mutationFn: async () => {
      if (!kbId) throw new Error("Pilih Knowledge Base terlebih dahulu.");
      if (files.length === 0) throw new Error("Pilih minimal 1 berkas untuk diunggah.");
      setUploadPct(5);
      const form = new FormData();
      form.append("knowledge_base_id", kbId);
      form.append("document_type", docType);
      form.append("language", language);
      form.append("auto_process", String(autoProcess));
      form.append("mode", mode);
      if (files.length === 1) {
        form.append("file", files[0]);
        const res = await uploadWithProgress("/documents/upload", form);
        return res.items ? res.items : [res];
      }
      files.forEach((f) => form.append("files", f));
      const res = await uploadWithProgress("/documents/bulk-upload", form);
      return res.items || [];
    },
    onSuccess: (items: any[]) => {
      setResults(items);
      setFiles([]);
      notify(`${items.length} berkas berhasil diproses saat ingestion.`, "success");
    },
    onError: (e: any) => {
      setUploadPct(null);
      notify(e.message, "error");
    },
  });

  const localImportMut = useMutation({
    mutationFn: () => {
      if (!kbId) throw new Error("Pilih Knowledge Base terlebih dahulu.");
      return apiFetch<any>("/documents/import-local", {
        method: "POST",
        body: JSON.stringify({
          knowledge_base_id: kbId,
          directory_path: localDir,
          recursive: false,
          auto_process: autoProcess,
        }),
      });
    },
    onSuccess: (res: any) => {
      setResults(res.items || []);
      notify(`Import lokal selesai (${res.count} berkas).`, "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    const dropped = Array.from(e.dataTransfer.files || []);
    if (dropped.length) setFiles((prev) => [...prev, ...dropped]);
  };

  const removeFileAt = (idx: number) => {
    setFiles((prev) => prev.filter((_, i) => i !== idx));
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold">Import Dokumen</h1>
        <p className="text-xs text-muted-foreground">
          Mendukung PDF (digital, scan, campuran), DOCX/DOC, XLSX/XLS, CSV, PPTX/PPT, TXT, MD, HTML, JSON, XML, RTF, JPG/PNG/TIFF/WEBP, dan arsip ZIP.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader
            title="Upload Berkas (Single, Multiple, Drag & Drop, Folder, ZIP)"
            description="Validasi MIME, SHA-256 checksum, deteksi duplikat, proteksi ZIP bomb, dan penyimpanan file asli immutable."
          />
          <CardContent className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium">Knowledge Base Tujuan *</label>
                <Select value={kbId} onChange={(e) => setKbId(e.target.value)}>
                  <option value="">-- Pilih Knowledge Base --</option>
                  {(kbsQ.data || []).map((kb) => (
                    <option key={kb.id} value={kb.id}>
                      {kb.name} ({kb.template_key})
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium">Jenis Dokumen</label>
                <Select value={docType} onChange={(e) => setDocType(e.target.value)}>
                  <option value="general">Umum</option>
                  <option value="regulation">Peraturan Pemerintah / Hukum</option>
                  <option value="sop">SOP & Kebijakan</option>
                  <option value="academic">Akademik / Penelitian</option>
                  <option value="technical">Dokumentasi Teknis</option>
                  <option value="manual">Buku & Manual</option>
                </Select>
              </div>
            </div>

            <div
              onDragOver={(e) => e.preventDefault()}
              onDrop={handleDrop}
              onClick={() => fileInputRef.current?.click()}
              className="flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-300 bg-slate-50/70 p-10 text-center transition hover:border-primary hover:bg-blue-50/40"
            >
              <UploadCloud className="h-10 w-10 text-primary" />
              <div className="mt-3 text-sm font-semibold">Tarik & lepas file di sini, atau klik untuk memilih</div>
              <p className="mt-1 text-xs text-muted-foreground">
                PDF, DOCX, XLSX, PPTX, CSV, TXT, MD, HTML, JSON, XML, RTF, PNG/JPG/TIFF/WEBP, ZIP
              </p>
              <input
                ref={fileInputRef}
                type="file"
                multiple
                className="hidden"
                onChange={(e) => {
                  const list = Array.from(e.target.files || []);
                  if (list.length) setFiles((prev) => [...prev, ...list]);
                }}
              />
              <input
                ref={folderInputRef}
                type="file"
                multiple
                // @ts-expect-error webkitdirectory is standard in Chromium/Firefox/Safari browsers
                webkitdirectory=""
                className="hidden"
                onChange={(e) => {
                  const list = Array.from(e.target.files || []);
                  if (list.length) setFiles((prev) => [...prev, ...list]);
                }}
              />
            </div>

            <div className="flex flex-wrap gap-2">
              <Button type="button" size="sm" variant="outline" onClick={() => fileInputRef.current?.click()}>
                <UploadCloud className="h-3.5 w-3.5" /> Pilih Beberapa File / ZIP
              </Button>
              <Button type="button" size="sm" variant="outline" onClick={() => folderInputRef.current?.click()}>
                <FolderUp className="h-3.5 w-3.5" /> Upload Seluruh Folder
              </Button>
            </div>

            {files.length > 0 && (
              <div className="rounded-lg border p-3 space-y-1.5">
                <div className="flex items-center justify-between text-xs font-semibold">
                  <span>
                    {files.length} berkas siap diunggah (
                    {(files.reduce((acc, f) => acc + f.size, 0) / 1024).toFixed(1)} KB)
                  </span>
                  <button type="button" className="text-rose-600 hover:underline" onClick={() => setFiles([])}>
                    Bersihkan Semua
                  </button>
                </div>
                <div className="max-h-40 overflow-y-auto space-y-1">
                  {files.map((f, idx) => (
                    <div key={`${f.name}-${idx}`} className="flex items-center justify-between gap-2 rounded bg-slate-50 px-2 py-1 text-xs text-slate-700">
                      <span className="truncate">{f.name}</span>
                      <span className="flex items-center gap-2 shrink-0">
                        <span className="text-muted-foreground">{(f.size / 1024).toFixed(1)} KB</span>
                        <button
                          type="button"
                          onClick={() => removeFileAt(idx)}
                          aria-label={`Hapus ${f.name} dari antrean`}
                          className="text-slate-400 hover:text-rose-600"
                        >
                          <X className="h-3.5 w-3.5" />
                        </button>
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {uploadPct !== null && (
              <div className="space-y-1 text-xs">
                <div className="flex justify-between">
                  <span className="font-medium text-primary">Mengunggah & memvalidasi berkas...</span>
                  <span className="font-semibold">{uploadPct}%</span>
                </div>
                <ProgressBar value={uploadPct} />
              </div>
            )}

            <div className="grid gap-3 sm:grid-cols-3 items-center">
              <div>
                <label className="mb-1 block text-xs font-medium">Bahasa</label>
                <Select value={language} onChange={(e) => setLanguage(e.target.value)}>
                  <option value="id">Bahasa Indonesia</option>
                  <option value="en">English</option>
                </Select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium">Mode Pemrosesan</label>
                <Select value={mode} onChange={(e) => setMode(e.target.value)}>
                  <option value="semi_automatic">Semi-Automatic</option>
                  <option value="automatic">Automatic</option>
                  <option value="manual">Manual</option>
                </Select>
              </div>
              <label className="flex items-center gap-2 text-xs font-medium pt-4 cursor-pointer">
                <input
                  type="checkbox"
                  checked={autoProcess}
                  onChange={(e) => setAutoProcess(e.target.checked)}
                />
                Langsung jalankan pipeline 24-stage
              </label>
            </div>

            <Button onClick={() => uploadMut.mutate()} disabled={uploadMut.isPending}>
              <UploadCloud className="h-4 w-4" />
              {uploadMut.isPending ? `Mengunggah (${uploadPct ?? 0}%)...` : "Unggah Dokumen"}
            </Button>
          </CardContent>
        </Card>

        <Card>
          <CardHeader
            title="Import Direktori Lokal"
            description="Import bulk dari direktori server yang terdaftar di ALLOWED_LOCAL_IMPORT_DIRS."
          />
          <CardContent className="space-y-4">
            <div>
              <label className="mb-1 block text-xs font-medium">Path Direktori Lokal</label>
              <Input value={localDir} onChange={(e) => setLocalDir(e.target.value)} />
            </div>
            <Button
              variant="secondary"
              className="w-full"
              onClick={() => localImportMut.mutate()}
              disabled={localImportMut.isPending}
            >
              <FolderInput className="h-4 w-4" />
              {localImportMut.isPending ? "Mengimpor..." : "Import dari Direktori Lokal"}
            </Button>

            <div className="rounded-lg border bg-slate-50 p-3 text-xs text-muted-foreground space-y-1">
              <div className="font-semibold text-slate-700">Connector Masa Depan (Arsitektur Modular):</div>
              <p>Google Drive, OneDrive, SharePoint, SFTP, Website, CMS, Database Relasional, DMS.</p>
            </div>
          </CardContent>
        </Card>
      </div>

      {results.length > 0 && (
        <Card>
          <CardHeader title="Hasil Ingestion Terbaru" />
          <CardContent>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="border-b text-left text-muted-foreground">
                    <th className="py-2 pr-3">Filename</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2 pr-3">Versi</th>
                    <th className="py-2 pr-3">Checksum (SHA-256)</th>
                    <th className="py-2">Catatan</th>
                  </tr>
                </thead>
                <tbody>
                  {results.map((r, i) => (
                    <tr key={i} className="border-b last:border-0">
                      <td className="py-2 pr-3 font-medium">{r.filename}</td>
                      <td className="py-2 pr-3">
                        <Badge variant={r.status === "duplicate" ? "warning" : r.is_supported === false ? "danger" : "success"}>
                          {r.status}
                        </Badge>
                      </td>
                      <td className="py-2 pr-3">v{r.version_number ?? 1}</td>
                      <td className="py-2 pr-3 font-mono text-[11px]">{(r.checksum || "").slice(0, 16)}...</td>
                      <td className="py-2 text-muted-foreground">
                        {r.message || r.unsupported_reason || (r.job_id ? `Job: ${r.job_id.slice(0, 8)}` : "Tersimpan")}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}

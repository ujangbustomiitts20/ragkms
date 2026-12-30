"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Layers, Plus, Save, Sparkles, Trash2 } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useApp } from "@/components/providers";
import { Badge, Button, Card, CardContent, CardHeader, Input, Select } from "@/components/ui/primitives";

export default function MetadataPage() {
  const { notify } = useApp();
  const qc = useQueryClient();

  const [fieldKey, setFieldKey] = useState("");
  const [label, setLabel] = useState("");
  const [dataType, setDataType] = useState("string");
  const [isRequired, setIsRequired] = useState(false);

  const [selectedDocId, setSelectedDocId] = useState("");
  const [docNumber, setDocNumber] = useState("");
  const [organization, setOrganization] = useState("");
  const [department, setDepartment] = useState("");
  const [author, setAuthor] = useState("");
  const [category, setCategory] = useState("");
  const [tagsText, setTagsText] = useState("");
  const [aiSuggestion, setAiSuggestion] = useState<any | null>(null);

  // Bulk Metadata Editor State
  const [bulkDocIds, setBulkDocIds] = useState<string[]>([]);
  const [bulkOrg, setBulkOrg] = useState("");
  const [bulkDept, setBulkDept] = useState("");
  const [bulkCategory, setBulkCategory] = useState("");
  const [bulkTags, setBulkTags] = useState("");

  // Glossary / Synonym Dictionary State
  const [glossTerm, setGlossTerm] = useState("");
  const [glossExpansions, setGlossExpansions] = useState("");
  const [glossCategory, setGlossCategory] = useState("hukum");

  const glossaryQ = useQuery({
    queryKey: ["glossary-terms"],
    queryFn: () => apiFetch<any[]>("/glossary"),
  });

  const addGlossMut = useMutation({
    mutationFn: () =>
      apiFetch("/glossary", {
        method: "POST",
        body: JSON.stringify({
          term: glossTerm,
          expansions: glossExpansions.split(",").map((s) => s.trim()).filter(Boolean),
          category: glossCategory,
        }),
      }),
    onSuccess: () => {
      setGlossTerm("");
      setGlossExpansions("");
      qc.invalidateQueries({ queryKey: ["glossary-terms"] });
      notify("Istilah/singkatan ditambahkan ke Glossary Retrieval.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const delGlossMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/glossary/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["glossary-terms"] });
      notify("Istilah dihapus dari Glossary.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const schemasQ = useQuery({
    queryKey: ["metadata-schemas"],
    queryFn: () => apiFetch<any[]>("/metadata/schemas"),
  });

  const docsQ = useQuery({
    queryKey: ["documents-meta"],
    queryFn: () => apiFetch<any>("/documents?page_size=100"),
  });

  const createSchemaMut = useMutation({
    mutationFn: () =>
      apiFetch("/metadata/schemas", {
        method: "POST",
        body: JSON.stringify({ field_key: fieldKey, label, data_type: dataType, is_required: isRequired }),
      }),
    onSuccess: () => {
      setFieldKey("");
      setLabel("");
      qc.invalidateQueries({ queryKey: ["metadata-schemas"] });
      notify("Custom metadata field berhasil dibuat.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const deleteSchemaMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/metadata/schemas/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["metadata-schemas"] });
      notify("Schema metadata dihapus.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const updateMetaMut = useMutation({
    mutationFn: () =>
      apiFetch(`/documents/${selectedDocId}/metadata`, {
        method: "PUT",
        body: JSON.stringify({
          document_number: docNumber || undefined,
          organization: organization || undefined,
          department: department || undefined,
          author: author || undefined,
          category: category || undefined,
          tags: tagsText ? tagsText.split(",").map((s) => s.trim()).filter(Boolean) : undefined,
        }),
      }),
    onSuccess: () => {
      setAiSuggestion(null);
      qc.invalidateQueries({ queryKey: ["documents-meta"] });
      notify("Metadata dokumen diperbarui.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const aiSuggestMetaMut = useMutation({
    mutationFn: () => apiFetch<any>(`/documents/${selectedDocId}/suggest-metadata`, { method: "POST" }),
    onSuccess: (res) => {
      if (!res.available) {
        notify(res.message || "Ollama lokal tidak tersedia.", "error");
        return;
      }
      setAiSuggestion(res);
      notify(`Saran metadata dari ${res.model} siap diverifikasi operator.`, "info");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const bulkMetaMut = useMutation({
    mutationFn: () =>
      apiFetch<any>("/metadata/bulk-update", {
        method: "POST",
        body: JSON.stringify({
          document_ids: bulkDocIds,
          updates: {
            organization: bulkOrg || undefined,
            department: bulkDept || undefined,
            category: bulkCategory || undefined,
            tags: bulkTags ? bulkTags.split(",").map((s) => s.trim()).filter(Boolean) : undefined,
          },
        }),
      }),
    onSuccess: (res) => {
      setBulkDocIds([]);
      qc.invalidateQueries({ queryKey: ["documents-meta"] });
      notify(`Bulk metadata diperbarui pada ${res.updated_documents} dokumen.`, "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const applyAiSuggestion = () => {
    const s = aiSuggestion?.suggestions || {};
    if (s.document_number) setDocNumber(String(s.document_number));
    if (s.organization) setOrganization(String(s.organization));
    if (s.department) setDepartment(String(s.department));
    if (s.category) setCategory(String(s.category));
    if (Array.isArray(s.tags) && s.tags.length) setTagsText(s.tags.join(", "));
    notify("Saran diterapkan ke form. Periksa lalu klik 'Simpan Metadata'.", "info");
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold">Metadata Management</h1>
        <p className="text-xs text-muted-foreground">
          Kelola 25 field metadata bawaan, definisikan custom metadata schema (9 tipe data), saran AI lokal (wajib verifikasi operator), dan Bulk Metadata Editing.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title="Custom Metadata Schema" description="Tambahkan atribut khusus yang searchable & filterable pada retrieval." />
          <CardContent className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium">Field Key *</label>
                <Input value={fieldKey} onChange={(e) => setFieldKey(e.target.value)} placeholder="misal: nomor_sk" />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium">Label Tampilan *</label>
                <Input value={label} onChange={(e) => setLabel(e.target.value)} placeholder="Nomor SK" />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium">Tipe Data</label>
                <Select value={dataType} onChange={(e) => setDataType(e.target.value)}>
                  {["string", "integer", "float", "boolean", "date", "datetime", "enum", "multi_select", "array"].map((dt) => (
                    <option key={dt} value={dt}>{dt}</option>
                  ))}
                </Select>
              </div>
              <label className="flex items-center gap-2 pt-5 text-xs">
                <input type="checkbox" checked={isRequired} onChange={(e) => setIsRequired(e.target.checked)} />
                Wajib Diisi (Required)
              </label>
            </div>
            <Button size="sm" onClick={() => createSchemaMut.mutate()} disabled={!fieldKey || !label}>
              <Plus className="h-3.5 w-3.5" /> Tambah Field
            </Button>

            <div className="space-y-2 pt-2 border-t">
              {(schemasQ.data || []).map((s) => (
                <div key={s.id} className="flex items-center justify-between rounded border p-2.5 text-xs">
                  <div>
                    <span className="font-semibold">{s.label}</span>{" "}
                    <span className="font-mono text-[11px] text-muted-foreground">({s.field_key})</span>
                    <div className="mt-0.5 flex gap-1.5">
                      <Badge variant="outline">{s.data_type}</Badge>
                      {s.is_required && <Badge variant="warning">Required</Badge>}
                      {s.is_filterable && <Badge variant="info">Filterable</Badge>}
                    </div>
                  </div>
                  <Button size="sm" variant="ghost" className="text-rose-600" onClick={() => deleteSchemaMut.mutate(s.id)}>
                    <Trash2 className="h-3.5 w-3.5" />
                  </Button>
                </div>
              ))}
              {(schemasQ.data || []).length === 0 && (
                <p className="text-xs text-muted-foreground">Belum ada custom metadata field.</p>
              )}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader
            title="Editor Metadata Dokumen"
            description="Lengkapi atau minta saran ekstraksi metadata dari Ollama lokal (wajib verifikasi operator)."
            action={
              selectedDocId && (
                <Button size="sm" variant="secondary" onClick={() => aiSuggestMetaMut.mutate()} disabled={aiSuggestMetaMut.isPending}>
                  <Sparkles className="h-3.5 w-3.5" />
                  {aiSuggestMetaMut.isPending ? "Menganalisis..." : "Saran AI Lokal"}
                </Button>
              )
            }
          />
          <CardContent className="space-y-3">
            <div>
              <label className="mb-1 block text-xs font-medium">Pilih Dokumen</label>
              <Select
                value={selectedDocId}
                onChange={(e) => {
                  const id = e.target.value;
                  setSelectedDocId(id);
                  setAiSuggestion(null);
                  const d = (docsQ.data?.items || []).find((x: any) => x.id === id);
                  if (d?.metadata) {
                    setDocNumber(d.metadata.document_number || "");
                    setOrganization(d.metadata.organization || "");
                    setDepartment(d.metadata.department || "");
                    setAuthor(d.metadata.author || "");
                    setCategory(d.metadata.category || "");
                    setTagsText((d.metadata.tags || []).join(", "));
                  }
                }}
              >
                <option value="">-- Pilih Dokumen --</option>
                {(docsQ.data?.items || []).map((d: any) => (
                  <option key={d.id} value={d.id}>{d.title} ({d.filename})</option>
                ))}
              </Select>
            </div>

            {aiSuggestion && (
              <div className="rounded-lg border border-blue-200 bg-blue-50 p-3 text-xs space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-blue-900">Saran Ollama ({aiSuggestion.model}) — Verifikasi Operator:</span>
                  <Button size="sm" onClick={applyAiSuggestion}>Terapkan ke Form</Button>
                </div>
                <pre className="text-[11px] bg-white p-2 rounded border overflow-x-auto">
                  {JSON.stringify(aiSuggestion.suggestions, null, 2)}
                </pre>
              </div>
            )}

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium">Nomor Dokumen / Peraturan</label>
                <Input value={docNumber} onChange={(e) => setDocNumber(e.target.value)} placeholder="Nomor 12 Tahun 2026" />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium">Organisasi</label>
                <Input value={organization} onChange={(e) => setOrganization(e.target.value)} placeholder="Pemerintah Daerah" />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium">Unit / Departemen</label>
                <Input value={department} onChange={(e) => setDepartment(e.target.value)} placeholder="Bagian Hukum" />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium">Penulis / Penyusun</label>
                <Input value={author} onChange={(e) => setAuthor(e.target.value)} />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium">Kategori</label>
                <Input value={category} onChange={(e) => setCategory(e.target.value)} />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium">Tags (pisahkan koma)</label>
                <Input value={tagsText} onChange={(e) => setTagsText(e.target.value)} placeholder="perizinan, layanan, perda" />
              </div>
            </div>
            <Button size="sm" onClick={() => updateMetaMut.mutate()} disabled={!selectedDocId || updateMetaMut.isPending}>
              <Save className="h-3.5 w-3.5" /> Simpan Metadata
            </Button>
          </CardContent>
        </Card>
      </div>

      {/* Bulk Metadata Editor */}
      <Card>
        <CardHeader
          title={
            <span className="flex items-center gap-2">
              <Layers className="h-4 w-4 text-primary" /> Bulk Metadata Editing
            </span>
          }
          description="Pilih beberapa dokumen sekaligus untuk memperbarui Organisasi, Departemen, Kategori, atau Tags secara massal."
        />
        <CardContent className="space-y-4 text-xs">
          <div className="max-h-40 overflow-y-auto rounded border p-2 grid sm:grid-cols-2 lg:grid-cols-3 gap-1.5">
            {(docsQ.data?.items || []).map((d: any) => (
              <label key={d.id} className="flex items-center gap-2 rounded px-2 py-1 hover:bg-slate-50 cursor-pointer">
                <input
                  type="checkbox"
                  checked={bulkDocIds.includes(d.id)}
                  onChange={() =>
                    setBulkDocIds((prev) => (prev.includes(d.id) ? prev.filter((x) => x !== d.id) : [...prev, d.id]))
                  }
                />
                <span className="truncate">{d.title}</span>
              </label>
            ))}
          </div>
          <div className="grid gap-3 sm:grid-cols-4">
            <Input value={bulkOrg} onChange={(e) => setBulkOrg(e.target.value)} placeholder="Organisasi (opsional)" />
            <Input value={bulkDept} onChange={(e) => setBulkDept(e.target.value)} placeholder="Departemen (opsional)" />
            <Input value={bulkCategory} onChange={(e) => setBulkCategory(e.target.value)} placeholder="Kategori (opsional)" />
            <Input value={bulkTags} onChange={(e) => setBulkTags(e.target.value)} placeholder="Tags koma (opsional)" />
          </div>
          <Button size="sm" disabled={bulkDocIds.length === 0 || bulkMetaMut.isPending} onClick={() => bulkMetaMut.mutate()}>
            <Save className="h-3.5 w-3.5" /> Terapkan ke {bulkDocIds.length} Dokumen Terpilih
          </Button>
        </CardContent>
      </Card>

      {/* Glossary & Institutional Acronym Dictionary */}
      <Card>
        <CardHeader
          title="Kamus Sinonim & Singkatan Domain (Glossary Query Expansion)"
          description="Perluas otomatis singkatan instansi (misal: PTSP → Pelayanan Terpadu Satu Pintu, NIB → Nomor Induk Berusaha) saat pencarian RAG."
        />
        <CardContent className="space-y-4 text-xs">
          <div className="grid gap-3 sm:grid-cols-4 items-end">
            <div>
              <label className="mb-1 block font-medium">Singkatan / Istilah *</label>
              <Input value={glossTerm} onChange={(e) => setGlossTerm(e.target.value)} placeholder="misal: dpmptsp" />
            </div>
            <div className="sm:col-span-2">
              <label className="mb-1 block font-medium">Sinonim / Kepanjangan (pisahkan koma) *</label>
              <Input value={glossExpansions} onChange={(e) => setGlossExpansions(e.target.value)} placeholder="dinas penanaman modal dan pelayanan terpadu satu pintu" />
            </div>
            <Button size="sm" disabled={!glossTerm || !glossExpansions} onClick={() => addGlossMut.mutate()}>
              <Plus className="h-3.5 w-3.5" /> Tambah Glossary
            </Button>
          </div>
          <div className="flex flex-wrap gap-2">
            {(glossaryQ.data || []).map((g) => (
              <div key={g.id} className="inline-flex items-center gap-1.5 rounded-lg border bg-slate-50 px-2.5 py-1.5">
                <strong className="uppercase text-primary">{g.term}</strong>
                <span className="text-muted-foreground">→ {(g.expansions || []).join(", ")}</span>
                <button className="ml-1 text-rose-500 hover:text-rose-700" onClick={() => delGlossMut.mutate(g.id)}>✕</button>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

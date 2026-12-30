"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Edit3,
  FolderPlus,
  History,
  Rocket,
  RotateCcw,
  Send,
  Settings2,
  Shield,
  Trash2,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useApp } from "@/components/providers";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  ConfirmDialog,
  Input,
  Modal,
  Select,
  StatusBadge,
  Textarea,
} from "@/components/ui/primitives";

export default function KnowledgeBasesPage() {
  const { notify, t } = useApp();
  const qc = useQueryClient();

  const [createOpen, setCreateOpen] = useState(false);
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [pubModalKb, setPubModalKb] = useState<any | null>(null);
  const [editKb, setEditKb] = useState<any | null>(null);
  const [permModalKb, setPermModalKb] = useState<any | null>(null);
  const [archiveKbTarget, setArchiveKbTarget] = useState<any | null>(null);

  // Create form state
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [templateKey, setTemplateKey] = useState("general");
  const [category, setCategory] = useState("");
  const [language, setLanguage] = useState("id");
  const [pipelineMode, setPipelineMode] = useState("semi_automatic");
  const [approvalPolicy, setApprovalPolicy] = useState("reviewer");
  const [embeddingModelId, setEmbeddingModelId] = useState("");
  const [vectorConnectionId, setVectorConnectionId] = useState("");
  const [chunkStrategy, setChunkStrategy] = useState("");
  const [chunkSize, setChunkSize] = useState(512);
  const [chunkOverlap, setChunkOverlap] = useState(64);

  // Edit KB form state
  const [editName, setEditName] = useState("");
  const [editDesc, setEditDesc] = useState("");
  const [editCategory, setEditCategory] = useState("");
  const [editPipelineMode, setEditPipelineMode] = useState("semi_automatic");
  const [editApprovalPolicy, setEditApprovalPolicy] = useState("reviewer");
  const [editEmbId, setEditEmbId] = useState("");
  const [editVecId, setEditVecId] = useState("");
  const [editChunkStrategy, setEditChunkStrategy] = useState("recursive");
  const [editChunkSize, setEditChunkSize] = useState(512);

  // Permission Matrix form state
  const [permRows, setPermRows] = useState<any[]>([]);
  const [newPermRoleId, setNewPermRoleId] = useState("");

  const kbsQ = useQuery({
    queryKey: ["knowledge-bases"],
    queryFn: () => apiFetch<any[]>("/knowledge-bases"),
  });
  const tplQ = useQuery({
    queryKey: ["kb-templates"],
    queryFn: () => apiFetch<any[]>("/knowledge-bases/templates"),
  });
  const embQ = useQuery({
    queryKey: ["embedding-models"],
    queryFn: () => apiFetch<any[]>("/embeddings/models"),
  });
  const vecConnQ = useQuery({
    queryKey: ["vec-conns-kb"],
    queryFn: () => apiFetch<any[]>("/vectors/connections"),
  });
  const rolesQ = useQuery({
    queryKey: ["roles-kb"],
    queryFn: () => apiFetch<any[]>("/roles"),
  });
  const pubsQ = useQuery({
    queryKey: ["kb-publications", pubModalKb?.id],
    queryFn: () => apiFetch<any[]>(`/knowledge-bases/${pubModalKb.id}/publications`),
    enabled: !!pubModalKb?.id,
  });

  const openEditModal = (kb: any) => {
    setEditKb(kb);
    setEditName(kb.name);
    setEditDesc(kb.description || "");
    setEditCategory(kb.category || "");
    setEditPipelineMode(kb.pipeline_mode || "semi_automatic");
    setEditApprovalPolicy(kb.approval_policy || "reviewer");
    setEditEmbId(kb.embedding_model_id || "");
    setEditVecId(kb.vector_connection_id || "");
    setEditChunkStrategy(kb.chunking_config?.strategy || "recursive");
    setEditChunkSize(kb.chunking_config?.chunk_size || 512);
  };

  const openPermModal = async (kb: any) => {
    setPermModalKb(kb);
    try {
      const existing = await apiFetch<any[]>(`/knowledge-bases/${kb.id}/permissions`);
      setPermRows(existing);
    } catch (e: any) {
      notify(e.message, "error");
    }
  };

  const createMut = useMutation({
    mutationFn: (body: any) =>
      apiFetch("/knowledge-bases", { method: "POST", body: JSON.stringify(body) }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["knowledge-bases"] });
      notify("Knowledge Base berhasil dibuat.", "success");
      setCreateOpen(false);
      setName("");
      setDescription("");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const updateMut = useMutation({
    mutationFn: () =>
      apiFetch(`/knowledge-bases/${editKb.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          name: editName,
          description: editDesc,
          category: editCategory,
          pipeline_mode: editPipelineMode,
          approval_policy: editApprovalPolicy,
          embedding_model_id: editEmbId || undefined,
          vector_connection_id: editVecId || undefined,
          chunking_config: { strategy: editChunkStrategy, chunk_size: Number(editChunkSize) },
        }),
      }),
    onSuccess: () => {
      setEditKb(null);
      qc.invalidateQueries({ queryKey: ["knowledge-bases"] });
      notify("Konfigurasi Knowledge Base diperbarui.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const savePermMut = useMutation({
    mutationFn: () =>
      apiFetch(`/knowledge-bases/${permModalKb.id}/permissions`, {
        method: "PUT",
        body: JSON.stringify(
          permRows.map((r) => ({
            user_id: r.user_id || null,
            role_id: r.role_id || null,
            can_read: !!r.can_read,
            can_upload: !!r.can_upload,
            can_edit: !!r.can_edit,
            can_review: !!r.can_review,
            can_approve: !!r.can_approve,
            can_publish: !!r.can_publish,
            can_retrieve: !!r.can_retrieve,
            can_manage: !!r.can_manage,
          }))
        ),
      }),
    onSuccess: () => {
      setPermModalKb(null);
      notify("Permission Knowledge Base berhasil disimpan.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const requestApprovalMut = useMutation({
    mutationFn: (kb: any) =>
      apiFetch("/approvals", {
        method: "POST",
        body: JSON.stringify({
          knowledge_base_id: kb.id,
          target_type: "knowledge_base",
          target_id: kb.id,
          notes: `Permintaan persetujuan publikasi untuk '${kb.name}'`,
        }),
      }),
    onSuccess: () => notify("Permintaan Approval dikirim ke Reviewer.", "success"),
    onError: (e: any) => notify(e.message, "error"),
  });

  const publishMut = useMutation({
    mutationFn: ({ id, bypass }: { id: string; bypass?: boolean }) =>
      apiFetch(`/knowledge-bases/${id}/publish`, {
        method: "POST",
        body: JSON.stringify({ notes: "Dipublikasikan dari GUI", bypass_quality_gate: !!bypass }),
      }),
    onSuccess: (res: any) => {
      qc.invalidateQueries({ queryKey: ["knowledge-bases"] });
      qc.invalidateQueries({ queryKey: ["kb-publications"] });
      notify(`Knowledge Base dipublikasikan (v${res.publication_version}).`, "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const rollbackMut = useMutation({
    mutationFn: (id: string) =>
      apiFetch(`/knowledge-bases/${id}/rollback`, { method: "POST", body: JSON.stringify({}) }),
    onSuccess: (res: any) => {
      qc.invalidateQueries({ queryKey: ["knowledge-bases"] });
      qc.invalidateQueries({ queryKey: ["kb-publications"] });
      notify(`Rollback berhasil ke versi publikasi v${res.active_publication_version}.`, "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const deleteMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/knowledge-bases/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["knowledge-bases"] });
      notify("Knowledge Base diarsipkan.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const handleCreate = (e: React.FormEvent) => {
    e.preventDefault();
    createMut.mutate({
      name,
      description: description || undefined,
      template_key: templateKey,
      category: category || undefined,
      language,
      pipeline_mode: pipelineMode,
      approval_policy: approvalPolicy,
      embedding_model_id: embeddingModelId || undefined,
      vector_connection_id: vectorConnectionId || undefined,
      chunking_config: chunkStrategy
        ? { strategy: chunkStrategy, chunk_size: Number(chunkSize), chunk_overlap: Number(chunkOverlap) }
        : undefined,
    });
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">Knowledge Base</h1>
          <p className="text-xs text-muted-foreground">
            Kelola multi-knowledge base (Perda, Perwali, SOP, Akademik, Dokumentasi IT), konfigurasi, izin akses RBAC, approval, dan publikasi/rollback.
          </p>
        </div>
        <Button onClick={() => setCreateOpen(true)}>
          <FolderPlus className="h-4 w-4" /> Buat Knowledge Base
        </Button>
      </div>

      {/* KB Cards */}
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {(kbsQ.data || []).map((kb) => (
          <Card key={kb.id} className="flex flex-col justify-between">
            <CardHeader
              title={kb.name}
              description={`${kb.category} · ${kb.language.toUpperCase()} · Template: ${kb.template_key}`}
              action={<StatusBadge status={kb.status} />}
            />
            <CardContent className="space-y-4">
              <p className="text-xs text-muted-foreground line-clamp-2">{kb.description || "Tidak ada deskripsi."}</p>

              <div className="grid grid-cols-3 gap-2 rounded-lg bg-slate-50 p-2.5 text-center text-xs">
                <div>
                  <div className="text-base font-bold">{kb.stats?.document_count ?? 0}</div>
                  <div className="text-[11px] text-muted-foreground">Dokumen</div>
                </div>
                <div>
                  <div className="text-base font-bold">{kb.stats?.chunk_count ?? 0}</div>
                  <div className="text-[11px] text-muted-foreground">Chunk</div>
                </div>
                <div>
                  <div className="text-base font-bold">{kb.stats?.vector_count ?? 0}</div>
                  <div className="text-[11px] text-muted-foreground">Vector</div>
                </div>
              </div>

              <div className="flex flex-wrap gap-1.5 text-[11px]">
                <Badge variant="outline">Chunk: {kb.chunking_config?.strategy || "recursive"}</Badge>
                <Badge variant="outline">Model: {kb.embedding_model_name || "Default"}</Badge>
                <Badge variant="outline">Vector: {kb.vector_connection_name || kb.vector_db_type}</Badge>
                <Badge variant="outline">Publikasi: v{kb.active_publication_version}</Badge>
                <Badge variant="info">Mode: {kb.pipeline_mode}</Badge>
              </div>

              <div className="flex flex-wrap items-center gap-1.5 pt-2 border-t">
                <Button size="sm" onClick={() => publishMut.mutate({ id: kb.id })} disabled={publishMut.isPending}>
                  <Rocket className="h-3.5 w-3.5" /> Publikasikan
                </Button>
                <Button size="sm" variant="secondary" onClick={() => requestApprovalMut.mutate(kb)} title="Ajukan Approval ke Reviewer">
                  <Send className="h-3.5 w-3.5" /> Approval
                </Button>
                <Button size="sm" variant="outline" onClick={() => openEditModal(kb)} title="Edit Konfigurasi KB">
                  <Edit3 className="h-3.5 w-3.5" />
                </Button>
                <Button size="sm" variant="outline" onClick={() => openPermModal(kb)} title="Izin Akses KB (RBAC)">
                  <Shield className="h-3.5 w-3.5" />
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => rollbackMut.mutate(kb.id)}
                  disabled={kb.active_publication_version < 2}
                  title="Rollback ke versi sebelumnya"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                </Button>
                <Button size="sm" variant="ghost" onClick={() => setPubModalKb(kb)} title="Riwayat Publikasi">
                  <History className="h-3.5 w-3.5" />
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  className="ml-auto text-rose-600 hover:bg-rose-50"
                  onClick={() => setArchiveKbTarget(kb)}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </Button>
              </div>
            </CardContent>
          </Card>
        ))}
      </div>

      {kbsQ.data?.length === 0 && (
        <Card>
          <CardContent className="py-12 text-center text-sm text-muted-foreground">
            Belum ada Knowledge Base. Klik &ldquo;Buat Knowledge Base&rdquo; untuk memulai.
          </CardContent>
        </Card>
      )}

      {/* Create KB Modal */}
      <Modal open={createOpen} title="Buat Knowledge Base Baru" onClose={() => setCreateOpen(false)}>
        <form onSubmit={handleCreate} className="space-y-4">
          <div>
            <label className="mb-1 block text-xs font-medium">Pilih Template Knowledge Base (8 Template)</label>
            <div className="grid grid-cols-2 gap-2">
              {(tplQ.data || []).map((tpl) => (
                <button
                  type="button"
                  key={tpl.key}
                  onClick={() => {
                    setTemplateKey(tpl.key);
                    setCategory(tpl.category);
                    setLanguage(tpl.default_language);
                    setPipelineMode(tpl.pipeline_mode);
                    setApprovalPolicy(tpl.approval_policy);
                    setChunkStrategy(tpl.chunking_config?.strategy || "recursive");
                  }}
                  className={`rounded-lg border p-2.5 text-left text-xs transition ${
                    templateKey === tpl.key
                      ? "border-primary bg-blue-50 ring-1 ring-primary"
                      : "hover:bg-slate-50"
                  }`}
                >
                  <div className="font-semibold">{tpl.name_id || tpl.name}</div>
                  <div className="mt-0.5 text-[11px] text-muted-foreground line-clamp-2">{tpl.description}</div>
                </button>
              ))}
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium">Nama Knowledge Base *</label>
              <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="Misal: Peraturan Daerah Kota" required />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium">Kategori</label>
              <Input value={category} onChange={(e) => setCategory(e.target.value)} placeholder="Peraturan / SOP / Akademik" />
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium">Deskripsi</label>
            <Textarea value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Ringkasan cakupan dokumen..." />
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs font-medium">Bahasa Utama</label>
              <Select value={language} onChange={(e) => setLanguage(e.target.value)}>
                <option value="id">Bahasa Indonesia</option>
                <option value="en">English</option>
                <option value="multi">Multilingual</option>
              </Select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium">Mode Pipeline</label>
              <Select value={pipelineMode} onChange={(e) => setPipelineMode(e.target.value)}>
                <option value="semi_automatic">Semi-Automatic (Human Review)</option>
                <option value="automatic">Automatic</option>
                <option value="manual">Manual</option>
              </Select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium">Kebijakan Approval</label>
              <Select value={approvalPolicy} onChange={(e) => setApprovalPolicy(e.target.value)}>
                <option value="reviewer">Reviewer Approval</option>
                <option value="operator">Operator Approval</option>
                <option value="multiple_reviewer">Multiple Reviewer</option>
                <option value="automatic">Automatic Approval</option>
              </Select>
            </div>
          </div>

          <div className="rounded-lg border p-3 bg-slate-50/70">
            <button
              type="button"
              onClick={() => setShowAdvanced((v) => !v)}
              className="flex w-full items-center justify-between text-xs font-semibold text-slate-700"
            >
              <span className="flex items-center gap-1.5">
                <Settings2 className="h-3.5 w-3.5" /> {t("advanced_settings")} (Embedding, Vector DB &amp; Chunking)
              </span>
              <span>{showAdvanced ? "Sembunyikan" : "Tampilkan"}</span>
            </button>
            {showAdvanced && (
              <div className="mt-3 grid gap-3 sm:grid-cols-2">
                <div className="sm:col-span-2">
                  <label className="mb-1 block text-xs font-medium">Model Embedding</label>
                  <Select value={embeddingModelId} onChange={(e) => setEmbeddingModelId(e.target.value)}>
                    <option value="">Default Sistem</option>
                    {(embQ.data || []).map((m) => (
                      <option key={m.id} value={m.id}>{m.name} ({m.provider}, dim={m.dimension})</option>
                    ))}
                  </Select>
                </div>
                <div className="sm:col-span-2">
                  <label className="mb-1 block text-xs font-medium">Koneksi Vector Database (Dinamis)</label>
                  <Select value={vectorConnectionId} onChange={(e) => setVectorConnectionId(e.target.value)}>
                    <option value="">Koneksi Default Aktif</option>
                    {(vecConnQ.data || []).filter((c) => c.implemented).map((c) => (
                      <option key={c.id} value={c.id}>{c.name} ({c.adapter_type}/{c.mode})</option>
                    ))}
                  </Select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium">Strategi Chunking</label>
                  <Select value={chunkStrategy} onChange={(e) => setChunkStrategy(e.target.value)}>
                    <option value="recursive">Recursive Character</option>
                    <option value="article_aware">Article-Aware (Pasal/Ayat)</option>
                    <option value="heading_based">Heading-Based</option>
                    <option value="structure_aware">Document Structure-Aware</option>
                    <option value="parent_child">Parent-Child</option>
                    <option value="markdown_aware">Markdown-Aware</option>
                    <option value="paragraph_based">Paragraph-Based</option>
                    <option value="table_aware">Table-Aware</option>
                  </Select>
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="mb-1 block text-xs font-medium">Chunk Size</label>
                    <Input type="number" value={chunkSize} onChange={(e) => setChunkSize(Number(e.target.value))} />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium">Overlap</label>
                    <Input type="number" value={chunkOverlap} onChange={(e) => setChunkOverlap(Number(e.target.value))} />
                  </div>
                </div>
              </div>
            )}
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setCreateOpen(false)}>{t("cancel")}</Button>
            <Button type="submit" disabled={createMut.isPending}>{createMut.isPending ? "Menyimpan..." : "Buat Knowledge Base"}</Button>
          </div>
        </form>
      </Modal>

      {/* Edit KB Modal */}
      <Modal open={!!editKb} title={`Edit Konfigurasi — ${editKb?.name || ""}`} onClose={() => setEditKb(null)}>
        <div className="space-y-3 text-xs">
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block font-medium">Nama Knowledge Base</label>
              <Input value={editName} onChange={(e) => setEditName(e.target.value)} />
            </div>
            <div>
              <label className="mb-1 block font-medium">Kategori</label>
              <Input value={editCategory} onChange={(e) => setEditCategory(e.target.value)} />
            </div>
          </div>
          <div>
            <label className="mb-1 block font-medium">Deskripsi</label>
            <Textarea value={editDesc} onChange={(e) => setEditDesc(e.target.value)} />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block font-medium">Mode Pipeline</label>
              <Select value={editPipelineMode} onChange={(e) => setEditPipelineMode(e.target.value)}>
                <option value="semi_automatic">Semi-Automatic</option>
                <option value="automatic">Automatic</option>
                <option value="manual">Manual</option>
              </Select>
            </div>
            <div>
              <label className="mb-1 block font-medium">Kebijakan Approval</label>
              <Select value={editApprovalPolicy} onChange={(e) => setEditApprovalPolicy(e.target.value)}>
                <option value="reviewer">Reviewer</option>
                <option value="operator">Operator</option>
                <option value="multiple_reviewer">Multiple Reviewer</option>
                <option value="automatic">Automatic</option>
              </Select>
            </div>
            <div>
              <label className="mb-1 block font-medium">Model Embedding</label>
              <Select value={editEmbId} onChange={(e) => setEditEmbId(e.target.value)}>
                {(embQ.data || []).map((m) => (
                  <option key={m.id} value={m.id}>{m.name}</option>
                ))}
              </Select>
            </div>
            <div>
              <label className="mb-1 block font-medium">Koneksi Vector Database</label>
              <Select value={editVecId} onChange={(e) => setEditVecId(e.target.value)}>
                {(vecConnQ.data || []).filter((c) => c.implemented).map((c) => (
                  <option key={c.id} value={c.id}>{c.name} ({c.adapter_type}/{c.mode})</option>
                ))}
              </Select>
            </div>
            <div>
              <label className="mb-1 block font-medium">Strategi Chunking</label>
              <Select value={editChunkStrategy} onChange={(e) => setEditChunkStrategy(e.target.value)}>
                <option value="recursive">Recursive</option>
                <option value="article_aware">Article-Aware</option>
                <option value="heading_based">Heading-Based</option>
                <option value="structure_aware">Structure-Aware</option>
                <option value="parent_child">Parent-Child</option>
                <option value="table_aware">Table-Aware</option>
              </Select>
            </div>
            <div>
              <label className="mb-1 block font-medium">Chunk Size (Token)</label>
              <Input type="number" value={editChunkSize} onChange={(e) => setEditChunkSize(Number(e.target.value))} />
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2 border-t">
            <Button variant="outline" onClick={() => setEditKb(null)}>Batal</Button>
            <Button onClick={() => updateMut.mutate()} disabled={updateMut.isPending}>Simpan Perubahan</Button>
          </div>
        </div>
      </Modal>

      {/* KB RBAC Permissions Modal */}
      <Modal open={!!permModalKb} title={`Izin Akses KB — ${permModalKb?.name || ""}`} onClose={() => setPermModalKb(null)}>
        <div className="space-y-4 text-xs">
          <div className="flex items-end gap-2">
            <div className="flex-1">
              <label className="mb-1 block font-medium">Tambah Aturan Izin untuk Role</label>
              <Select value={newPermRoleId} onChange={(e) => setNewPermRoleId(e.target.value)}>
                <option value="">-- Pilih Role --</option>
                {(rolesQ.data || []).map((r) => (
                  <option key={r.id} value={r.id}>{r.display_name} ({r.name})</option>
                ))}
              </Select>
            </div>
            <Button
              size="sm"
              variant="secondary"
              disabled={!newPermRoleId}
              onClick={() => {
                const role = (rolesQ.data || []).find((r) => r.id === newPermRoleId);
                if (!role) return;
                setPermRows((prev) => [
                  ...prev,
                  {
                    role_id: role.id,
                    role_name: role.name,
                    can_read: true,
                    can_upload: role.name === "operator",
                    can_edit: role.name === "operator",
                    can_review: role.name === "reviewer",
                    can_approve: role.name === "reviewer",
                    can_publish: role.name === "reviewer",
                    can_retrieve: true,
                    can_manage: role.name === "administrator",
                  },
                ]);
                setNewPermRoleId("");
              }}
            >
              + Tambah Aturan
            </Button>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-[11px] border">
              <thead>
                <tr className="bg-slate-50 border-b">
                  <th className="p-2 text-left">Principal</th>
                  {["Read", "Upload", "Edit", "Review", "Approve", "Publish", "Retrieve"].map((h) => (
                    <th key={h} className="p-1.5 text-center">{h}</th>
                  ))}
                  <th className="p-1.5"></th>
                </tr>
              </thead>
              <tbody>
                {permRows.map((row, i) => (
                  <tr key={i} className="border-b">
                    <td className="p-2 font-semibold">{row.user_email || `Role: ${row.role_name || row.role_id}`}</td>
                    {(["can_read", "can_upload", "can_edit", "can_review", "can_approve", "can_publish", "can_retrieve"] as const).map((k) => (
                      <td key={k} className="p-1.5 text-center">
                        <input
                          type="checkbox"
                          checked={!!row[k]}
                          onChange={(e) => {
                            const next = [...permRows];
                            next[i] = { ...next[i], [k]: e.target.checked };
                            setPermRows(next);
                          }}
                        />
                      </td>
                    ))}
                    <td className="p-1.5 text-right">
                      <button className="text-rose-600" onClick={() => setPermRows((p) => p.filter((_, idx) => idx !== i))}>✕</button>
                    </td>
                  </tr>
                ))}
                {permRows.length === 0 && (
                  <tr><td colSpan={9} className="p-4 text-center text-muted-foreground">Menggunakan matriks izin default RBAC (belum ada override khusus KB).</td></tr>
                )}
              </tbody>
            </table>
          </div>
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => setPermModalKb(null)}>Batal</Button>
            <Button onClick={() => savePermMut.mutate()} disabled={savePermMut.isPending}>Simpan Izin KB</Button>
          </div>
        </div>
      </Modal>

      {/* Publications History Modal */}
      <Modal open={!!pubModalKb} title={`Riwayat Publikasi — ${pubModalKb?.name || ""}`} onClose={() => setPubModalKb(null)}>
        <div className="space-y-3">
          {(pubsQ.data || []).length === 0 ? (
            <p className="text-xs text-muted-foreground">Knowledge Base ini belum pernah dipublikasikan.</p>
          ) : (
            (pubsQ.data || []).map((p) => (
              <div key={p.id} className="flex items-center justify-between rounded-lg border p-3 text-xs">
                <div>
                  <div className="font-semibold">Versi Publikasi v{p.publication_version}</div>
                  <div className="text-muted-foreground">
                    {p.document_count} dok · {p.chunk_count} chunk · {p.vector_count} vector · {p.notes}
                  </div>
                </div>
                <StatusBadge status={p.status} />
              </div>
            ))
          )}
        </div>
      </Modal>

      <ConfirmDialog
        open={!!archiveKbTarget}
        title="Arsipkan Knowledge Base?"
        description={`Knowledge Base '${archiveKbTarget?.name || ""}' akan diarsipkan (soft-delete) dan tidak lagi tersedia pada production retrieval API.`}
        confirmLabel="Ya, Arsipkan KB"
        busy={deleteMut.isPending}
        onCancel={() => setArchiveKbTarget(null)}
        onConfirm={() => {
          if (archiveKbTarget) {
            deleteMut.mutate(archiveKbTarget.id);
            setArchiveKbTarget(null);
          }
        }}
      />
    </div>
  );
}

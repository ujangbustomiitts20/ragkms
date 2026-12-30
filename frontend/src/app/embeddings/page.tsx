"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FlaskConical, Pencil, PlugZap, Plus, Star, Trash2 } from "lucide-react";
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
  Skeleton,
} from "@/components/ui/primitives";

export default function EmbeddingsPage() {
  const { notify, t } = useApp();
  const qc = useQueryClient();

  const [openAdd, setOpenAdd] = useState(false);
  const [name, setName] = useState("");
  const [provider, setProvider] = useState("ollama");
  const [modelIdentifier, setModelIdentifier] = useState("all-minilm");
  const [endpoint, setEndpoint] = useState("http://127.0.0.1:11434");
  const [apiKey, setApiKey] = useState("");
  const [dimension, setDimension] = useState(384);
  const [batchSize, setBatchSize] = useState(16);
  const [device, setDevice] = useState("cpu");
  const [queryInstruction, setQueryInstruction] = useState("");
  const [docInstruction, setDocInstruction] = useState("");
  const [isCloud, setIsCloud] = useState(false);
  const [testOutput, setTestOutput] = useState<Record<string, any>>({});

  // Edit & Delete modals
  const [editModel, setEditModel] = useState<any | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<any | null>(null);

  const modelsQ = useQuery({
    queryKey: ["embedding-models"],
    queryFn: () => apiFetch<any[]>("/embeddings/models"),
  });

  const createMut = useMutation({
    mutationFn: () =>
      apiFetch("/embeddings/models", {
        method: "POST",
        body: JSON.stringify({
          name,
          provider,
          model_identifier: modelIdentifier,
          endpoint: endpoint || undefined,
          api_key: apiKey || undefined,
          dimension: Number(dimension),
          batch_size: Number(batchSize),
          device,
          query_instruction: queryInstruction || undefined,
          document_instruction: docInstruction || undefined,
          is_cloud: isCloud,
        }),
      }),
    onSuccess: () => {
      setOpenAdd(false);
      setName("");
      setApiKey("");
      qc.invalidateQueries({ queryKey: ["embedding-models"] });
      notify("Model embedding berhasil ditambahkan.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const updateMut = useMutation({
    mutationFn: () =>
      apiFetch(`/embeddings/models/${editModel.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          name: editModel.name,
          endpoint: editModel.endpoint || undefined,
          api_key: editModel.new_api_key || undefined,
          dimension: Number(editModel.dimension),
          batch_size: Number(editModel.batch_size),
          device: editModel.device,
          query_instruction: editModel.query_instruction ?? "",
          document_instruction: editModel.document_instruction ?? "",
          is_cloud: Boolean(editModel.is_cloud),
        }),
      }),
    onSuccess: () => {
      setEditModel(null);
      qc.invalidateQueries({ queryKey: ["embedding-models"] });
      notify("Konfigurasi model embedding diperbarui.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const setDefaultMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/embeddings/models/${id}/set-default`, { method: "POST" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["embedding-models"] });
      notify("Model embedding default berhasil diubah.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const deleteMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/embeddings/models/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      setDeleteTarget(null);
      qc.invalidateQueries({ queryKey: ["embedding-models"] });
      notify("Model embedding berhasil dihapus.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const testConnMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/embeddings/models/${id}/test-connection`, { method: "POST" }),
    onSuccess: (res: any, id: string) => {
      setTestOutput((prev) => ({ ...prev, [id]: { type: "conn", data: res } }));
      notify(res.ok ? "Koneksi berhasil." : `Koneksi gagal: ${res.error}`, res.ok ? "success" : "error");
    },
  });

  const testEmbedMut = useMutation({
    mutationFn: (id: string) =>
      apiFetch(`/embeddings/models/${id}/test-embed`, {
        method: "POST",
        body: JSON.stringify({ sample_text: "Uji embedding dokumen peraturan daerah Republik Indonesia." }),
      }),
    onSuccess: (res: any, id: string) => {
      setTestOutput((prev) => ({ ...prev, [id]: { type: "embed", data: res } }));
      qc.invalidateQueries({ queryKey: ["embedding-models"] });
      notify(`Test embedding berhasil (dim=${res.preview.dimension}, ${res.preview.latency_ms} ms).`, "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">{t("embed_title")}</h1>
          <p className="text-xs text-muted-foreground">{t("embed_subtitle")}</p>
        </div>
        <Button onClick={() => setOpenAdd(true)}>
          <Plus className="h-4 w-4" /> Tambah Model Embedding
        </Button>
      </div>

      {modelsQ.isLoading ? (
        <div className="grid gap-4 md:grid-cols-2">
          <Skeleton className="h-48 w-full" />
          <Skeleton className="h-48 w-full" />
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {(modelsQ.data || []).map((m) => (
            <Card key={m.id}>
              <CardHeader
                title={m.name}
                description={`${m.provider} · ${m.model_identifier} · ${m.endpoint || "Local"}`}
                action={
                  <div className="flex items-center gap-1.5">
                    {m.is_cloud && <Badge variant="warning">CLOUD</Badge>}
                    {m.is_default ? <Badge variant="success">DEFAULT</Badge> : <Badge variant="outline">{m.device}</Badge>}
                  </div>
                }
              />
              <CardContent className="space-y-3 text-xs">
                <div className="grid grid-cols-4 gap-2 rounded bg-slate-50 p-2.5 text-center">
                  <div>
                    <div className="font-bold">{m.dimension}</div>
                    <div className="text-[10px] text-muted-foreground">Dimensi</div>
                  </div>
                  <div>
                    <div className="font-bold">{m.batch_size}</div>
                    <div className="text-[10px] text-muted-foreground">Batch</div>
                  </div>
                  <div>
                    <div className="font-bold uppercase">{m.device}</div>
                    <div className="text-[10px] text-muted-foreground">Device</div>
                  </div>
                  <div>
                    <div className="font-bold">{m.cached_embeddings_count}</div>
                    <div className="text-[10px] text-muted-foreground">Cache</div>
                  </div>
                </div>
                {(m.query_instruction || m.document_instruction) && (
                  <div className="rounded border bg-blue-50/40 px-2.5 py-1.5 text-[11px] text-slate-700">
                    {m.query_instruction && <div><strong>Query Prefix:</strong> {m.query_instruction}</div>}
                    {m.document_instruction && <div><strong>Doc Prefix:</strong> {m.document_instruction}</div>}
                  </div>
                )}
                <div className="font-mono text-[10px] text-muted-foreground truncate">
                  Fingerprint: {m.fingerprint} {m.has_api_key ? "· API Key terenkripsi ✓" : ""}
                </div>
                <div className="flex flex-wrap gap-1.5">
                  <Button size="sm" variant="outline" onClick={() => testConnMut.mutate(m.id)}>
                    <PlugZap className="h-3.5 w-3.5" /> Test Koneksi
                  </Button>
                  <Button size="sm" variant="secondary" onClick={() => testEmbedMut.mutate(m.id)}>
                    <FlaskConical className="h-3.5 w-3.5" /> Test Embedding
                  </Button>
                  <Button size="sm" variant="outline" onClick={() => setEditModel({ ...m, new_api_key: "" })}>
                    <Pencil className="h-3.5 w-3.5" /> Edit
                  </Button>
                  {!m.is_default && (
                    <>
                      <Button size="sm" variant="outline" onClick={() => setDefaultMut.mutate(m.id)}>
                        <Star className="h-3.5 w-3.5" /> Jadikan Default
                      </Button>
                      <Button size="sm" variant="ghost" className="text-rose-600" onClick={() => setDeleteTarget(m)}>
                        <Trash2 className="h-3.5 w-3.5" />
                      </Button>
                    </>
                  )}
                </div>
                {testOutput[m.id] && (
                  <pre className="rounded border bg-slate-950 p-2.5 font-mono text-[10px] text-emerald-300 overflow-x-auto">
                    {JSON.stringify(testOutput[m.id].data, null, 2)}
                  </pre>
                )}
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {/* Create Model Modal */}
      <Modal open={openAdd} title="Konfigurasi Model Embedding Baru" onClose={() => setOpenAdd(false)}>
        <div className="space-y-3 text-xs">
          <div>
            <label className="mb-1 block font-medium">Nama Konfigurasi *</label>
            <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="Misal: Ollama BAAI/bge-m3 Lokal" />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block font-medium">Provider</label>
              <Select value={provider} onChange={(e) => setProvider(e.target.value)}>
                <option value="ollama">Ollama Embedding API (Lokal)</option>
                <option value="sentence_transformers">Sentence Transformers (Lokal)</option>
                <option value="huggingface_local">Hugging Face Local</option>
                <option value="openai_compatible">OpenAI-Compatible API</option>
                <option value="local_hash">Local Offline Hash-Projection</option>
              </Select>
            </div>
            <div>
              <label className="mb-1 block font-medium">Model Identifier</label>
              <Input value={modelIdentifier} onChange={(e) => setModelIdentifier(e.target.value)} />
            </div>
          </div>
          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="mb-1 block font-medium">Endpoint URL</label>
              <Input value={endpoint} onChange={(e) => setEndpoint(e.target.value)} />
            </div>
            <div>
              <label className="mb-1 block font-medium">Dimensi</label>
              <Input type="number" value={dimension} onChange={(e) => setDimension(Number(e.target.value))} />
            </div>
            <div>
              <label className="mb-1 block font-medium">Batch Size</label>
              <Input type="number" value={batchSize} onChange={(e) => setBatchSize(Number(e.target.value))} />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block font-medium">Device Komputasi</label>
              <Select value={device} onChange={(e) => setDevice(e.target.value)}>
                <option value="cpu">CPU (Fallback Aman)</option>
                <option value="cuda">CUDA (NVIDIA GPU)</option>
                <option value="auto">Auto</option>
              </Select>
            </div>
            <div>
              <label className="mb-1 block font-medium">API Key (Opsional, Dienkripsi Fernet)</label>
              <Input type="password" value={apiKey} onChange={(e) => setApiKey(e.target.value)} placeholder="Kosongkan untuk lokal" />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block font-medium">Query Instruction Prefix (mis. e5: &quot;query: &quot;)</label>
              <Input value={queryInstruction} onChange={(e) => setQueryInstruction(e.target.value)} placeholder="Opsional" />
            </div>
            <div>
              <label className="mb-1 block font-medium">Document Instruction Prefix (mis. &quot;passage: &quot;)</label>
              <Input value={docInstruction} onChange={(e) => setDocInstruction(e.target.value)} placeholder="Opsional" />
            </div>
          </div>
          <label className="flex items-center gap-2 cursor-pointer pt-1">
            <input type="checkbox" checked={isCloud} onChange={(e) => setIsCloud(e.target.checked)} />
            <span>Model berbasis Cloud (diblokir otomatis bila CLOUD_AI_ENABLED=false)</span>
          </label>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setOpenAdd(false)}>Batal</Button>
            <Button onClick={() => createMut.mutate()} disabled={!name || createMut.isPending}>Simpan</Button>
          </div>
        </div>
      </Modal>

      {/* Edit Model Modal */}
      <Modal open={!!editModel} title={`Edit Model Embedding — ${editModel?.name || ""}`} onClose={() => setEditModel(null)}>
        {editModel && (
          <div className="space-y-3 text-xs">
            <div>
              <label className="mb-1 block font-medium">Nama Konfigurasi</label>
              <Input value={editModel.name} onChange={(e) => setEditModel({ ...editModel, name: e.target.value })} />
            </div>
            <div className="grid grid-cols-3 gap-3">
              <div>
                <label className="mb-1 block font-medium">Endpoint URL</label>
                <Input value={editModel.endpoint || ""} onChange={(e) => setEditModel({ ...editModel, endpoint: e.target.value })} />
              </div>
              <div>
                <label className="mb-1 block font-medium">Dimensi</label>
                <Input type="number" value={editModel.dimension} onChange={(e) => setEditModel({ ...editModel, dimension: Number(e.target.value) })} />
              </div>
              <div>
                <label className="mb-1 block font-medium">Batch Size</label>
                <Input type="number" value={editModel.batch_size} onChange={(e) => setEditModel({ ...editModel, batch_size: Number(e.target.value) })} />
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block font-medium">Device</label>
                <Select value={editModel.device} onChange={(e) => setEditModel({ ...editModel, device: e.target.value })}>
                  <option value="cpu">CPU</option>
                  <option value="cuda">CUDA (NVIDIA GPU)</option>
                  <option value="auto">Auto</option>
                </Select>
              </div>
              <div>
                <label className="mb-1 block font-medium">Perbarui API Key (Kosongkan jika tetap)</label>
                <Input type="password" value={editModel.new_api_key || ""} onChange={(e) => setEditModel({ ...editModel, new_api_key: e.target.value })} />
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block font-medium">Query Instruction</label>
                <Input value={editModel.query_instruction || ""} onChange={(e) => setEditModel({ ...editModel, query_instruction: e.target.value })} />
              </div>
              <div>
                <label className="mb-1 block font-medium">Document Instruction</label>
                <Input value={editModel.document_instruction || ""} onChange={(e) => setEditModel({ ...editModel, document_instruction: e.target.value })} />
              </div>
            </div>
            <label className="flex items-center gap-2 cursor-pointer">
              <input type="checkbox" checked={Boolean(editModel.is_cloud)} onChange={(e) => setEditModel({ ...editModel, is_cloud: e.target.checked })} />
              <span>Cloud Provider (tunduk pada kebijakan privasi CLOUD_AI_ENABLED)</span>
            </label>
            <div className="flex justify-end gap-2 pt-2">
              <Button variant="outline" onClick={() => setEditModel(null)}>Batal</Button>
              <Button onClick={() => updateMut.mutate()} disabled={updateMut.isPending}>Simpan Perubahan</Button>
            </div>
          </div>
        )}
      </Modal>

      <ConfirmDialog
        open={!!deleteTarget}
        title="Hapus Model Embedding?"
        description={`Model '${deleteTarget?.name || ""}' (${deleteTarget?.model_identifier || ""}) akan dihapus dari daftar konfigurasi. Pastikan tidak sedang dipakai oleh Knowledge Base aktif.`}
        confirmLabel="Ya, Hapus Model"
        busy={deleteMut.isPending}
        onCancel={() => setDeleteTarget(null)}
        onConfirm={() => deleteTarget && deleteMut.mutate(deleteTarget.id)}
      />
    </div>
  );
}

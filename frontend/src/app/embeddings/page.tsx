"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FlaskConical, PlugZap, Plus } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useApp } from "@/components/providers";
import { Badge, Button, Card, CardContent, CardHeader, Input, Modal, Select } from "@/components/ui/primitives";

export default function EmbeddingsPage() {
  const { notify } = useApp();
  const qc = useQueryClient();

  const [openAdd, setOpenAdd] = useState(false);
  const [name, setName] = useState("");
  const [provider, setProvider] = useState("ollama");
  const [modelIdentifier, setModelIdentifier] = useState("nomic-embed-text");
  const [endpoint, setEndpoint] = useState("http://127.0.0.1:11434");
  const [dimension, setDimension] = useState(768);
  const [batchSize, setBatchSize] = useState(16);
  const [testOutput, setTestOutput] = useState<Record<string, any>>({});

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
          dimension: Number(dimension),
          batch_size: Number(batchSize),
        }),
      }),
    onSuccess: () => {
      setOpenAdd(false);
      setName("");
      qc.invalidateQueries({ queryKey: ["embedding-models"] });
      notify("Model embedding berhasil ditambahkan.", "success");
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
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold">Embedding Models</h1>
          <p className="text-xs text-muted-foreground">
            Adapter lokal & kompatibel OpenAI (Ollama, Sentence Transformers, HuggingFace Local, Local Hash) dengan fingerprint anti-mixing.
          </p>
        </div>
        <Button onClick={() => setOpenAdd(true)}>
          <Plus className="h-4 w-4" /> Tambah Model Embedding
        </Button>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        {(modelsQ.data || []).map((m) => (
          <Card key={m.id}>
            <CardHeader
              title={m.name}
              description={`${m.provider} · ${m.model_identifier} · ${m.endpoint || "Local"}`}
              action={m.is_default ? <Badge variant="success">DEFAULT</Badge> : <Badge variant="outline">{m.device}</Badge>}
            />
            <CardContent className="space-y-3 text-xs">
              <div className="grid grid-cols-3 gap-2 rounded bg-slate-50 p-2.5 text-center">
                <div>
                  <div className="font-bold">{m.dimension}</div>
                  <div className="text-[10px] text-muted-foreground">Dimensi</div>
                </div>
                <div>
                  <div className="font-bold">{m.batch_size}</div>
                  <div className="text-[10px] text-muted-foreground">Batch Size</div>
                </div>
                <div>
                  <div className="font-bold">{m.cached_embeddings_count}</div>
                  <div className="text-[10px] text-muted-foreground">Cache Hits</div>
                </div>
              </div>
              <div className="font-mono text-[10px] text-muted-foreground truncate">
                Fingerprint: {m.fingerprint}
              </div>
              <div className="flex gap-2">
                <Button size="sm" variant="outline" onClick={() => testConnMut.mutate(m.id)}>
                  <PlugZap className="h-3.5 w-3.5" /> Test Koneksi
                </Button>
                <Button size="sm" variant="secondary" onClick={() => testEmbedMut.mutate(m.id)}>
                  <FlaskConical className="h-3.5 w-3.5" /> Test Embedding
                </Button>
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

      <Modal open={openAdd} title="Konfigurasi Model Embedding Baru" onClose={() => setOpenAdd(false)}>
        <div className="space-y-3 text-xs">
          <div>
            <label className="mb-1 block font-medium">Nama Konfigurasi *</label>
            <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="Misal: BAAI/bge-m3 Lokal" />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block font-medium">Provider</label>
              <Select value={provider} onChange={(e) => setProvider(e.target.value)}>
                <option value="ollama">Ollama Embedding API</option>
                <option value="sentence_transformers">Sentence Transformers (Local)</option>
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
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setOpenAdd(false)}>Batal</Button>
            <Button onClick={() => createMut.mutate()} disabled={!name}>Simpan</Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}

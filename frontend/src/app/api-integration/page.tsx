"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, ExternalLink, KeyRound, Plus, Trash2 } from "lucide-react";
import { API_BASE, apiFetch } from "@/lib/api";
import { useApp } from "@/components/providers";
import { Badge, Button, Card, CardContent, CardHeader, Input, Select } from "@/components/ui/primitives";

export default function ApiIntegrationPage() {
  const { notify } = useApp();
  const qc = useQueryClient();

  const [keyName, setKeyName] = useState("");
  const [selectedKbId, setSelectedKbId] = useState("");
  const [rateLimit, setRateLimit] = useState(60);
  const [createdKey, setCreatedKey] = useState<string | null>(null);
  const [codeTab, setCodeTab] = useState<"curl" | "python" | "langchain" | "llamaindex" | "fastapi">("curl");

  const keysQ = useQuery({ queryKey: ["api-keys"], queryFn: () => apiFetch<any[]>("/api-keys") });
  const kbsQ = useQuery({ queryKey: ["knowledge-bases"], queryFn: () => apiFetch<any[]>("/knowledge-bases") });

  const createKeyMut = useMutation({
    mutationFn: () =>
      apiFetch<any>("/api-keys", {
        method: "POST",
        body: JSON.stringify({
          name: keyName,
          scopes: ["retrieval:read", "kb:read"],
          allowed_kb_ids: selectedKbId ? [selectedKbId] : null,
          rate_limit_per_minute: Number(rateLimit),
        }),
      }),
    onSuccess: (res) => {
      setKeyName("");
      setCreatedKey(res.api_key);
      qc.invalidateQueries({ queryKey: ["api-keys"] });
      notify("API Key berhasil dibuat. Salin sekarang sebelum ditutup.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const revokeMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/api-keys/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["api-keys"] });
      notify("API Key dicabut.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const sampleKbId = selectedKbId || kbsQ.data?.[0]?.id || "<KNOWLEDGE_BASE_UUID>";
  const sampleKey = createdKey || "rk_live_YOUR_API_KEY";
  const swaggerBase = API_BASE.replace(/\/api\/v1$/, "");

  const SNIPPETS: Record<string, string> = {
    curl: `curl -X POST "${API_BASE}/retrieval/hybrid" \\
  -H "Content-Type: application/json" \\
  -H "X-API-Key: ${sampleKey}" \\
  -d '{
    "knowledge_base_id": "${sampleKbId}",
    "query": "Bagaimana prosedur pengajuan izin?",
    "top_k": 5,
    "search_type": "hybrid",
    "scope": "published",
    "filters": {"document_type": "regulation"}
  }'`,
    python: `import httpx

resp = httpx.post(
    "${API_BASE}/retrieval/hybrid",
    headers={"X-API-Key": "${sampleKey}"},
    json={
        "knowledge_base_id": "${sampleKbId}",
        "query": "Bagaimana prosedur pengajuan izin?",
        "top_k": 5,
        "scope": "published",
    },
)
data = resp.json()
for item in data["results"]:
    print(f"[{item['rank']}] {item['document_title']} (Hal {item['page_start']}): {item['content'][:160]}")`,
    langchain: `from langchain_core.retrievers import BaseRetriever
from langchain_core.documents import Document
import httpx

class RagKmsRetriever(BaseRetriever):
    api_url: str = "${API_BASE}/retrieval/hybrid"
    api_key: str = "${sampleKey}"
    knowledge_base_id: str = "${sampleKbId}"
    top_k: int = 5

    def _get_relevant_documents(self, query: str) -> list[Document]:
        r = httpx.post(
            self.api_url,
            headers={"X-API-Key": self.api_key},
            json={"knowledge_base_id": self.knowledge_base_id, "query": query, "top_k": self.top_k, "scope": "published"},
        )
        r.raise_for_status()
        return [
            Document(page_content=it["content"], metadata={**it["citation"], "score": it["score"], "chunk_id": it["chunk_id"]})
            for it in r.json()["results"]
        ]`,
    llamaindex: `from llama_index.core.retrievers import BaseRetriever
from llama_index.core.schema import NodeWithScore, TextNode
import httpx

class RagKmsLlamaRetriever(BaseRetriever):
    def _retrieve(self, query_bundle):
        r = httpx.post(
            "${API_BASE}/retrieval/hybrid",
            headers={"X-API-Key": "${sampleKey}"},
            json={"knowledge_base_id": "${sampleKbId}", "query": query_bundle.query_str, "top_k": 5, "scope": "published"},
        )
        r.raise_for_status()
        return [
            NodeWithScore(node=TextNode(text=it["content"], metadata=it["citation"]), score=it["score"])
            for it in r.json()["results"]
        ]`,
    fastapi: `from fastapi import FastAPI
import httpx

app = FastAPI(title="External AI Pemda / Kampus / SOC Copilot")

@app.post("/ask")
async def ask(question: str):
    async with httpx.AsyncClient() as client:
        ret = await client.post(
            "${API_BASE}/retrieval/hybrid",
            headers={"X-API-Key": "${sampleKey}"},
            json={"knowledge_base_id": "${sampleKbId}", "query": question, "top_k": 5, "scope": "published"},
        )
    contexts = ret.json()["results"]
    # Teruskan contexts ke LLM lokal (mis. Ollama) di aplikasi eksternal Anda
    return {"contexts": contexts}`,
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">API & External RAG Integration</h1>
          <p className="text-xs text-muted-foreground">
            Kelola API Key dengan scope & pembatasan Knowledge Base untuk AI Pemda, AI Kampus, AI Desa, SOC Copilot, dan AI Internal.
          </p>
        </div>
        <div className="flex gap-2">
          <a href={`${swaggerBase}/docs`} target="_blank" rel="noreferrer">
            <Button size="sm" variant="outline">
              <ExternalLink className="h-3.5 w-3.5" /> Swagger UI
            </Button>
          </a>
          <a href={`${swaggerBase}/openapi.json`} target="_blank" rel="noreferrer">
            <Button size="sm" variant="outline">OpenAPI JSON</Button>
          </a>
        </div>
      </div>

      {/* API Keys */}
      <Card>
        <CardHeader title="Manajemen API Key" description="Key disimpan sebagai hash HMAC-SHA256 dan hanya ditampilkan sekali saat pembuatan." />
        <CardContent className="space-y-4 text-xs">
          <div className="grid gap-3 sm:grid-cols-4 items-end">
            <div>
              <label className="mb-1 block font-medium">Nama Aplikasi Konsumen *</label>
              <Input value={keyName} onChange={(e) => setKeyName(e.target.value)} placeholder="Misal: AI Pemda Prod" />
            </div>
            <div>
              <label className="mb-1 block font-medium">Batasi ke Knowledge Base</label>
              <Select value={selectedKbId} onChange={(e) => setSelectedKbId(e.target.value)}>
                <option value="">Semua KB Published</option>
                {(kbsQ.data || []).map((kb) => (
                  <option key={kb.id} value={kb.id}>{kb.name}</option>
                ))}
              </Select>
            </div>
            <div>
              <label className="mb-1 block font-medium">Rate Limit / Menit</label>
              <Input type="number" value={rateLimit} onChange={(e) => setRateLimit(Number(e.target.value))} />
            </div>
            <Button onClick={() => createKeyMut.mutate()} disabled={!keyName}>
              <Plus className="h-4 w-4" /> Buat API Key
            </Button>
          </div>

          {createdKey && (
            <div className="rounded-lg border border-emerald-300 bg-emerald-50 p-3 flex items-center justify-between gap-3">
              <div>
                <div className="font-bold text-emerald-900">API Key Baru (Salin Sekarang — Tidak Ditampilkan Lagi):</div>
                <code className="text-xs font-mono text-emerald-800">{createdKey}</code>
              </div>
              <Button
                size="sm"
                variant="outline"
                onClick={() => {
                  navigator.clipboard.writeText(createdKey);
                  notify("API Key disalin ke clipboard.", "success");
                }}
              >
                <Copy className="h-3.5 w-3.5" /> Salin
              </Button>
            </div>
          )}

          <div className="space-y-2">
            {(keysQ.data || []).map((k) => (
              <div key={k.id} className="flex items-center justify-between rounded border p-3">
                <div>
                  <div className="font-semibold flex items-center gap-2">
                    <KeyRound className="h-3.5 w-3.5 text-primary" />
                    {k.name}
                    <code className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px]">{k.key_prefix}...</code>
                  </div>
                  <div className="mt-1 flex flex-wrap gap-1.5 text-[11px] text-muted-foreground">
                    <span>Rate: {k.rate_limit_per_minute}/mnt</span>
                    {(k.scopes || []).map((sc: string) => <Badge key={sc} variant="outline">{sc}</Badge>)}
                  </div>
                </div>
                <Button size="sm" variant="ghost" className="text-rose-600" onClick={() => revokeMut.mutate(k.id)}>
                  <Trash2 className="h-3.5 w-3.5" /> Cabut
                </Button>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>

      {/* Integration Examples */}
      <Card>
        <CardHeader
          title="Contoh Integrasi Eksternal"
          action={
            <div className="flex flex-wrap gap-1">
              {[
                { id: "curl", label: "cURL" },
                { id: "python", label: "Python" },
                { id: "langchain", label: "LangChain" },
                { id: "llamaindex", label: "LlamaIndex" },
                { id: "fastapi", label: "FastAPI RAG" },
              ].map((t) => (
                <Button key={t.id} size="sm" variant={codeTab === t.id ? "primary" : "outline"} onClick={() => setCodeTab(t.id as any)}>
                  {t.label}
                </Button>
              ))}
            </div>
          }
        />
        <CardContent>
          <pre className="rounded-lg bg-slate-950 p-4 font-mono text-xs text-slate-100 overflow-x-auto">
            {SNIPPETS[codeTab]}
          </pre>
        </CardContent>
      </Card>
    </div>
  );
}

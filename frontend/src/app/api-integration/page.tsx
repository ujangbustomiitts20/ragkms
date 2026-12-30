"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Copy, ExternalLink, KeyRound, Plus, Send, Trash2, Webhook } from "lucide-react";
import { API_BASE, apiFetch } from "@/lib/api";
import { useApp } from "@/components/providers";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  ConfirmDialog,
  Input,
  Select,
} from "@/components/ui/primitives";

export default function ApiIntegrationPage() {
  const { notify, t } = useApp();
  const qc = useQueryClient();

  // API Key form
  const [keyName, setKeyName] = useState("");
  const [selectedKbId, setSelectedKbId] = useState("");
  const [rateLimit, setRateLimit] = useState(60);
  const [expiresDays, setExpiresDays] = useState("");
  const [allowStaging, setAllowStaging] = useState(false);
  const [createdKey, setCreatedKey] = useState<string | null>(null);
  const [revokeTarget, setRevokeTarget] = useState<any | null>(null);

  // Webhook form
  const [hookName, setHookName] = useState("");
  const [hookUrl, setHookUrl] = useState("");
  const [hookKbId, setHookKbId] = useState("");
  const [hookSecret, setHookSecret] = useState("");
  const [deleteHookTarget, setDeleteHookTarget] = useState<any | null>(null);

  // Snippets
  const [codeTab, setCodeTab] = useState<"curl" | "python" | "langchain" | "llamaindex" | "fastapi" | "feedback">("curl");
  const [copiedTab, setCopiedTab] = useState(false);

  const keysQ = useQuery({ queryKey: ["api-keys"], queryFn: () => apiFetch<any[]>("/api-keys") });
  const kbsQ = useQuery({ queryKey: ["knowledge-bases"], queryFn: () => apiFetch<any[]>("/knowledge-bases") });
  const webhooksQ = useQuery({ queryKey: ["webhooks"], queryFn: () => apiFetch<any[]>("/webhooks") });

  const createKeyMut = useMutation({
    mutationFn: () => {
      const scopes = ["retrieval:read", "kb:read"];
      if (allowStaging) scopes.push("staging:read");
      return apiFetch<any>("/api-keys", {
        method: "POST",
        body: JSON.stringify({
          name: keyName,
          scopes,
          allowed_kb_ids: selectedKbId ? [selectedKbId] : null,
          rate_limit_per_minute: Number(rateLimit),
          expires_in_days: expiresDays ? Number(expiresDays) : null,
        }),
      });
    },
    onSuccess: (res) => {
      setKeyName("");
      setExpiresDays("");
      setAllowStaging(false);
      setCreatedKey(res.api_key);
      qc.invalidateQueries({ queryKey: ["api-keys"] });
      notify("API Key berhasil dibuat. Salin sekarang sebelum ditutup.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const revokeMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/api-keys/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      setRevokeTarget(null);
      qc.invalidateQueries({ queryKey: ["api-keys"] });
      notify("API Key berhasil dicabut.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const createHookMut = useMutation({
    mutationFn: () =>
      apiFetch("/webhooks", {
        method: "POST",
        body: JSON.stringify({
          name: hookName,
          target_url: hookUrl,
          knowledge_base_id: hookKbId || null,
          secret: hookSecret || null,
          events: ["kb.published", "kb.rolled_back"],
        }),
      }),
    onSuccess: () => {
      setHookName("");
      setHookUrl("");
      setHookSecret("");
      qc.invalidateQueries({ queryKey: ["webhooks"] });
      notify("Webhook publikasi berhasil didaftarkan.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const testHookMut = useMutation({
    mutationFn: (id: string) => apiFetch<any>(`/webhooks/${id}/test`, { method: "POST" }),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ["webhooks"] });
      notify(
        res.delivered
          ? `Webhook '${res.name}' merespons HTTP ${res.status_code}.`
          : `Webhook '${res.name}' gagal: ${res.error}`,
        res.delivered ? "success" : "error"
      );
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const deleteHookMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/webhooks/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      setDeleteHookTarget(null);
      qc.invalidateQueries({ queryKey: ["webhooks"] });
      notify("Webhook dihapus.", "success");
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
    "query": "Bagaimana syarat NIB dan izin usaha PTSP?",
    "top_k": 5,
    "search_type": "hybrid",
    "scope": "published",
    "use_glossary_expansion": true,
    "use_mmr": true,
    "expand_neighbors": 1,
    "expand_references": true,
    "only_active_effective": true,
    "recency_boost": true
  }'`,
    python: `import httpx

resp = httpx.post(
    "${API_BASE}/retrieval/hybrid",
    headers={"X-API-Key": "${sampleKey}"},
    json={
        "knowledge_base_id": "${sampleKbId}",
        "query": "Bagaimana syarat NIB dan izin usaha PTSP?",
        "top_k": 5,
        "scope": "published",
        "use_glossary_expansion": True,
        "use_mmr": True,
        "expand_neighbors": 1,
        "expand_references": True,
        "only_active_effective": True,
    },
)
data = resp.json()
print("Query Log ID:", data.get("query_log_id"))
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
            json={
                "knowledge_base_id": self.knowledge_base_id,
                "query": query,
                "top_k": self.top_k,
                "scope": "published",
                "use_glossary_expansion": True,
                "only_active_effective": True,
                "expand_references": True,
            },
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
            json={
                "knowledge_base_id": "${sampleKbId}",
                "query": query_bundle.query_str,
                "top_k": 5,
                "scope": "published",
                "use_glossary_expansion": True,
                "expand_neighbors": 1,
            },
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
            json={
                "knowledge_base_id": "${sampleKbId}",
                "query": question,
                "top_k": 5,
                "scope": "published",
                "use_glossary_expansion": True,
                "use_mmr": True,
                "only_active_effective": True,
            },
        )
    data = ret.json()
    # Teruskan data["results"] ke LLM lokal di aplikasi eksternal Anda
    return {"query_log_id": data.get("query_log_id"), "contexts": data["results"]}`,
    feedback: `# Kirim feedback relevansi dari aplikasi RAG eksternal (thumbs-up / thumbs-down)
curl -X POST "${API_BASE}/retrieval/feedback" \\
  -H "Content-Type: application/json" \\
  -H "X-API-Key: ${sampleKey}" \\
  -d '{
    "knowledge_base_id": "${sampleKbId}",
    "query_log_id": "<QUERY_LOG_ID_DARI_RESPONSE_RETRIEVAL>",
    "chunk_id": "<CHUNK_ID>",
    "query_text": "Bagaimana syarat NIB?",
    "rating": "relevant",
    "comment": "Sumber akurat dan sesuai perda aktif"
  }'`,
  };

  const copySnippet = () => {
    navigator.clipboard.writeText(SNIPPETS[codeTab]);
    setCopiedTab(true);
    notify("Kode snippet berhasil disalin ke clipboard.", "success");
    setTimeout(() => setCopiedTab(false), 2000);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">{t("api_title")}</h1>
          <p className="text-xs text-muted-foreground">{t("api_subtitle")}</p>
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
        <CardHeader
          title="Manajemen API Key & Telemetri Pemakaian"
          description="Key disimpan sebagai hash HMAC-SHA256, mendukung pembatasan KB, rate limit, masa berlaku, dan statistik query real-time."
        />
        <CardContent className="space-y-4 text-xs">
          <div className="grid gap-3 sm:grid-cols-5 items-end">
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
            <div>
              <label className="mb-1 block font-medium">Kedaluwarsa (Hari, Opsional)</label>
              <Input type="number" value={expiresDays} onChange={(e) => setExpiresDays(e.target.value)} placeholder="Mis. 90" />
            </div>
            <Button onClick={() => createKeyMut.mutate()} disabled={!keyName || createKeyMut.isPending}>
              <Plus className="h-4 w-4" /> Buat API Key
            </Button>
          </div>

          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input type="checkbox" checked={allowStaging} onChange={(e) => setAllowStaging(e.target.checked)} />
            <span>Izinkan scope <code className="rounded bg-slate-100 px-1">staging:read</code> (hanya untuk QA/Testing sebelum publikasi)</span>
          </label>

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
              <div key={k.id} className="flex flex-wrap items-center justify-between gap-2 rounded border p-3">
                <div>
                  <div className="font-semibold flex items-center gap-2">
                    <KeyRound className="h-3.5 w-3.5 text-primary" />
                    {k.name}
                    <code className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px]">{k.key_prefix}...</code>
                  </div>
                  <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-muted-foreground">
                    <span>Rate: <strong>{k.rate_limit_per_minute}/mnt</strong></span>
                    <span>Total Query: <strong>{k.query_count ?? 0}</strong></span>
                    {k.avg_latency_ms != null && <span>Avg Latency: <strong>{k.avg_latency_ms} ms</strong></span>}
                    {k.expires_at && <span>Exp: {new Date(k.expires_at).toLocaleDateString("id-ID")}</span>}
                    {k.last_used_at && <span>Terakhir dipakai: {new Date(k.last_used_at).toLocaleString("id-ID")}</span>}
                    {(k.scopes || []).map((sc: string) => <Badge key={sc} variant="outline">{sc}</Badge>)}
                  </div>
                </div>
                <Button size="sm" variant="ghost" className="text-rose-600" onClick={() => setRevokeTarget(k)}>
                  <Trash2 className="h-3.5 w-3.5" /> Cabut
                </Button>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>

      {/* Webhooks */}
      <Card>
        <CardHeader
          title={
            <span className="flex items-center gap-2">
              <Webhook className="h-4 w-4 text-primary" />
              Webhook Publikasi Knowledge Base (HMAC-SHA256)
            </span>
          }
          description="Kirim notifikasi HTTP otomatis ke aplikasi eksternal (AI Pemda, SOC Copilot, dll.) saat KB dipublikasikan atau di-rollback."
        />
        <CardContent className="space-y-4 text-xs">
          <div className="grid gap-3 sm:grid-cols-5 items-end">
            <div>
              <label className="mb-1 block font-medium">Nama Webhook *</label>
              <Input value={hookName} onChange={(e) => setHookName(e.target.value)} placeholder="Cache Invalidate AI Pemda" />
            </div>
            <div className="sm:col-span-2">
              <label className="mb-1 block font-medium">Target Endpoint URL *</label>
              <Input value={hookUrl} onChange={(e) => setHookUrl(e.target.value)} placeholder="http://ai-pemda.internal:9000/hooks/ragkms" />
            </div>
            <div>
              <label className="mb-1 block font-medium">Signing Secret (HMAC)</label>
              <Input type="password" value={hookSecret} onChange={(e) => setHookSecret(e.target.value)} placeholder="Opsional" />
            </div>
            <Button onClick={() => createHookMut.mutate()} disabled={!hookName || !hookUrl || createHookMut.isPending}>
              <Plus className="h-4 w-4" /> Tambah Webhook
            </Button>
          </div>
          <div className="max-w-xs">
            <label className="mb-1 block font-medium">Cakupan Knowledge Base</label>
            <Select value={hookKbId} onChange={(e) => setHookKbId(e.target.value)}>
              <option value="">Semua Knowledge Base</option>
              {(kbsQ.data || []).map((kb) => (
                <option key={kb.id} value={kb.id}>{kb.name}</option>
              ))}
            </Select>
          </div>

          <div className="space-y-2">
            {(webhooksQ.data || []).map((w) => (
              <div key={w.id} className="flex flex-wrap items-center justify-between gap-2 rounded border p-3">
                <div>
                  <div className="font-semibold flex items-center gap-2">
                    {w.name}
                    <Badge variant="outline">{w.kb_name}</Badge>
                    {w.has_secret && <Badge variant="success">HMAC-SHA256</Badge>}
                  </div>
                  <div className="font-mono text-[11px] text-slate-600 mt-0.5">{w.target_url}</div>
                  <div className="text-[11px] text-muted-foreground mt-0.5">
                    Events: {(w.events || []).join(", ")}
                    {w.last_status_code != null && ` · Last HTTP ${w.last_status_code}`}
                    {w.last_error && ` · Error: ${w.last_error}`}
                  </div>
                </div>
                <div className="flex items-center gap-1.5">
                  <Button size="sm" variant="outline" onClick={() => testHookMut.mutate(w.id)} disabled={testHookMut.isPending}>
                    <Send className="h-3.5 w-3.5" /> Test Ping
                  </Button>
                  <Button size="sm" variant="ghost" className="text-rose-600" onClick={() => setDeleteHookTarget(w)}>
                    <Trash2 className="h-3.5 w-3.5" />
                  </Button>
                </div>
              </div>
            ))}
            {(webhooksQ.data || []).length === 0 && (
              <p className="text-muted-foreground">Belum ada webhook publikasi terdaftar.</p>
            )}
          </div>
        </CardContent>
      </Card>

      {/* Integration Examples */}
      <Card>
        <CardHeader
          title="Contoh Integrasi Eksternal (Termasuk RAG v1.2.0 & Feedback Loop)"
          action={
            <div className="flex flex-wrap items-center gap-1">
              {[
                { id: "curl", label: "cURL" },
                { id: "python", label: "Python" },
                { id: "langchain", label: "LangChain" },
                { id: "llamaindex", label: "LlamaIndex" },
                { id: "fastapi", label: "FastAPI RAG" },
                { id: "feedback", label: "Feedback Loop" },
              ].map((item) => (
                <Button key={item.id} size="sm" variant={codeTab === item.id ? "primary" : "outline"} onClick={() => setCodeTab(item.id as any)}>
                  {item.label}
                </Button>
              ))}
              <Button size="sm" variant="secondary" onClick={copySnippet}>
                {copiedTab ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                {copiedTab ? "Tersalin" : "Salin Kode"}
              </Button>
            </div>
          }
        />
        <CardContent>
          <pre className="rounded-lg bg-slate-950 p-4 font-mono text-xs text-slate-100 overflow-x-auto">
            {SNIPPETS[codeTab]}
          </pre>
        </CardContent>
      </Card>

      <ConfirmDialog
        open={!!revokeTarget}
        title="Cabut API Key?"
        description={`Aplikasi yang menggunakan API Key '${revokeTarget?.name || ""}' (${revokeTarget?.key_prefix || ""}...) akan langsung kehilangan akses Retrieval API.`}
        confirmLabel="Ya, Cabut API Key"
        busy={revokeMut.isPending}
        onCancel={() => setRevokeTarget(null)}
        onConfirm={() => revokeTarget && revokeMut.mutate(revokeTarget.id)}
      />

      <ConfirmDialog
        open={!!deleteHookTarget}
        title="Hapus Webhook?"
        description={`Webhook '${deleteHookTarget?.name || ""}' tidak lagi menerima notifikasi saat Knowledge Base dipublikasikan.`}
        confirmLabel="Ya, Hapus Webhook"
        busy={deleteHookMut.isPending}
        onCancel={() => setDeleteHookTarget(null)}
        onConfirm={() => deleteHookTarget && deleteHookMut.mutate(deleteHookTarget.id)}
      />
    </div>
  );
}

"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CheckCircle,
  Edit3,
  Eye,
  Link2,
  PlugZap,
  Plus,
  RefreshCw,
  Star,
  Trash2,
  Wrench,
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
} from "@/components/ui/primitives";

export default function VectorsPage() {
  const { notify } = useApp();
  const qc = useQueryClient();

  const [selectedKbId, setSelectedKbId] = useState("");
  const [selectedKbConnId, setSelectedKbConnId] = useState("");
  const [activeConnId, setActiveConnId] = useState("");
  const [inspectCol, setInspectCol] = useState<string | null>(null);
  const [filterDocType, setFilterDocType] = useState("");
  const [reconcileRes, setReconcileRes] = useState<any | null>(null);

  // Dynamic Connection Modal State
  const [connModalOpen, setConnModalOpen] = useState(false);
  const [editingConn, setEditingConn] = useState<any | null>(null);
  const [connName, setConnName] = useState("");
  const [connAdapter, setConnAdapter] = useState("qdrant");
  const [connMode, setConnMode] = useState("server");
  const [connUrl, setConnUrl] = useState("http://127.0.0.1:6333");
  const [connLocalPath, setConnLocalPath] = useState("./data/qdrant_custom");
  const [connApiKey, setConnApiKey] = useState("");
  const [connIsDefault, setConnIsDefault] = useState(false);
  const [paramTestResult, setParamTestResult] = useState<any | null>(null);

  // Create Collection Modal State
  const [colModalOpen, setColModalOpen] = useState(false);
  const [newColName, setNewColName] = useState("");
  const [newColDim, setNewColDim] = useState(384);
  const [newColMetric, setNewColMetric] = useState("cosine");
  const [deleteConnTarget, setDeleteConnTarget] = useState<any | null>(null);

  const adaptersQ = useQuery({ queryKey: ["vec-adapters"], queryFn: () => apiFetch<any[]>("/vectors/adapters") });
  const connsQ = useQuery({ queryKey: ["vec-conns"], queryFn: () => apiFetch<any[]>("/vectors/connections") });
  const colsQ = useQuery({
    queryKey: ["vec-cols", activeConnId],
    queryFn: () =>
      apiFetch<any>(
        activeConnId ? `/vectors/collections?connection_id=${encodeURIComponent(activeConnId)}` : "/vectors/collections"
      ),
  });
  const kbsQ = useQuery({ queryKey: ["knowledge-bases"], queryFn: () => apiFetch<any[]>("/knowledge-bases") });

  const pointsQ = useQuery({
    queryKey: ["vec-points", inspectCol, activeConnId, filterDocType],
    queryFn: () => {
      const p = new URLSearchParams({ limit: "20" });
      if (activeConnId) p.set("connection_id", activeConnId);
      if (filterDocType.trim()) p.set("document_type", filterDocType.trim());
      return apiFetch<any>(`/vectors/collections/${inspectCol}/points?${p.toString()}`);
    },
    enabled: !!inspectCol,
  });

  const openCreateConn = () => {
    setEditingConn(null);
    setConnName("");
    setConnAdapter("qdrant");
    setConnMode("server");
    setConnUrl("http://127.0.0.1:6333");
    setConnLocalPath("./data/qdrant_secondary");
    setConnApiKey("");
    setConnIsDefault(false);
    setParamTestResult(null);
    setConnModalOpen(true);
  };

  const openEditConn = (c: any) => {
    setEditingConn(c);
    setConnName(c.name);
    setConnAdapter(c.adapter_type);
    setConnMode(c.mode || "local");
    setConnUrl(c.url || "http://127.0.0.1:6333");
    setConnLocalPath(c.local_path || "./data/qdrant");
    setConnApiKey("");
    setConnIsDefault(Boolean(c.is_default));
    setParamTestResult(null);
    setConnModalOpen(true);
  };

  const testParamsMut = useMutation({
    mutationFn: () =>
      apiFetch<any>("/vectors/connections/test-params", {
        method: "POST",
        body: JSON.stringify({
          adapter_type: connAdapter,
          mode: connMode,
          url: connMode === "server" ? connUrl : null,
          local_path: connMode === "local" ? connLocalPath : null,
          api_key: connApiKey || null,
        }),
      }),
    onSuccess: (res) => {
      setParamTestResult(res);
      notify(res.ok ? `Koneksi valid (${res.collection_count ?? 0} collections).` : `Uji koneksi gagal: ${res.error}`, res.ok ? "success" : "error");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const saveConnMut = useMutation({
    mutationFn: () => {
      const payload: any = {
        name: connName,
        mode: connMode,
        url: connMode === "server" ? connUrl : null,
        local_path: connMode === "local" ? connLocalPath : null,
        is_default: connIsDefault,
      };
      if (connApiKey) payload.api_key = connApiKey;
      if (editingConn) {
        return apiFetch(`/vectors/connections/${editingConn.id}`, {
          method: "PATCH",
          body: JSON.stringify(payload),
        });
      }
      payload.adapter_type = connAdapter;
      return apiFetch("/vectors/connections", {
        method: "POST",
        body: JSON.stringify(payload),
      });
    },
    onSuccess: () => {
      setConnModalOpen(false);
      qc.invalidateQueries({ queryKey: ["vec-conns"] });
      qc.invalidateQueries({ queryKey: ["vec-cols"] });
      notify(editingConn ? "Konfigurasi koneksi Vector DB diperbarui secara dinamis." : "Koneksi Vector DB baru berhasil ditambahkan.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const setDefaultMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/vectors/connections/${id}/set-default`, { method: "POST" }),
    onSuccess: (res: any) => {
      qc.invalidateQueries({ queryKey: ["vec-conns"] });
      qc.invalidateQueries({ queryKey: ["vec-cols"] });
      notify(`Koneksi '${res.name}' sekarang menjadi Vector DB Default aktif.`, "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const deleteConnMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/vectors/connections/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["vec-conns"] });
      notify("Koneksi Vector DB dihapus.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const testConnMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/vectors/connections/${id}/test`, { method: "POST" }),
    onSuccess: (res: any) => notify(res.ok ? `Koneksi sehat (${res.collection_count} collection).` : res.error, res.ok ? "success" : "error"),
  });

  const createColMut = useMutation({
    mutationFn: () =>
      apiFetch("/vectors/collections", {
        method: "POST",
        body: JSON.stringify({
          connection_id: activeConnId || undefined,
          collection_name: newColName,
          vector_dimension: Number(newColDim),
          distance_metric: newColMetric,
        }),
      }),
    onSuccess: () => {
      setColModalOpen(false);
      setNewColName("");
      qc.invalidateQueries({ queryKey: ["vec-cols"] });
      notify("Collection baru berhasil dibuat di Qdrant.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const assignKbConnMut = useMutation({
    mutationFn: () =>
      apiFetch(`/knowledge-bases/${selectedKbId}`, {
        method: "PATCH",
        body: JSON.stringify({ vector_connection_id: selectedKbConnId }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["knowledge-bases"] });
      notify("Koneksi Vector DB untuk Knowledge Base diperbarui secara dinamis.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const reindexMut = useMutation({
    mutationFn: () => apiFetch(`/vectors/knowledge-bases/${selectedKbId}/reindex`, { method: "POST" }),
    onSuccess: (res: any) => {
      qc.invalidateQueries({ queryKey: ["vec-cols"] });
      notify(`Reindex selesai: ${res.total_points_indexed} points pada ${res.collection_name}.`, "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const reconcileMut = useMutation({
    mutationFn: () => apiFetch(`/vectors/knowledge-bases/${selectedKbId}/reconcile`, { method: "POST" }),
    onSuccess: (res: any) => {
      setReconcileRes(res);
      qc.invalidateQueries({ queryKey: ["vec-cols"] });
      notify(`Rekonsiliasi selesai (konsisten=${res.is_consistent}).`, "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">Vector Database Management (Konfigurasi Dinamis)</h1>
          <p className="text-xs text-muted-foreground">
            Tambah, ubah, uji, dan aktifkan koneksi Vector DB (Qdrant Local / Qdrant Server HTTP+API Key / Memory) secara dinamis tanpa restart. PostgreSQL tetap menjadi source of truth.
          </p>
        </div>
        <div className="flex gap-2">
          <Button size="sm" variant="outline" onClick={() => setColModalOpen(true)}>
            <Plus className="h-3.5 w-3.5" /> Buat Collection
          </Button>
          <Button size="sm" onClick={openCreateConn}>
            <Plus className="h-3.5 w-3.5" /> Tambah Koneksi Vector DB
          </Button>
        </div>
      </div>

      {/* Adapter Availability Matrix (Honest Status) */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {(adaptersQ.data || []).map((ad) => (
          <Card key={ad.adapter_type}>
            <CardContent className="p-4 text-xs space-y-1.5">
              <div className="flex items-center justify-between">
                <span className="font-bold">{ad.name}</span>
                <StatusBadge status={ad.status} />
              </div>
              <p className="text-[11px] text-muted-foreground">{ad.notes}</p>
            </CardContent>
          </Card>
        ))}
      </div>

      {/* Dynamic Connections & KB Maintenance */}
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader
            title="Koneksi Vector Database Dinamis"
            description="Ubah endpoint/mode/API key terenkripsi atau ganti default aktif langsung dari GUI."
          />
          <CardContent className="space-y-2.5">
            {(connsQ.data || []).map((c) => (
              <div key={c.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border p-3 text-xs">
                <div className="min-w-0">
                  <div className="font-semibold flex flex-wrap items-center gap-1.5">
                    <span>{c.name}</span>
                    <Badge variant="outline">{c.adapter_type}/{c.mode}</Badge>
                    {c.is_default && <Badge variant="success">DEFAULT AKTIF</Badge>}
                    {!c.implemented && <Badge variant="warning">PLANNED</Badge>}
                    {c.has_api_key && <Badge variant="info">API Key Terenkripsi</Badge>}
                  </div>
                  <div className="mt-0.5 text-[11px] font-mono text-muted-foreground truncate">
                    {c.url || c.local_path || "in-memory"}
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-1">
                  <Button size="sm" variant="outline" onClick={() => testConnMut.mutate(c.id)} title="Test Koneksi">
                    <CheckCircle className="h-3.5 w-3.5" /> Test
                  </Button>
                  <Button size="sm" variant="outline" onClick={() => openEditConn(c)} title="Edit Konfigurasi">
                    <Edit3 className="h-3.5 w-3.5" />
                  </Button>
                  {!c.is_default && c.implemented && (
                    <Button size="sm" variant="secondary" onClick={() => setDefaultMut.mutate(c.id)} title="Jadikan Default">
                      <Star className="h-3.5 w-3.5" /> Default
                    </Button>
                  )}
                  {!c.is_default && (
                    <Button
                      size="sm"
                      variant="ghost"
                      className="text-rose-600 hover:bg-rose-50"
                      onClick={() => setDeleteConnTarget(c)}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </Button>
                  )}
                </div>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader
            title="Routing Koneksi per KB, Reindex & Rekonsiliasi"
            description="Arahkan Knowledge Base ke koneksi Vector DB tertentu, bangun ulang dari PostgreSQL, atau bersihkan orphan vector."
          />
          <CardContent className="space-y-3 text-xs">
            <div className="grid gap-2 sm:grid-cols-2">
              <div>
                <label className="mb-1 block font-medium">Pilih Knowledge Base</label>
                <Select
                  value={selectedKbId}
                  onChange={(e) => {
                    const id = e.target.value;
                    setSelectedKbId(id);
                    const found = (kbsQ.data || []).find((k) => k.id === id);
                    setSelectedKbConnId(found?.vector_connection_id || "");
                  }}
                >
                  <option value="">-- Pilih Knowledge Base --</option>
                  {(kbsQ.data || []).map((kb) => (
                    <option key={kb.id} value={kb.id}>
                      {kb.name} ({kb.vector_connection_name || "Default"})
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <label className="mb-1 block font-medium">Target Koneksi Vector DB</label>
                <Select value={selectedKbConnId} onChange={(e) => setSelectedKbConnId(e.target.value)}>
                  <option value="">-- Pilih Koneksi Qdrant --</option>
                  {(connsQ.data || [])
                    .filter((c) => c.implemented)
                    .map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name} ({c.mode})
                      </option>
                    ))}
                </Select>
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button
                size="sm"
                variant="secondary"
                disabled={!selectedKbId || !selectedKbConnId || assignKbConnMut.isPending}
                onClick={() => assignKbConnMut.mutate()}
              >
                <Link2 className="h-3.5 w-3.5" /> Terapkan Koneksi ke KB
              </Button>
              <Button size="sm" disabled={!selectedKbId || reindexMut.isPending} onClick={() => reindexMut.mutate()}>
                <RefreshCw className="h-3.5 w-3.5" /> Reindex KB dari PostgreSQL
              </Button>
              <Button size="sm" variant="outline" disabled={!selectedKbId || reconcileMut.isPending} onClick={() => reconcileMut.mutate()}>
                <Wrench className="h-3.5 w-3.5" /> Rekonsiliasi PG ↔ Qdrant
              </Button>
            </div>
            {reconcileRes && (
              <pre className="rounded bg-slate-950 p-3 text-[11px] text-emerald-300 overflow-x-auto">
                {JSON.stringify(reconcileRes, null, 2)}
              </pre>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Collections */}
      <Card>
        <CardHeader
          title={`Collections Aktif (${colsQ.data?.collections?.length ?? 0})`}
          description={`Menampilkan koleksi pada koneksi: ${colsQ.data?.connection_name || "Default"}`}
          action={
            <div className="flex items-center gap-2">
              <Select value={activeConnId} onChange={(e) => setActiveConnId(e.target.value)} className="w-56">
                <option value="">Koneksi Default Aktif</option>
                {(connsQ.data || [])
                  .filter((c) => c.implemented)
                  .map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name} ({c.mode})
                    </option>
                  ))}
              </Select>
              <Button size="sm" variant="outline" onClick={() => colsQ.refetch()}>
                <RefreshCw className="h-3.5 w-3.5" /> Refresh
              </Button>
            </div>
          }
        />
        <CardContent className="p-0 overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b bg-slate-50 text-left text-muted-foreground">
                <th className="p-3">Collection Name</th>
                <th className="p-3">Points</th>
                <th className="p-3">Dimension</th>
                <th className="p-3">Distance</th>
                <th className="p-3">Status</th>
                <th className="p-3 text-right">Inspeksi</th>
              </tr>
            </thead>
            <tbody>
              {(colsQ.data?.collections || []).map((col: any) => (
                <tr key={col.collection_name} className="border-b last:border-0">
                  <td className="p-3 font-mono font-medium">{col.collection_name}</td>
                  <td className="p-3 font-bold">{col.point_count}</td>
                  <td className="p-3">{col.vector_dimension}</td>
                  <td className="p-3 uppercase">{col.distance_metric}</td>
                  <td className="p-3"><StatusBadge status={col.generation_status || col.status} /></td>
                  <td className="p-3 text-right">
                    <Button size="sm" variant="outline" onClick={() => setInspectCol(col.collection_name)}>
                      <Eye className="h-3.5 w-3.5" /> Payload
                    </Button>
                  </td>
                </tr>
              ))}
              {(colsQ.data?.collections || []).length === 0 && (
                <tr>
                  <td colSpan={6} className="p-8 text-center text-muted-foreground">Belum ada collection pada koneksi ini.</td>
                </tr>
              )}
            </tbody>
          </table>
        </CardContent>
      </Card>

      {inspectCol && (
        <Card>
          <CardHeader
            title={`Payload Inspector — ${inspectCol}`}
            action={
              <div className="flex items-center gap-2">
                <Input
                  value={filterDocType}
                  onChange={(e) => setFilterDocType(e.target.value)}
                  placeholder="Filter document_type (mis: regulation)"
                  className="w-64"
                />
                <Button size="sm" variant="ghost" onClick={() => setInspectCol(null)}>Tutup</Button>
              </div>
            }
          />
          <CardContent className="space-y-2 max-h-96 overflow-y-auto">
            {(pointsQ.data?.points || []).map((p: any) => (
              <div key={p.point_id} className="rounded border p-3 text-xs space-y-1">
                <div className="font-mono text-[11px] text-primary">Point ID: {p.point_id}</div>
                <pre className="whitespace-pre-wrap text-[11px] bg-slate-50 p-2 rounded overflow-x-auto">
                  {JSON.stringify(p.payload, null, 2)}
                </pre>
              </div>
            ))}
          </CardContent>
        </Card>
      )}

      {/* Dynamic Add/Edit Connection Modal */}
      <Modal
        open={connModalOpen}
        title={editingConn ? `Edit Koneksi — ${editingConn.name}` : "Tambah Koneksi Vector Database Dinamis"}
        onClose={() => setConnModalOpen(false)}
      >
        <div className="space-y-4 text-xs">
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block font-medium">Nama Koneksi *</label>
              <Input
                value={connName}
                onChange={(e) => setConnName(e.target.value)}
                placeholder="Misal: Qdrant Production Server"
              />
            </div>
            <div>
              <label className="mb-1 block font-medium">Adapter Vector DB</label>
              <Select
                value={connAdapter}
                onChange={(e) => setConnAdapter(e.target.value)}
                disabled={!!editingConn}
              >
                <option value="qdrant">Qdrant (Implemented &amp; Default)</option>
                <option value="pgvector">PostgreSQL pgvector (Implemented — Requires PG + vector ext)</option>
                <option value="milvus">Milvus (Planned)</option>
                <option value="chromadb">ChromaDB (Planned)</option>
              </Select>
            </div>
          </div>

          {connAdapter === "qdrant" ? (
            <>
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block font-medium">Mode Operasi Qdrant</label>
                  <Select value={connMode} onChange={(e) => setConnMode(e.target.value)}>
                    <option value="server">Server HTTP/gRPC (Production / Docker)</option>
                    <option value="local">Local Embedded Path (On-Premise Single Node)</option>
                    <option value="memory">In-Memory (Testing Sementara)</option>
                  </Select>
                </div>
                {connMode === "server" && (
                  <div>
                    <label className="mb-1 block font-medium">Endpoint URL Qdrant *</label>
                    <Input
                      value={connUrl}
                      onChange={(e) => setConnUrl(e.target.value)}
                      placeholder="http://qdrant:6333 atau http://192.168.1.50:6333"
                    />
                  </div>
                )}
                {connMode === "local" && (
                  <div>
                    <label className="mb-1 block font-medium">Path Direktori Lokal *</label>
                    <Input
                      value={connLocalPath}
                      onChange={(e) => setConnLocalPath(e.target.value)}
                      placeholder="./data/qdrant_prod"
                    />
                  </div>
                )}
              </div>

              {connMode === "server" && (
                <div>
                  <label className="mb-1 block font-medium">
                    Qdrant API Key {editingConn?.has_api_key ? "(Kosongkan jika tidak diubah)" : "(Opsional, disimpan terenkripsi Fernet)"}
                  </label>
                  <Input
                    type="password"
                    value={connApiKey}
                    onChange={(e) => setConnApiKey(e.target.value)}
                    placeholder="Masukkan API Key Qdrant..."
                  />
                </div>
              )}

              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={connIsDefault}
                  onChange={(e) => setConnIsDefault(e.target.checked)}
                />
                <span>Jadikan sebagai koneksi Vector Database default aktif</span>
              </label>
            </>
          ) : connAdapter === "pgvector" ? (
            <div className="space-y-3">
              <div>
                <label className="mb-1 block font-medium">PostgreSQL Connection DSN (dengan ekstensi pgvector) *</label>
                <Input
                  value={connUrl}
                  onChange={(e) => setConnUrl(e.target.value)}
                  placeholder="postgresql://ragkms:password@postgres:5432/ragkms"
                />
              </div>
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={connIsDefault}
                  onChange={(e) => setConnIsDefault(e.target.checked)}
                />
                <span>Jadikan sebagai koneksi Vector Database default aktif</span>
              </label>
            </div>
          ) : (
            <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-amber-900">
              Adapter <strong>{connAdapter}</strong> saat ini berstatus <strong>PLANNED</strong>. Anda dapat mendaftarkan profil koneksinya untuk persiapan arsitektur, namun belum dapat dijadikan default aktif hingga implementasi adapter selesai.
            </div>
          )}

          {paramTestResult && (
            <pre className="rounded bg-slate-950 p-3 text-[11px] text-emerald-300 overflow-x-auto">
              {JSON.stringify(paramTestResult, null, 2)}
            </pre>
          )}

          <div className="flex flex-wrap justify-between gap-2 pt-2 border-t">
            <Button type="button" variant="outline" onClick={() => testParamsMut.mutate()} disabled={testParamsMut.isPending}>
              <PlugZap className="h-3.5 w-3.5" /> Test Koneksi Sebelum Simpan
            </Button>
            <div className="flex gap-2">
              <Button type="button" variant="outline" onClick={() => setConnModalOpen(false)}>Batal</Button>
              <Button type="button" onClick={() => saveConnMut.mutate()} disabled={!connName.trim() || saveConnMut.isPending}>
                {saveConnMut.isPending ? "Menyimpan..." : "Simpan Konfigurasi"}
              </Button>
            </div>
          </div>
        </div>
      </Modal>

      {/* Create Collection Modal */}
      <Modal open={colModalOpen} title="Buat Collection Qdrant Baru" onClose={() => setColModalOpen(false)}>
        <div className="space-y-3 text-xs">
          <div>
            <label className="mb-1 block font-medium">Nama Collection *</label>
            <Input value={newColName} onChange={(e) => setNewColName(e.target.value)} placeholder="misal: kb_perda_custom_v1" />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block font-medium">Vector Dimension</label>
              <Input type="number" value={newColDim} onChange={(e) => setNewColDim(Number(e.target.value))} />
            </div>
            <div>
              <label className="mb-1 block font-medium">Distance Metric</label>
              <Select value={newColMetric} onChange={(e) => setNewColMetric(e.target.value)}>
                <option value="cosine">Cosine</option>
                <option value="dot">Dot Product</option>
                <option value="euclid">Euclidean</option>
              </Select>
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setColModalOpen(false)}>Batal</Button>
            <Button onClick={() => createColMut.mutate()} disabled={!newColName.trim()}>Buat Collection</Button>
          </div>
        </div>
      </Modal>

      <ConfirmDialog
        open={!!deleteConnTarget}
        title="Hapus Koneksi Vector Database?"
        description={`Profil koneksi '${deleteConnTarget?.name || ""}' (${deleteConnTarget?.adapter_type || ""}) akan dihapus dari daftar koneksi.`}
        confirmLabel="Ya, Hapus Koneksi"
        busy={deleteConnMut.isPending}
        onCancel={() => setDeleteConnTarget(null)}
        onConfirm={() => {
          if (deleteConnTarget) {
            deleteConnMut.mutate(deleteConnTarget.id);
            setDeleteConnTarget(null);
          }
        }}
      />
    </div>
  );
}

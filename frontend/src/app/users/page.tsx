"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Edit3, Trash2, UserPlus } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useApp } from "@/components/providers";
import { Badge, Button, Card, CardContent, CardHeader, Input, Modal, Select } from "@/components/ui/primitives";

export default function UsersPage() {
  const { notify } = useApp();
  const qc = useQueryClient();

  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState("operator");

  // Edit User Modal state
  const [editUser, setEditUser] = useState<any | null>(null);
  const [editName, setEditName] = useState("");
  const [editRole, setEditRole] = useState("operator");
  const [editPassword, setEditPassword] = useState("");

  const usersQ = useQuery({
    queryKey: ["users"],
    queryFn: () => apiFetch<any[]>("/users"),
  });

  const createMut = useMutation({
    mutationFn: () =>
      apiFetch("/users", {
        method: "POST",
        body: JSON.stringify({ email, full_name: fullName, password, roles: [role] }),
      }),
    onSuccess: () => {
      setEmail("");
      setFullName("");
      setPassword("");
      qc.invalidateQueries({ queryKey: ["users"] });
      notify("Pengguna baru berhasil dibuat.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const toggleActiveMut = useMutation({
    mutationFn: ({ id, is_active }: { id: string; is_active: boolean }) =>
      apiFetch(`/users/${id}`, { method: "PATCH", body: JSON.stringify({ is_active }) }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["users"] });
      notify("Status pengguna diperbarui.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const updateUserMut = useMutation({
    mutationFn: () =>
      apiFetch(`/users/${editUser.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          full_name: editName,
          roles: [editRole],
          password: editPassword.length >= 8 ? editPassword : undefined,
        }),
      }),
    onSuccess: () => {
      setEditUser(null);
      setEditPassword("");
      qc.invalidateQueries({ queryKey: ["users"] });
      notify("Data pengguna & role berhasil diperbarui.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  const deleteMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/users/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["users"] });
      notify("Pengguna dihapus.", "success");
    },
    onError: (e: any) => notify(e.message, "error"),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold">User Management & RBAC</h1>
        <p className="text-xs text-muted-foreground">
          Kelola akun Administrator, Operator, Reviewer, dan Developer / API Consumer (khusus Administrator).
        </p>
      </div>

      <Card>
        <CardHeader title="Tambah Pengguna Baru" />
        <CardContent className="grid gap-3 sm:grid-cols-5 items-end text-xs">
          <div>
            <label className="mb-1 block font-medium">Nama Lengkap *</label>
            <Input value={fullName} onChange={(e) => setFullName(e.target.value)} placeholder="Budi Santoso" />
          </div>
          <div>
            <label className="mb-1 block font-medium">Email *</label>
            <Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="budi@instansi.go.id" />
          </div>
          <div>
            <label className="mb-1 block font-medium">Password (min 8) *</label>
            <Input type="password" value={password} onChange={(e) => setPassword(e.target.value)} />
          </div>
          <div>
            <label className="mb-1 block font-medium">Role RBAC</label>
            <Select value={role} onChange={(e) => setRole(e.target.value)}>
              <option value="operator">Operator</option>
              <option value="reviewer">Reviewer</option>
              <option value="developer">Developer / API Consumer</option>
              <option value="administrator">Administrator</option>
            </Select>
          </div>
          <Button onClick={() => createMut.mutate()} disabled={!email || !fullName || password.length < 8}>
            <UserPlus className="h-4 w-4" /> Tambah User
          </Button>
        </CardContent>
      </Card>

      <Card>
        <CardContent className="p-0 overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b bg-slate-50 text-left text-muted-foreground">
                <th className="p-3">Nama & Email</th>
                <th className="p-3">Role</th>
                <th className="p-3">Status</th>
                <th className="p-3 text-right">Aksi</th>
              </tr>
            </thead>
            <tbody>
              {(usersQ.data || []).map((u) => (
                <tr key={u.id} className="border-b last:border-0">
                  <td className="p-3">
                    <div className="font-semibold">{u.full_name}</div>
                    <div className="text-[11px] text-muted-foreground">{u.email}</div>
                  </td>
                  <td className="p-3">
                    <div className="flex flex-wrap gap-1">
                      {(u.roles || []).map((r: string) => <Badge key={r} variant="info">{r}</Badge>)}
                    </div>
                  </td>
                  <td className="p-3">
                    <Badge variant={u.is_active ? "success" : "danger"}>{u.is_active ? "AKTIF" : "NONAKTIF"}</Badge>
                  </td>
                  <td className="p-3 text-right space-x-1.5">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => {
                        setEditUser(u);
                        setEditName(u.full_name);
                        setEditRole(u.roles?.[0] || "operator");
                        setEditPassword("");
                      }}
                    >
                      <Edit3 className="h-3.5 w-3.5" /> Edit
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => toggleActiveMut.mutate({ id: u.id, is_active: !u.is_active })}
                    >
                      {u.is_active ? "Nonaktifkan" : "Aktifkan"}
                    </Button>
                    <Button size="sm" variant="ghost" className="text-rose-600" onClick={() => deleteMut.mutate(u.id)}>
                      <Trash2 className="h-3.5 w-3.5" />
                    </Button>
                  </td>
                </tr>
              ))}
              {usersQ.isError && (
                <tr>
                  <td colSpan={4} className="p-8 text-center text-rose-600">
                    Akses ditolak — hanya Administrator yang dapat mengelola pengguna.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </CardContent>
      </Card>

      <Modal open={!!editUser} title={`Edit Pengguna — ${editUser?.email || ""}`} onClose={() => setEditUser(null)}>
        <div className="space-y-3 text-xs">
          <div>
            <label className="mb-1 block font-medium">Nama Lengkap</label>
            <Input value={editName} onChange={(e) => setEditName(e.target.value)} />
          </div>
          <div>
            <label className="mb-1 block font-medium">Role RBAC</label>
            <Select value={editRole} onChange={(e) => setEditRole(e.target.value)}>
              <option value="operator">Operator</option>
              <option value="reviewer">Reviewer</option>
              <option value="developer">Developer / API Consumer</option>
              <option value="administrator">Administrator</option>
            </Select>
          </div>
          <div>
            <label className="mb-1 block font-medium">Reset Password (opsional, min 8 karakter)</label>
            <Input type="password" value={editPassword} onChange={(e) => setEditPassword(e.target.value)} placeholder="Biarkan kosong jika tidak diubah" />
          </div>
          <div className="flex justify-end gap-2 pt-2 border-t">
            <Button variant="outline" onClick={() => setEditUser(null)}>Batal</Button>
            <Button onClick={() => updateUserMut.mutate()} disabled={updateUserMut.isPending}>Simpan Perubahan</Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { ChevronDown, Power, Trash2, UserPlus } from "lucide-react";
import { ErrorState, PageHeader, SkeletonBlock } from "@/components/feedback/StatePanels";
import { Badge, statusBadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input, Label } from "@/components/ui/input";
import { api } from "@/services/api";
import type { AdminUserRecord } from "@/types/api";
import { formatDateTime, getInitials } from "@/utils/format";

export function AdminUsersPage() {
  const queryClient = useQueryClient();
  const [createOpen, setCreateOpen] = useState(false);
  const [newUsername, setNewUsername] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [newRole, setNewRole] = useState<"user" | "admin">("user");
  const [deleteTarget, setDeleteTarget] = useState<AdminUserRecord | null>(null);

  const usersQuery = useQuery({ queryKey: ["admin-users"], queryFn: api.adminListUsers });

  const createMut = useMutation({
    mutationFn: () => api.adminCreateUser({ username: newUsername, password: newPassword, role: newRole }),
    onSuccess: (u) => {
      toast.success(`Account '${u.username}' created.`);
      queryClient.invalidateQueries({ queryKey: ["admin-users"] });
      queryClient.invalidateQueries({ queryKey: ["overview"] });
      setCreateOpen(false);
      setNewUsername("");
      setNewPassword("");
      setNewRole("user");
    },
    onError: (err: Error) => toast.error(err.message),
  });

  const toggleActiveMut = useMutation({
    mutationFn: (u: AdminUserRecord) => api.adminUpdateUser(u.id, { is_active: !u.is_active }),
    onSuccess: (res) => {
      toast.success(`Account '${res.username}' ${res.is_active ? "activated" : "deactivated"}.`);
      queryClient.invalidateQueries({ queryKey: ["admin-users"] });
      queryClient.invalidateQueries({ queryKey: ["overview"] });
    },
    onError: (err: Error) => toast.error(err.message),
  });

  const deleteMut = useMutation({
    mutationFn: (id: number) => api.adminDeleteUser(id),
    onSuccess: (res) => {
      toast.success(res.message);
      queryClient.invalidateQueries({ queryKey: ["admin-users"] });
      queryClient.invalidateQueries({ queryKey: ["overview"] });
      setDeleteTarget(null);
    },
    onError: (err: Error) => toast.error(err.message),
  });

  if (usersQuery.isLoading) return <SkeletonBlock className="h-80" />;
  if (usersQuery.isError) {
    return <ErrorState message={(usersQuery.error as Error)?.message} onRetry={() => usersQuery.refetch()} />;
  }

  const users = usersQuery.data?.users || [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="User Management"
        subtitle="Create authorized traffic operator accounts and manage account access."
        actions={
          <Button onClick={() => setCreateOpen(true)}>
            <UserPlus className="h-4 w-4" />
            Create Account
          </Button>
        }
      />

      <Card>
        <CardContent className="p-4">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-left text-[13px]">
              <thead>
                <tr className="border-b border-border text-[11px] uppercase tracking-wider text-fg-muted">
                  <th className="py-2.5 pr-4">Account</th>
                  <th className="py-2.5 pr-4">Role</th>
                  <th className="py-2.5 pr-4">Status</th>
                  <th className="py-2.5 pr-4">Analyses</th>
                  <th className="py-2.5 pr-4">Created</th>
                  <th className="py-2.5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {users.map((u) => (
                  <tr key={u.id} className="hover:bg-secondary/30">
                    <td className="py-3 pr-4">
                      <div className="flex items-center gap-3">
                        <div className="flex h-8 w-8 items-center justify-center rounded-md bg-primary/15 text-xs font-semibold text-primary">
                          {getInitials(u.username)}
                        </div>
                        <span className="font-medium text-foreground">{u.username}</span>
                      </div>
                    </td>
                    <td className="py-3 pr-4">
                      <Badge variant={u.role === "admin" ? "ai" : "blue"}>
                        {u.role === "admin" ? "Administrator" : "Traffic Operator"}
                      </Badge>
                    </td>
                    <td className="py-3 pr-4">
                      <Badge variant={statusBadgeVariant(u.is_active ? "ACTIVE" : "INACTIVE")}>
                        {u.is_active ? "Active" : "Deactivated"}
                      </Badge>
                    </td>
                    <td className="py-3 pr-4 tabular-nums">{u.total_runs}</td>
                    <td className="py-3 pr-4 font-mono text-xs text-fg-secondary">
                      {formatDateTime(u.created_at)}
                    </td>
                    <td className="py-3 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        <Button
                          variant="secondary"
                          size="sm"
                          disabled={toggleActiveMut.isPending}
                          onClick={() => toggleActiveMut.mutate(u)}
                        >
                          <Power className="h-3.5 w-3.5" />
                          {u.is_active ? "Deactivate" : "Activate"}
                        </Button>
                        {u.username !== "admin" && (
                          <Button
                            variant="danger"
                            size="sm"
                            onClick={() => setDeleteTarget(u)}
                            aria-label="Delete user"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </Button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>

      {/* Create User Modal */}
      <Dialog open={createOpen} onOpenChange={setCreateOpen}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>Create Authorized Account</DialogTitle>
            <DialogDescription>
              Public registration is disabled. New accounts are provisioned only by an administrator.
            </DialogDescription>
          </DialogHeader>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              createMut.mutate();
            }}
            className="space-y-4"
          >
            <div className="space-y-1.5">
              <Label htmlFor="nu">Username</Label>
              <Input
                id="nu"
                value={newUsername}
                onChange={(e) => setNewUsername(e.target.value)}
                placeholder="Min 3 characters"
                required
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="np">Temporary Password</Label>
              <Input
                id="np"
                type="password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="Min 4 characters"
                required
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="nr">Role</Label>
              <div className="relative">
                <select
                  id="nr"
                  value={newRole}
                  onChange={(e) => setNewRole(e.target.value as "user" | "admin")}
                  className="flex h-11 w-full appearance-none rounded-control border border-border bg-background pl-3.5 pr-9 text-sm text-foreground"
                >
                  <option value="user">Traffic Operator</option>
                  <option value="admin">System Administrator</option>
                </select>
                <ChevronDown className="pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-muted" />
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="secondary" onClick={() => setCreateOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" disabled={createMut.isPending}>
                {createMut.isPending ? "Creating..." : "Create Account"}
              </Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>

      {/* Delete Confirmation Modal */}
      <Dialog open={Boolean(deleteTarget)} onOpenChange={(o) => !o && setDeleteTarget(null)}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>Delete user permanently?</DialogTitle>
            <DialogDescription>
              This deletes <b>{deleteTarget?.username}</b> along with their logs, fines, jobs and
              artifacts. Consider deactivating the account instead to preserve audit history.
            </DialogDescription>
          </DialogHeader>
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setDeleteTarget(null)}>
              Cancel
            </Button>
            <Button
              variant="danger"
              disabled={deleteMut.isPending}
              onClick={() => deleteTarget && deleteMut.mutate(deleteTarget.id)}
            >
              {deleteMut.isPending ? "Deleting..." : "Delete Permanently"}
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}

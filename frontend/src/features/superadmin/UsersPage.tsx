import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Search, UserRound } from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardDescription } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api";
import { formatDate } from "@/lib/utils";
import type { Paged, PlatformUser } from "@/lib/types";
import {
  DashboardShell,
  LoadingBlock,
  PageError
} from "@/components/shell/DashboardShell";
import { SuperAdminNav } from "@/components/shell/SuperAdminNav";

const ROLE_BADGES: Record<string, "default" | "success" | "warning" | "neutral"> = {
  superAdmin: "warning",
  agencyAdmin: "default",
  employee: "neutral",
  client: "neutral"
};

export default function UsersPage() {
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState("");
  const [q, setQ] = useState("");
  const [error, setError] = useState<string | null>(null);

  const list = useQuery({
    queryKey: ["platform-users", q],
    queryFn: () => {
      const search = new URLSearchParams({ limit: "50" });
      if (q) search.set("q", q);
      return api<Paged<PlatformUser>>(`/platform/users?${search.toString()}`);
    }
  });

  const toggle = useMutation({
    mutationFn: ({ uid, disabled }: { uid: string; disabled: boolean }) =>
      api<PlatformUser>(`/platform/users/${uid}/disable`, {
        method: "POST",
        body: { disabled }
      }),
    onSuccess: () => {
      setError(null);
      void queryClient.invalidateQueries({ queryKey: ["platform-users"] });
      void queryClient.invalidateQueries({ queryKey: ["platform-dashboard"] });
    },
    onError: (e) => setError(e instanceof Error ? e.message : "Action failed.")
  });

  return (
    <DashboardShell workspaceLabel="Nuavantra Tech platform">
      <SuperAdminNav />
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Users</h1>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
          Basic directory across all agencies — no private content.
        </p>
      </div>

      <Card>
        <div className="flex flex-wrap items-end gap-3">
          <form
            className="min-w-[220px] flex-1"
            onSubmit={(e) => {
              e.preventDefault();
              setQ(draft.trim());
            }}
          >
            <Label htmlFor="user-search">Search</Label>
            <div className="mt-1 flex gap-2">
              <Input
                id="user-search"
                data-testid="user-search"
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                placeholder="Email, name or agency"
              />
              <Button type="submit" variant="secondary" size="sm" aria-label="Search users">
                <Search className="h-4 w-4" aria-hidden />
              </Button>
            </div>
          </form>
        </div>

        {error && (
          <Alert variant="error" className="mt-4">
            {error}
          </Alert>
        )}

        <div className="mt-4">
          {list.isLoading ? (
            <LoadingBlock label="Loading users…" />
          ) : list.isError ? (
            <PageError message="Could not load users." onRetry={() => void list.refetch()} />
          ) : (list.data?.items.length ?? 0) === 0 ? (
            <p className="rounded-lg border border-dashed border-slate-300 p-6 text-center text-sm text-slate-500 dark:border-slate-700">
              No users match this search.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500 dark:border-slate-800">
                    <th className="py-2 pr-3">User</th>
                    <th className="py-2 pr-3">Role</th>
                    <th className="py-2 pr-3">Agency</th>
                    <th className="py-2 pr-3">Joined</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2 pr-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {list.data!.items.map((u) => (
                    <tr key={u.uid} className="border-b border-slate-100 dark:border-slate-800/70">
                      <td className="py-3 pr-3">
                        <span className="flex items-center gap-2 font-medium text-slate-800 dark:text-slate-200">
                          <UserRound className="h-4 w-4 text-slate-400" aria-hidden />
                          {u.displayName || u.email}
                        </span>
                        <span className="ml-6 block text-xs text-slate-500">{u.email}</span>
                      </td>
                      <td className="py-3 pr-3">
                        <Badge variant={ROLE_BADGES[u.role || ""] || "neutral"}>
                          {u.role || "—"}
                        </Badge>
                      </td>
                      <td className="py-3 pr-3 text-slate-500">{u.agencyName || u.agencyId || "—"}</td>
                      <td className="py-3 pr-3 text-slate-500">{formatDate(u.createdAt)}</td>
                      <td className="py-3 pr-3">
                        {u.disabled ? (
                          <Badge variant="danger">disabled</Badge>
                        ) : (
                          <Badge variant="success">active</Badge>
                        )}
                      </td>
                      <td className="py-3 pr-3 text-right">
                        <Button
                          size="sm"
                          variant={u.disabled ? "secondary" : "danger"}
                          disabled={toggle.isPending}
                          onClick={() => toggle.mutate({ uid: u.uid, disabled: !u.disabled })}
                        >
                          {u.disabled ? "Enable" : "Disable"}
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
        <CardDescription className="mt-4">
          Disabling revokes the user&apos;s sessions and blocks their token on the next request.
        </CardDescription>
      </Card>
    </DashboardShell>
  );
}

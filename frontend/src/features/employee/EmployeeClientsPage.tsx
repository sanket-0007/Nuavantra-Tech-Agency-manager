import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { DashboardShell, LoadingBlock, PageError } from "@/components/shell/DashboardShell";
import { EmployeePage } from "@/features/employee/EmployeeTabBar";
import { api } from "@/lib/api";
import { formatDate } from "@/lib/utils";
import type { Client, Paged } from "@/lib/types";

/**
 * Read-only client directory for employees — enough context for task work.
 * Management (create/edit/delete) stays with the agency admin.
 */
export default function EmployeeClientsPage() {
  const [search, setSearch] = useState("");

  const query = useQuery({
    queryKey: ["clients", search],
    queryFn: () => {
      const params = new URLSearchParams({ limit: "50" });
      if (search.trim()) params.set("q", search.trim());
      return api<Paged<Client>>(`/clients?${params.toString()}`);
    }
  });

  return (
    <EmployeePage>
    <DashboardShell workspaceLabel="Clients">
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Clients</h1>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
          Directory for your agency's accounts — read-only.
        </p>
      </div>

      <Card className="mb-6">
        <Label htmlFor="emp-client-search">Search</Label>
        <div className="relative mt-1">
          <Search
            className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
            aria-hidden
          />
          <Input
            id="emp-client-search"
            placeholder="Search by name…"
            className="pl-9"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
      </Card>

      {query.isLoading ? (
        <LoadingBlock label="Loading clients…" />
      ) : query.isError ? (
        <PageError message="Could not load clients." onRetry={() => void query.refetch()} />
      ) : (query.data?.items.length ?? 0) === 0 ? (
        <Card>
          <CardTitle>No clients found</CardTitle>
          <CardDescription>
            {search ? "Nothing matches your search." : "Your agency hasn't added clients yet."}
          </CardDescription>
        </Card>
      ) : (
        <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {query.data!.items
            .filter((c) => !c.isDeleted)
            .map((c) => (
              <li key={c.id}>
                <Card>
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="truncate font-semibold text-slate-900 dark:text-white">
                        {c.name}
                      </p>
                      <p className="mt-0.5 text-xs text-slate-500">
                        {formatDate(c.createdAt) || "—"}
                      </p>
                    </div>
                    <Badge
                      variant={
                        c.status === "active"
                          ? "success"
                          : c.status === "on_hold"
                            ? "warning"
                            : c.status === "churned"
                              ? "danger"
                              : "neutral"
                      }
                    >
                      {c.status}
                    </Badge>
                  </div>
                  {c.notes && (
                    <p className="mt-2 line-clamp-3 text-sm text-slate-500 dark:text-slate-400">
                      {c.notes}
                    </p>
                  )}
                </Card>
              </li>
            ))}
        </ul>
      )}
    </DashboardShell>
    </EmployeePage>
  );
}

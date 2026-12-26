import React, { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { FileSpreadsheet, Search } from "lucide-react";
import { ErrorState, PageHeader, SkeletonBlock } from "@/components/feedback/StatePanels";
import { Badge, congestionBadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { api } from "@/services/api";
import { formatCurrencyINR, formatDateTime } from "@/utils/format";

export function AdminLogsPage() {
  const [search, setSearch] = useState("");
  const query = useQuery({ queryKey: ["admin-logs"], queryFn: api.adminListLogs });

  const filtered = useMemo(() => {
    const logs = query.data?.logs || [];
    if (!search.trim()) return logs;
    const q = search.toLowerCase();
    return logs.filter(
      (l) => l.filename.toLowerCase().includes(q) || l.username.toLowerCase().includes(q)
    );
  }, [query.data, search]);

  if (query.isLoading) return <SkeletonBlock className="h-96" />;
  if (query.isError) return <ErrorState message={(query.error as Error)?.message} onRetry={() => query.refetch()} />;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Detection Logs"
        subtitle="Audit log of all completed video analyses recorded in SQLite."
        actions={
          <Button variant="secondary" asChild>
            <a href="/admin/export-history" download>
              <FileSpreadsheet className="h-4 w-4" />
              Export History CSV
            </a>
          </Button>
        }
      />

      <Card>
        <CardContent className="p-4">
          <div className="mb-4 max-w-xs">
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-muted" />
              <Input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Filter by operator or filename..."
                className="h-9 pl-9 text-xs"
              />
            </div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[820px] text-left text-[13px]">
              <thead>
                <tr className="border-b border-border text-[11px] uppercase tracking-wider text-fg-muted">
                  <th className="py-2.5 pr-3">ID</th>
                  <th className="py-2.5 pr-3">Operator</th>
                  <th className="py-2.5 pr-3">Video File</th>
                  <th className="py-2.5 pr-3">Cars / 2W / Bus / Truck</th>
                  <th className="py-2.5 pr-3">Avg Speed</th>
                  <th className="py-2.5 pr-3">Congestion</th>
                  <th className="py-2.5 pr-3">Alerts</th>
                  <th className="py-2.5 pr-3">Sim. Fines</th>
                  <th className="py-2.5">Date</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {filtered.map((l) => (
                  <tr key={l.id} className="hover:bg-secondary/30">
                    <td className="py-2.5 pr-3 font-mono text-xs text-fg-muted">#{l.id}</td>
                    <td className="py-2.5 pr-3 font-medium">{l.username}</td>
                    <td className="py-2.5 pr-3 max-w-[220px] truncate text-fg-secondary">{l.filename}</td>
                    <td className="py-2.5 pr-3 font-mono text-xs">
                      {l.cars} / {l.motorcycles} / {l.buses} / {l.trucks}
                    </td>
                    <td className="py-2.5 pr-3 font-mono text-xs">{l.avg_speed} km/h</td>
                    <td className="py-2.5 pr-3">
                      <Badge variant={congestionBadgeVariant(l.congestion_level)}>{l.congestion_level}</Badge>
                    </td>
                    <td className="py-2.5 pr-3 tabular-nums">{l.alerts.length}</td>
                    <td className="py-2.5 pr-3 font-mono text-xs">{formatCurrencyINR(l.total_fines)}</td>
                    <td className="py-2.5 font-mono text-xs text-fg-muted">{formatDateTime(l.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

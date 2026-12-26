import React, { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ScanText, Search } from "lucide-react";
import { EmptyState, ErrorState, PageHeader, SkeletonBlock } from "@/components/feedback/StatePanels";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { api } from "@/services/api";
import { formatDateTime } from "@/utils/format";

export function PlatesPage({
  embedded = false,
  filterLogId,
}: {
  embedded?: boolean;
  filterLogId?: number;
} = {}) {
  const [search, setSearch] = useState("");
  const query = useQuery({ queryKey: ["plates"], queryFn: api.listPlates });

  const filtered = useMemo(() => {
    const items = (query.data?.plates || []).filter(
      (p) => filterLogId === undefined || p.log_id === filterLogId
    );
    if (!search.trim()) return items;
    const q = search.toLowerCase();
    return items.filter(
      (p) => p.plate.toLowerCase().includes(q) || p.filename.toLowerCase().includes(q)
    );
  }, [query.data, search, filterLogId]);

  if (query.isLoading) {
    return (
      <div className="space-y-4">
        <SkeletonBlock className="h-12 w-72" />
        <SkeletonBlock className="h-72" />
      </div>
    );
  }
  if (query.isError) {
    return <ErrorState message={(query.error as Error)?.message} onRetry={() => query.refetch()} />;
  }

  return (
    <div className="space-y-6">
      {!embedded && (
        <PageHeader
          title="Number Plates"
          subtitle="Validated registration plates recognized across your authorized traffic analyses."
        />
      )}

      <Card>
        <CardContent className="p-4">
          <div className="mb-4 max-w-xs">
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-muted" />
              <Input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search plate or filename..."
                className="h-9 pl-9 text-xs"
              />
            </div>
          </div>

          {filtered.length === 0 ? (
            <EmptyState
              icon={ScanText}
              title="No recognized number plates yet"
              description="Number plates appear here when OCR extracts a valid match for your selected regional plate profile (IN, PH, or GENERIC)."
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[640px] text-left text-[13px]">
                <thead>
                  <tr className="border-b border-border text-[11px] uppercase tracking-wider text-fg-muted">
                    <th className="py-2.5 pr-4">Plate Number</th>
                    <th className="py-2.5 pr-4">Track ID</th>
                    <th className="py-2.5 pr-4">Source Video</th>
                    <th className="py-2.5 pr-4">Operator</th>
                    <th className="py-2.5">Date</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {filtered.map((p, idx) => (
                    <tr key={`${p.log_id}-${p.track_id}-${idx}`} className="hover:bg-secondary/30">
                      <td className="py-3 pr-4 font-mono font-semibold text-foreground">{p.plate}</td>
                      <td className="py-3 pr-4 font-mono text-xs text-fg-secondary">#{p.track_id}</td>
                      <td className="py-3 pr-4 max-w-[260px] truncate">{p.filename}</td>
                      <td className="py-3 pr-4 text-fg-secondary">{p.username}</td>
                      <td className="py-3 font-mono text-xs text-fg-muted">{formatDateTime(p.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

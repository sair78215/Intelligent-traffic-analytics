import React from "react";
import { useQuery } from "@tanstack/react-query";
import { Download, FileSpreadsheet, Video } from "lucide-react";
import { EmptyState, ErrorState, PageHeader, SkeletonBlock } from "@/components/feedback/StatePanels";
import { Badge, statusBadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/hooks/useAuth";
import { api } from "@/services/api";
import { formatDateTime } from "@/utils/format";

export function ReportsPage({ embedded = false }: { embedded?: boolean } = {}) {
  const { user } = useAuth();
  const jobsQuery = useQuery({ queryKey: ["jobs"], queryFn: api.listJobs });

  if (jobsQuery.isLoading) {
    return <SkeletonBlock className="h-80" />;
  }
  if (jobsQuery.isError) {
    return <ErrorState message={(jobsQuery.error as Error)?.message} onRetry={() => jobsQuery.refetch()} />;
  }

  const completed = (jobsQuery.data?.jobs || []).filter((j) => j.status === "COMPLETED");

  return (
    <div className="space-y-6">
      {!embedded && (
        <PageHeader
          title="Reports & Exports"
          subtitle="Download structured CSV summaries and annotated traffic output videos."
          actions={
            user?.role === "admin" ? (
              <Button variant="secondary" asChild>
                <a href="/admin/export-history" download>
                  <FileSpreadsheet className="h-4 w-4" />
                  Export All History CSV
                </a>
              </Button>
            ) : undefined
          }
        />
      )}

      <Card>
        <CardHeader>
          <CardTitle>Completed Analysis Artifacts</CardTitle>
          <CardDescription>Every analysis job produces an isolated CSV report and annotated MP4 file.</CardDescription>
        </CardHeader>
        <CardContent>
          {completed.length === 0 ? (
            <EmptyState
              icon={FileSpreadsheet}
              title="No downloadable reports yet"
              description="Complete a video analysis to export CSV traffic reports and annotated output footage."
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[680px] text-left text-[13px]">
                <thead>
                  <tr className="border-b border-border text-[11px] uppercase tracking-wider text-fg-muted">
                    <th className="py-2.5 pr-4">Video Filename</th>
                    <th className="py-2.5 pr-4">Completed</th>
                    <th className="py-2.5 pr-4">Status</th>
                    <th className="py-2.5 text-right">Downloads</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {completed.map((j) => (
                    <tr key={j.job_id} className="hover:bg-secondary/30">
                      <td className="py-3 pr-4 font-medium text-foreground">{j.original_filename}</td>
                      <td className="py-3 pr-4 font-mono text-xs text-fg-secondary">
                        {formatDateTime(j.completed_at || j.created_at)}
                      </td>
                      <td className="py-3 pr-4">
                        <Badge variant={statusBadgeVariant(j.status)}>{j.status}</Badge>
                      </td>
                      <td className="py-3 text-right">
                        <div className="inline-flex gap-2">
                          <Button variant="secondary" size="sm" asChild>
                            <a href={`/api/v1/jobs/${j.job_id}/report`} download>
                              <Download className="h-3.5 w-3.5" />
                              CSV
                            </a>
                          </Button>
                          <Button variant="outline" size="sm" asChild>
                            <a href={`/api/v1/jobs/${j.job_id}/video?download=1`} download>
                              <Video className="h-3.5 w-3.5" />
                              MP4
                            </a>
                          </Button>
                        </div>
                      </td>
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

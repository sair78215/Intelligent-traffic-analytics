import React, { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { ChevronDown, Download, History, Play, Plus, Search, Trash2 } from "lucide-react";
import { EmptyState, ErrorState, PageHeader, SkeletonBlock } from "@/components/feedback/StatePanels";
import { Badge, congestionBadgeVariant, statusBadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { api } from "@/services/api";
import type { DetectionLogRecord, JobRecord } from "@/types/api";
import { formatDateTime, totalFromDetections } from "@/utils/format";

const ANALYTICS_QUERY_KEYS = [
  ["jobs"],
  ["user-logs"],
  ["admin-logs"],
  ["overview"],
  ["fines"],
  ["admin-fines"],
  ["plates"],
  ["admin-users"],
  ["system-health"],
] as const;

export function HistoryPage({ embedded = false }: { embedded?: boolean } = {}) {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [pendingDelete, setPendingDelete] = useState<JobRecord | null>(null);
  const [pendingDeleteLog, setPendingDeleteLog] = useState<DetectionLogRecord | null>(null);

  const jobsQuery = useQuery({ queryKey: ["jobs"], queryFn: api.listJobs });
  const logsQuery = useQuery({ queryKey: ["user-logs"], queryFn: api.listLogs });

  const invalidateAllAnalytics = () => {
    for (const key of ANALYTICS_QUERY_KEYS) {
      queryClient.invalidateQueries({ queryKey: key });
    }
  };

  const deleteMut = useMutation({
    mutationFn: (jobId: string) => api.deleteJob(jobId),
    onSuccess: (_res, deletedJobId) => {
      toast.success("Analysis and all associated analytics deleted.");
      queryClient.removeQueries({ queryKey: ["job", deletedJobId] });
      invalidateAllAnalytics();
      setPendingDelete(null);
    },
    onError: (err: Error) => toast.error(err.message),
  });

  const deleteLogMut = useMutation({
    mutationFn: (logId: number) => api.deleteLog(logId),
    onSuccess: (res) => {
      toast.success("Analysis record and all associated analytics deleted.");
      if (res.deleted_job_id) {
        queryClient.removeQueries({ queryKey: ["job", res.deleted_job_id] });
      }
      invalidateAllAnalytics();
      setPendingDeleteLog(null);
    },
    onError: (err: Error) => toast.error(err.message),
  });

  const allJobs = jobsQuery.data?.jobs || [];
  const allLogs = logsQuery.data?.logs || [];

  const filtered = useMemo(() => {
    return allJobs.filter((j) => {
      const matchText =
        !search.trim() ||
        j.original_filename.toLowerCase().includes(search.toLowerCase()) ||
        j.username.toLowerCase().includes(search.toLowerCase());
      const matchStatus = statusFilter === "ALL" || j.status === statusFilter;
      return matchText && matchStatus;
    });
  }, [allJobs, search, statusFilter]);

  // Show pre-v2 / orphaned detection_logs that do not have an associated v2 job record
  const legacyLogs = useMemo(() => {
    const jobIds = new Set(allJobs.map((j) => j.job_id));
    const jobFilenamesDates = new Set(allJobs.map((j) => `${j.original_filename}|${j.completed_at || j.created_at}`));
    return allLogs.filter((l) => {
      if (l.job_id && jobIds.has(l.job_id)) return false;
      if (jobFilenamesDates.has(`${l.filename}|${l.created_at}`)) return false;
      if (statusFilter !== "ALL" && statusFilter !== "COMPLETED") return false;
      if (!search.trim()) return true;
      const q = search.toLowerCase();
      return l.filename.toLowerCase().includes(q) || l.username.toLowerCase().includes(q);
    });
  }, [allLogs, allJobs, search, statusFilter]);

  if (jobsQuery.isLoading || logsQuery.isLoading) {
    return (
      <div className="space-y-4">
        <SkeletonBlock className="h-12 w-72" />
        <SkeletonBlock className="h-96" />
      </div>
    );
  }
  if (jobsQuery.isError) {
    return <ErrorState message={(jobsQuery.error as Error)?.message} onRetry={() => jobsQuery.refetch()} />;
  }

  const hasAnyFilter = Boolean(search.trim()) || statusFilter !== "ALL";
  const isCompletelyEmpty = allJobs.length === 0 && legacyLogs.length === 0 && !hasAnyFilter;

  return (
    <div className="space-y-6">
      {!embedded && (
        <PageHeader
          title="Analysis History"
          subtitle="Browse, search, open, download or manage your recorded video analysis jobs."
          actions={
            <Button asChild>
              <Link to="/analysis/new">
                <Plus className="h-4 w-4" />
                New Analysis
              </Link>
            </Button>
          }
        />
      )}

      <Card>
        <CardContent className="p-4">
          <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="relative w-full sm:max-w-xs">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-muted" />
              <Input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search by filename..."
                className="h-9 pl-9 text-xs"
              />
            </div>
            <div className="relative inline-block">
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                aria-label="Filter by status"
                className="h-9 appearance-none rounded-control border border-border bg-background pl-3 pr-9 text-xs text-foreground"
              >
                <option value="ALL">All statuses</option>
                <option value="COMPLETED">Completed</option>
                <option value="RUNNING">Running</option>
                <option value="QUEUED">Queued</option>
                <option value="FAILED">Failed</option>
              </select>
              <ChevronDown className="pointer-events-none absolute right-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-fg-muted" />
            </div>
          </div>

          {filtered.length === 0 && legacyLogs.length === 0 ? (
            <EmptyState
              icon={History}
              title={isCompletelyEmpty ? "No analyses yet" : "No matching analyses"}
              description={
                isCompletelyEmpty
                  ? "Upload your first traffic video to start building an analysis history."
                  : "No jobs or legacy records match your current search or status filter."
              }
              action={
                isCompletelyEmpty ? (
                  <Button asChild>
                    <Link to="/analysis/new">Upload Traffic Video</Link>
                  </Button>
                ) : undefined
              }
            />
          ) : filtered.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[780px] text-left text-[13px]">
                <thead>
                  <tr className="border-b border-border text-[11px] uppercase tracking-wider text-fg-muted">
                    <th className="py-2.5 pr-4">Analysis</th>
                    <th className="py-2.5 pr-4">Date</th>
                    <th className="py-2.5 pr-4">Vehicles</th>
                    <th className="py-2.5 pr-4">Est. Speed</th>
                    <th className="py-2.5 pr-4">Congestion</th>
                    <th className="py-2.5 pr-4">Alerts</th>
                    <th className="py-2.5 pr-4">Status</th>
                    <th className="py-2.5 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {filtered.map((job) => (
                    <tr key={job.job_id} className="hover:bg-secondary/30">
                      <td className="py-3 pr-4">
                        <div className="flex items-center gap-3">
                          <img
                            src={`/api/v1/jobs/${job.job_id}/thumbnail`}
                            alt=""
                            className="h-10 w-16 shrink-0 rounded border border-border bg-black object-cover"
                            onError={(e) => {
                              (e.currentTarget as HTMLImageElement).style.display = "none";
                            }}
                          />
                          <div className="min-w-0">
                            <Link
                              to={`/analysis/${job.job_id}`}
                              className="block max-w-[230px] truncate font-medium text-foreground hover:text-primary"
                            >
                              {job.original_filename}
                            </Link>
                            <div className="font-mono text-[10px] text-fg-muted">
                              {job.job_id.slice(0, 8)} · {job.username}
                            </div>
                          </div>
                        </div>
                      </td>
                      <td className="py-3 pr-4 font-mono text-xs text-fg-secondary">
                        {formatDateTime(job.created_at)}
                      </td>
                      <td className="py-3 pr-4 tabular-nums">
                        {job.summary ? totalFromDetections(job.summary.total_detections) : "—"}
                      </td>
                      <td className="py-3 pr-4 font-mono text-xs">
                        {job.summary && job.summary.avg_speed_kmh > 0
                          ? `${job.summary.avg_speed_kmh} km/h`
                          : "—"}
                      </td>
                      <td className="py-3 pr-4">
                        {job.summary ? (
                          <Badge variant={congestionBadgeVariant(job.summary.congestion_level)}>
                            {job.summary.congestion_level}
                          </Badge>
                        ) : (
                          "—"
                        )}
                      </td>
                      <td className="py-3 pr-4 tabular-nums">
                        {job.summary ? job.summary.alerts.length : "—"}
                      </td>
                      <td className="py-3 pr-4">
                        <Badge variant={statusBadgeVariant(job.status)}>{job.status}</Badge>
                      </td>
                      <td className="py-3 text-right">
                        <div className="inline-flex items-center gap-1">
                          <Button variant="ghost" size="sm" asChild>
                            <Link to={`/analysis/${job.job_id}`} aria-label="Open analysis">
                              <Play className="h-3.5 w-3.5" />
                            </Link>
                          </Button>
                          {job.status === "COMPLETED" && (
                            <Button variant="ghost" size="sm" asChild>
                              <a
                                href={`/api/v1/jobs/${job.job_id}/report`}
                                download
                                aria-label="Download report"
                              >
                                <Download className="h-3.5 w-3.5" />
                              </a>
                            </Button>
                          )}
                          <Button
                            variant="ghost"
                            size="sm"
                            aria-label="Delete analysis"
                            onClick={() => setPendingDelete(job)}
                            className="text-critical hover:bg-critical/10 hover:text-critical"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </Button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="rounded-lg border border-dashed border-border bg-secondary/20 px-4 py-6 text-center text-xs text-fg-muted">
              No v2 isolated video jobs yet. Upload a video via <b className="text-foreground">New Analysis</b> for
              annotated playback and downloadable artifacts. Earlier records are shown below.
            </div>
          )}
        </CardContent>
      </Card>

      {legacyLogs.length > 0 && (
        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle>Earlier Analysis Records</CardTitle>
                <CardDescription>
                  Historical runs recorded before isolated v2 job storage (statistics preserved; video playback unavailable).
                </CardDescription>
              </div>
              <Badge variant="neutral">Legacy</Badge>
            </div>
          </CardHeader>
          <CardContent>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[740px] text-left text-[13px]">
                <thead>
                  <tr className="border-b border-border text-[11px] uppercase tracking-wider text-fg-muted">
                    <th className="py-2.5 pr-4">Video Filename</th>
                    <th className="py-2.5 pr-4">Date</th>
                    <th className="py-2.5 pr-4">Cars / 2W / Bus / Truck</th>
                    <th className="py-2.5 pr-4">Est. Speed</th>
                    <th className="py-2.5 pr-4">IN / OUT</th>
                    <th className="py-2.5 pr-4">Congestion</th>
                    <th className="py-2.5 pr-4 text-right">Alerts</th>
                    <th className="py-2.5 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {legacyLogs.map((l) => (
                    <tr key={l.id} className="hover:bg-secondary/30">
                      <td className="py-3 pr-4">
                        <div className="flex items-center gap-2">
                          <span className="max-w-[240px] truncate font-medium text-foreground">{l.filename}</span>
                          <Badge variant="neutral">LOG #{l.id}</Badge>
                        </div>
                      </td>
                      <td className="py-3 pr-4 font-mono text-xs text-fg-secondary">
                        {formatDateTime(l.created_at)}
                      </td>
                      <td className="py-3 pr-4 font-mono text-xs">
                        {l.cars} / {l.motorcycles} / {l.buses} / {l.trucks}
                      </td>
                      <td className="py-3 pr-4 font-mono text-xs">{l.avg_speed} km/h</td>
                      <td className="py-3 pr-4 font-mono text-xs">
                        {l.entries} / {l.exits}
                      </td>
                      <td className="py-3 pr-4">
                        <Badge variant={congestionBadgeVariant(l.congestion_level)}>{l.congestion_level}</Badge>
                      </td>
                      <td className="py-3 pr-4 text-right tabular-nums">{l.alerts.length}</td>
                      <td className="py-3 text-right">
                        <Button
                          variant="ghost"
                          size="sm"
                          aria-label={`Delete analysis record ${l.id}`}
                          onClick={() => setPendingDeleteLog(l)}
                          className="text-critical hover:bg-critical/10 hover:text-critical"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}

      <Dialog open={Boolean(pendingDelete)} onOpenChange={(o) => !o && setPendingDelete(null)}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>Delete analysis and all its data?</DialogTitle>
            <DialogDescription>
              This permanently removes <b>{pendingDelete?.original_filename}</b>, its annotated video,
              CSV report, violation evidence, and all stored analytics from the Dashboard, Traffic Analytics,
              Number Plates, Alerts, Violations, and Admin views.
            </DialogDescription>
          </DialogHeader>
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setPendingDelete(null)}>
              Cancel
            </Button>
            <Button
              variant="danger"
              disabled={deleteMut.isPending}
              onClick={() => pendingDelete && deleteMut.mutate(pendingDelete.job_id)}
            >
              {deleteMut.isPending ? "Deleting..." : "Delete Everything"}
            </Button>
          </div>
        </DialogContent>
      </Dialog>

      <Dialog open={Boolean(pendingDeleteLog)} onOpenChange={(o) => !o && setPendingDeleteLog(null)}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>Delete stored analytics record?</DialogTitle>
            <DialogDescription>
              This permanently removes <b>{pendingDeleteLog?.filename}</b> (LOG #{pendingDeleteLog?.id})
              and its analytics from the Dashboard, Traffic Analytics, Number Plates, Alerts, Violations,
              and Admin views.
            </DialogDescription>
          </DialogHeader>
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setPendingDeleteLog(null)}>
              Cancel
            </Button>
            <Button
              variant="danger"
              disabled={deleteLogMut.isPending}
              onClick={() => pendingDeleteLog && deleteLogMut.mutate(pendingDeleteLog.id)}
            >
              {deleteLogMut.isPending ? "Deleting..." : "Delete Everything"}
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}

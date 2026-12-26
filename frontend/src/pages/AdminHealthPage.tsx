import React from "react";
import { useQuery } from "@tanstack/react-query";
import { Activity, Cpu, Database, HardDrive, RefreshCw } from "lucide-react";
import { KpiCard } from "@/components/analytics/KpiCard";
import { ErrorState, PageHeader, SkeletonBlock } from "@/components/feedback/StatePanels";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/services/api";
import { formatBytes } from "@/utils/format";

export function AdminHealthPage() {
  const query = useQuery({
    queryKey: ["system-health"],
    queryFn: api.adminGetSystemHealth,
    refetchInterval: 10000,
  });

  if (query.isLoading) return <SkeletonBlock className="h-80" />;
  if (query.isError || !query.data) {
    return <ErrorState message={(query.error as Error)?.message} onRetry={() => query.refetch()} />;
  }

  const h = query.data;

  const checks = [
    { label: "FastAPI Server", ok: h.api_status === "ok", detail: `v${h.version}` },
    { label: "SQLite Database (WAL)", ok: h.db_status === "ok", detail: h.db_status.toUpperCase() },
    { label: "YOLOv8s OpenVINO Model", ok: h.yolo_loaded, detail: h.yolo_loaded ? "Loaded" : "Missing" },
    { label: "EasyOCR Engine", ok: h.ocr_loaded, detail: h.ocr_loaded ? "Loaded (CPU)" : "Missing" },
    { label: "Dedicated Plate Detector", ok: h.plate_model_loaded, detail: h.plate_model_loaded ? "Loaded" : "Fallback crop active" },
    { label: "FFmpeg H.264 Transcoder", ok: h.ffmpeg_available, detail: h.ffmpeg_available ? "Available" : "Not installed (mp4v fallback)" },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="System Health"
        subtitle="Live backend telemetry queried directly from the FastAPI server."
        actions={
          <Button variant="secondary" size="sm" onClick={() => query.refetch()}>
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </Button>
        }
      />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="HTTP Requests Served" value={h.http_requests_total} icon={Activity} tone="blue" />
        <KpiCard
          label="Last Job Throughput"
          value={h.last_job_fps > 0 ? h.last_job_fps.toFixed(2) : "—"}
          unit={h.last_job_fps > 0 ? "fps" : undefined}
          icon={Cpu}
          tone="success"
        />
        <KpiCard label="Artifacts Storage" value={formatBytes(h.artifacts_storage_bytes)} icon={HardDrive} tone="info" />
        <KpiCard label="Failed Jobs" value={h.jobs.FAILED || 0} icon={Database} tone={h.jobs.FAILED ? "critical" : "success"} />
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Component Status</CardTitle>
            <CardDescription>Real-time readiness checks (auto-refreshes every 10s)</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2.5">
            {checks.map((c) => (
              <div
                key={c.label}
                className="flex items-center justify-between rounded-lg border border-border bg-secondary/35 px-3.5 py-2.5 text-xs"
              >
                <span className="font-medium text-foreground">{c.label}</span>
                <div className="flex items-center gap-2">
                  <span className="font-mono text-[11px] text-fg-muted">{c.detail}</span>
                  <Badge variant={c.ok ? "success" : "warning"}>{c.ok ? "OK" : "Notice"}</Badge>
                </div>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Job Queue Summary</CardTitle>
            <CardDescription>Current database counts by processing status</CardDescription>
          </CardHeader>
          <CardContent className="grid grid-cols-2 gap-3">
            {(["QUEUED", "RUNNING", "COMPLETED", "FAILED"] as const).map((status) => (
              <div key={status} className="rounded-lg border border-border bg-secondary/35 p-4">
                <div className="text-[11px] text-fg-muted">{status}</div>
                <div className="mt-1 font-mono text-2xl font-semibold text-foreground">
                  {h.jobs[status] || 0}
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

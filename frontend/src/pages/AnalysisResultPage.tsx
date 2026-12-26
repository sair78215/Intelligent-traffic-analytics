import React, { useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowLeft,
  Download,
  FileSpreadsheet,
  Film,
  Info,
  Plus,
  ShieldAlert,
} from "lucide-react";
import { VehicleBarChart, VehicleDoughnutChart } from "@/components/charts/VehicleCharts";
import { ErrorState, SkeletonBlock } from "@/components/feedback/StatePanels";
import { Badge, congestionBadgeVariant, severityBadgeVariant, statusBadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { BRANDING } from "@/config/branding";
import { api } from "@/services/api";
import { cn } from "@/utils/cn";
import { formatCurrencyINR, formatDateTime, totalFromDetections } from "@/utils/format";

export function AnalysisResultPage() {
  const { jobId } = useParams<{ jobId: string }>();
  const videoRef = useRef<HTMLVideoElement>(null);
  const [viewMode, setViewMode] = useState<"processed" | "original">("processed");
  const [playbackRate, setPlaybackRate] = useState(1);

  const metaQuery = useQuery({ queryKey: ["meta"], queryFn: api.getMeta });
  const jobQuery = useQuery({
    queryKey: ["job", jobId],
    queryFn: () => api.getJob(jobId!),
    enabled: Boolean(jobId),
    refetchInterval: (q) => {
      const s = q.state.data?.status;
      return s === "QUEUED" || s === "RUNNING" ? 1500 : false;
    },
  });

  if (jobQuery.isLoading) {
    return (
      <div className="space-y-6">
        <SkeletonBlock className="h-14 w-96" />
        <div className="grid gap-6 lg:grid-cols-12">
          <SkeletonBlock className="h-[460px] lg:col-span-8" />
          <SkeletonBlock className="h-[460px] lg:col-span-4" />
        </div>
      </div>
    );
  }

  if (jobQuery.isError || !jobQuery.data) {
    return (
      <ErrorState
        title="Analysis not found"
        message={(jobQuery.error as Error)?.message || "You may not have access to this analysis job."}
        onRetry={() => jobQuery.refetch()}
      />
    );
  }

  const job = jobQuery.data;
  const s = job.summary;
  const totalVehicles = totalFromDetections(s?.total_detections);
  const plateEntries = Object.entries(s?.detected_plates || {});

  const handleSpeedChange = (rate: number) => {
    setPlaybackRate(rate);
    if (videoRef.current) videoRef.current.playbackRate = rate;
  };

  if (job.status !== "COMPLETED" || !s) {
    return (
      <div className="space-y-6">
        <Link to="/history" className="inline-flex items-center gap-1.5 text-xs text-fg-secondary hover:text-foreground">
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to History
        </Link>
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between gap-2">
              <CardTitle>{job.original_filename}</CardTitle>
              <Badge variant={statusBadgeVariant(job.status)}>{job.status}</Badge>
            </div>
            <CardDescription>{job.stage}</CardDescription>
          </CardHeader>
          <CardContent>
            {job.status === "FAILED" ? (
              <p className="text-sm text-critical">{job.error_message || "Analysis failed."}</p>
            ) : (
              <div className="space-y-2">
                <div className="flex justify-between text-xs">
                  <span className="text-fg-secondary">Processing progress</span>
                  <span className="font-mono text-primary">{job.progress}%</span>
                </div>
                <div className="h-2.5 w-full overflow-hidden rounded-full bg-secondary">
                  <div className="h-full bg-primary transition-[width]" style={{ width: `${Math.max(2, job.progress)}%` }} />
                </div>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    );
  }

  const vehicleDist = s.class_breakdown
    ? Object.fromEntries(Object.entries(s.class_breakdown).filter(([, v]) => v > 0))
    : s.total_detections;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <Link to="/history" className="mb-2 inline-flex items-center gap-1.5 text-xs text-fg-secondary hover:text-foreground">
            <ArrowLeft className="h-3.5 w-3.5" />
            Analysis History
          </Link>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-[24px] font-semibold tracking-tight text-foreground">{job.original_filename}</h1>
            <Badge variant={statusBadgeVariant(job.status)}>{job.status}</Badge>
          </div>
          <p className="mt-1 font-mono text-xs text-fg-muted">
            Job {job.job_id.slice(0, 8)} · Completed {formatDateTime(job.completed_at || job.created_at)}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" size="sm" asChild>
            <a href={`/api/v1/jobs/${job.job_id}/report`} download>
              <FileSpreadsheet className="h-3.5 w-3.5" />
              Export CSV
            </a>
          </Button>
          <Button variant="secondary" size="sm" asChild>
            <a href={`/api/v1/jobs/${job.job_id}/video?download=1`} download>
              <Download className="h-3.5 w-3.5" />
              Download Video
            </a>
          </Button>
          <Button size="sm" asChild>
            <Link to="/analysis/new">
              <Plus className="h-3.5 w-3.5" />
              New Analysis
            </Link>
          </Button>
        </div>
      </div>

      {/* SIGNATURE 70/30 WORKSPACE */}
      <div className="grid gap-6 lg:grid-cols-12">
        {/* LEFT — VIDEO INTELLIGENCE PLAYER */}
        <Card className="overflow-hidden lg:col-span-8">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-4 py-3">
            <div className="flex items-center gap-2 text-xs font-medium text-foreground">
              <Film className="h-4 w-4 text-primary" />
              <span>{viewMode === "processed" ? "Annotated AI Video" : "Original Footage"}</span>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <div className="inline-flex rounded-md border border-border bg-secondary/60 p-0.5 text-[11px]">
                <button
                  onClick={() => setViewMode("processed")}
                  className={cn(
                    "rounded px-2.5 py-1 font-medium transition-colors",
                    viewMode === "processed" ? "bg-surface text-foreground shadow-subtle" : "text-fg-secondary"
                  )}
                >
                  Processed
                </button>
                <button
                  onClick={() => setViewMode("original")}
                  className={cn(
                    "rounded px-2.5 py-1 font-medium transition-colors",
                    viewMode === "original" ? "bg-surface text-foreground shadow-subtle" : "text-fg-secondary"
                  )}
                >
                  Original
                </button>
              </div>
              <div className="inline-flex items-center gap-1 rounded-md border border-border bg-secondary/60 p-0.5 text-[11px]">
                {[0.5, 1, 1.5, 2].map((r) => (
                  <button
                    key={r}
                    onClick={() => handleSpeedChange(r)}
                    className={cn(
                      "rounded px-2 py-1 font-mono",
                      playbackRate === r ? "bg-primary text-white" : "text-fg-secondary hover:text-foreground"
                    )}
                  >
                    {r}x
                  </button>
                ))}
              </div>
            </div>
          </div>

          <div className="flex items-center justify-center bg-[#06090F] p-2 sm:p-3">
            <video
              key={viewMode}
              ref={videoRef}
              controls
              playsInline
              src={
                viewMode === "processed"
                  ? `/api/v1/jobs/${job.job_id}/video`
                  : `/api/v1/jobs/${job.job_id}/input-video`
              }
              poster={`/api/v1/jobs/${job.job_id}/thumbnail`}
              onPlay={(e) => {
                e.currentTarget.playbackRate = playbackRate;
              }}
              className="max-h-[520px] w-full rounded-md object-contain"
            />
          </div>

          {!metaQuery.data?.ffmpeg_available && viewMode === "processed" && (
            <div className="flex items-center justify-between gap-3 border-t border-border bg-warning/5 px-4 py-2.5 text-[11px] text-fg-secondary">
              <div className="flex items-center gap-2">
                <Info className="h-3.5 w-3.5 shrink-0 text-warning" />
                <span>
                  Processed video uses <code className="font-mono">mp4v</code> encoding (FFmpeg not installed locally).
                  If your browser cannot play it inline, download the file or switch to Original view.
                </span>
              </div>
              <a
                href={`/api/v1/jobs/${job.job_id}/video?download=1`}
                download
                className="shrink-0 font-medium text-primary hover:underline"
              >
                Download
              </a>
            </div>
          )}
        </Card>

        {/* RIGHT — SUMMARY RAIL */}
        <Card className="lg:col-span-4">
          <CardHeader>
            <CardTitle>Analysis Summary</CardTitle>
            <CardDescription>Verified results for this video job</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-2 gap-3">
              {[
                { label: "Total Vehicles", value: String(totalVehicles), mono: true },
                { label: "Avg Est. Speed", value: s.avg_speed_kmh > 0 ? `${s.avg_speed_kmh} km/h` : "Unavailable", mono: true },
                { label: "Entries (IN)", value: String(s.entries), mono: true },
                { label: "Exits (OUT)", value: String(s.exits), mono: true },
                { label: "Plates Read", value: String(plateEntries.length), mono: true },
                { label: "Alerts", value: String(s.alerts.length), mono: true },
              ].map((m) => (
                <div key={m.label} className="rounded-lg border border-border bg-secondary/35 p-3">
                  <div className="text-[11px] text-fg-muted">{m.label}</div>
                  <div className={cn("mt-1 text-lg font-semibold text-foreground", m.mono && "tabular-nums")}>
                    {m.value}
                  </div>
                </div>
              ))}
            </div>

            <div className="space-y-2.5 border-t border-border pt-4 text-xs">
              <div className="flex items-center justify-between">
                <span className="text-fg-secondary">Congestion Level</span>
                <Badge variant={congestionBadgeVariant(s.congestion_level)}>{s.congestion_level}</Badge>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-fg-secondary">Lighting Condition</span>
                <Badge variant={s.lighting_mode === "NIGHT" ? "ai" : "info"}>{s.lighting_mode}</Badge>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-fg-secondary">Simulated Fines</span>
                <span className="font-mono font-semibold text-foreground">
                  {formatCurrencyINR(s.total_fine_amount)} ({s.fines.length})
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-fg-secondary">Frames Processed</span>
                <span className="font-mono text-foreground">{s.frames_processed}</span>
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* ORGANIZED TABS */}
      <Tabs defaultValue="overview">
        <TabsList>
          <TabsTrigger value="overview">Overview</TabsTrigger>
          <TabsTrigger value="vehicles">Vehicle Analytics</TabsTrigger>
          <TabsTrigger value="alerts">Alerts ({s.alerts.length})</TabsTrigger>
          <TabsTrigger value="plates">Number Plates ({plateEntries.length})</TabsTrigger>
          <TabsTrigger value="violations">Violations ({s.fines.length})</TabsTrigger>
          <TabsTrigger value="technical">Technical Details</TabsTrigger>
        </TabsList>

        <TabsContent value="overview">
          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Vehicle Distribution</CardTitle>
                <CardDescription>Stable class majority counts per unique Track ID</CardDescription>
              </CardHeader>
              <CardContent>
                <VehicleDoughnutChart distribution={vehicleDist} height={240} />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Key Observations</CardTitle>
                <CardDescription>Summary insights derived strictly from this run</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3 text-sm text-fg-secondary">
                <div className="rounded-lg border border-border bg-secondary/35 p-3.5">
                  Detected <b className="text-foreground">{totalVehicles}</b> unique vehicles across{" "}
                  <b className="text-foreground">{s.frames_processed}</b> analyzed frames under{" "}
                  <b className="text-foreground">{s.lighting_mode}</b> lighting conditions.
                </div>
                <div className="rounded-lg border border-border bg-secondary/35 p-3.5">
                  Peak traffic condition was classified as{" "}
                  <Badge variant={congestionBadgeVariant(s.congestion_level)}>{s.congestion_level}</Badge>{" "}
                  with <b className="text-foreground">{s.entries}</b> entries and{" "}
                  <b className="text-foreground">{s.exits}</b> exits crossing the configured gate.
                </div>
                {s.duplicate_events.length > 0 && (
                  <div className="rounded-lg border border-critical/30 bg-critical/10 p-3.5 text-critical">
                    {s.duplicate_events.length} potential duplicate plate event(s) flagged.
                  </div>
                )}
                {plateEntries.length === 0 && (
                  <div className="rounded-lg border border-border bg-secondary/35 p-3.5 text-xs text-fg-muted">
                    No number plates passed regional regex validation in this clip. OCR runs on overspeeding
                    vehicles by default; set a matching plate region or plug in a dedicated plate detector for
                    higher ANPR recall.
                  </div>
                )}
              </CardContent>
            </Card>
          </div>
        </TabsContent>

        <TabsContent value="vehicles">
          <Card>
            <CardHeader>
              <CardTitle>Category Breakdown</CardTitle>
              <CardDescription>Confidence-weighted unique vehicle count per class</CardDescription>
            </CardHeader>
            <CardContent>
              <VehicleBarChart distribution={vehicleDist} height={280} />
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="alerts">
          <Card>
            <CardHeader>
              <CardTitle>Alerts Timeline</CardTitle>
              <CardDescription>Debounced driving behavior, overspeed, and congestion alerts</CardDescription>
            </CardHeader>
            <CardContent>
              {s.alerts.length === 0 ? (
                <p className="py-8 text-center text-xs text-fg-muted">No alerts triggered for this video.</p>
              ) : (
                <div className="space-y-2.5">
                  {s.alerts.map((al, idx) => (
                    <div
                      key={idx}
                      className={cn(
                        "flex flex-col gap-1.5 rounded-lg border border-border border-l-2 bg-secondary/35 p-3.5 sm:flex-row sm:items-center sm:justify-between",
                        al.severity === "CRITICAL"
                          ? "border-l-critical"
                          : al.severity === "INFO"
                          ? "border-l-info"
                          : "border-l-warning"
                      )}
                    >
                      <div className="flex items-start gap-3">
                        <Badge variant={severityBadgeVariant(al.severity)}>{al.type}</Badge>
                        <span className="text-xs text-fg-secondary">{al.message}</span>
                      </div>
                      <span className="font-mono text-[10px] text-fg-muted">{al.severity || "WARNING"}</span>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="plates">
          <Card>
            <CardHeader>
              <CardTitle>Recognized Number Plates</CardTitle>
              <CardDescription>Validated plate strings extracted during this analysis</CardDescription>
            </CardHeader>
            <CardContent>
              {plateEntries.length === 0 ? (
                <p className="py-8 text-center text-xs text-fg-muted">No validated license plates recognized in this video.</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-[13px]">
                    <thead>
                      <tr className="border-b border-border text-[11px] uppercase tracking-wider text-fg-muted">
                        <th className="py-2 pr-4">Track ID</th>
                        <th className="py-2 pr-4">Recognized Plate</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {plateEntries.map(([tid, plate]) => (
                        <tr key={tid}>
                          <td className="py-2.5 pr-4 font-mono text-xs text-fg-secondary">#{tid}</td>
                          <td className="py-2.5 pr-4 font-mono font-semibold text-foreground">{plate}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="violations">
          <Card>
            <CardHeader>
              <CardTitle>Simulated E-Challan Violations</CardTitle>
              <CardDescription>{BRANDING.disclaimer}</CardDescription>
            </CardHeader>
            <CardContent>
              {s.fines.length === 0 ? (
                <div className="flex flex-col items-center py-8 text-center text-xs text-fg-muted">
                  <ShieldAlert className="mb-2 h-6 w-6 opacity-50" />
                  No simulated E-Challans issued for this analysis.
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[600px] text-left text-[13px]">
                    <thead>
                      <tr className="border-b border-border text-[11px] uppercase tracking-wider text-fg-muted">
                        <th className="py-2 pr-4">Track</th>
                        <th className="py-2 pr-4">Vehicle</th>
                        <th className="py-2 pr-4">Plate</th>
                        <th className="py-2 pr-4">Speed / Limit</th>
                        <th className="py-2 pr-4">Simulated Fine</th>
                        <th className="py-2">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {s.fines.map((fn, idx) => (
                        <tr key={idx}>
                          <td className="py-2.5 pr-4 font-mono text-xs">#{fn.track_id}</td>
                          <td className="py-2.5 pr-4">{fn.vehicle_type}</td>
                          <td className="py-2.5 pr-4 font-mono font-semibold">{fn.plate}</td>
                          <td className="py-2.5 pr-4 font-mono text-xs">
                            {fn.speed_kmh} / {fn.speed_limit} km/h
                          </td>
                          <td className="py-2.5 pr-4 font-mono">{formatCurrencyINR(fn.fine_amount)}</td>
                          <td className="py-2.5">
                            <Badge variant={statusBadgeVariant(fn.status)}>{fn.status}</Badge>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="technical">
          <Card>
            <CardHeader>
              <CardTitle>Technical Pipeline Details</CardTitle>
              <CardDescription>Verified runtime specifications for viva and engineering review</CardDescription>
            </CardHeader>
            <CardContent>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 text-xs">
                {[
                  { label: "Detection Model", value: metaQuery.data?.model_name || "YOLOv8s (OpenVINO IR)" },
                  { label: "Multi-Object Tracker", value: metaQuery.data?.tracker_name || "ByteTrack" },
                  { label: "OCR Engine", value: metaQuery.data?.ocr_engine || "EasyOCR (CPU)" },
                  { label: "ANPR Mode", value: (metaQuery.data?.anpr_mode || "v2").toUpperCase() },
                  { label: "Dedicated Plate Detector", value: metaQuery.data?.plate_model_loaded ? "Loaded" : "Fallback crop" },
                  { label: "Frames Processed", value: `${s.frames_processed} (skip=${metaQuery.data?.frame_skip ?? 2})` },
                  { label: "Max Processing Width", value: `${metaQuery.data?.process_width ?? 960} px` },
                  { label: "H.264 FFmpeg Transcode", value: metaQuery.data?.ffmpeg_available ? "Enabled" : "Not installed (mp4v)" },
                  { label: "Duplicate Plate Events", value: String(s.duplicate_events.length) },
                ].map((item) => (
                  <div key={item.label} className="rounded-lg border border-border bg-secondary/35 p-3">
                    <div className="text-fg-muted">{item.label}</div>
                    <div className="mt-1 font-mono font-medium text-foreground">{item.value}</div>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  );
}

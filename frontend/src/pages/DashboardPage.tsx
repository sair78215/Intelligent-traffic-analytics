import React from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  Car,
  FileVideo,
  Gauge,
  Play,
  Plus,
  ShieldAlert,
  Upload,
} from "lucide-react";
import { KpiCard } from "@/components/analytics/KpiCard";
import { TrafficActivityChart, VehicleDoughnutChart } from "@/components/charts/VehicleCharts";
import { ErrorState, PageHeader, SkeletonBlock } from "@/components/feedback/StatePanels";
import { Badge, congestionBadgeVariant, severityBadgeVariant, statusBadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/services/api";
import { formatDateTime, formatNumber, totalFromDetections } from "@/utils/format";

export function DashboardPage() {
  const overviewQuery = useQuery({ queryKey: ["overview"], queryFn: api.getOverview });
  const jobsQuery = useQuery({ queryKey: ["jobs"], queryFn: api.listJobs });
  const logsQuery = useQuery({ queryKey: ["user-logs"], queryFn: api.listLogs });

  if (overviewQuery.isLoading || jobsQuery.isLoading || logsQuery.isLoading) {
    return (
      <div className="space-y-6">
        <SkeletonBlock className="h-12 w-72" />
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {[1, 2, 3, 4].map((i) => (
            <SkeletonBlock key={i} className="h-28" />
          ))}
        </div>
        <div className="grid gap-4 lg:grid-cols-12">
          <SkeletonBlock className="h-80 lg:col-span-8" />
          <SkeletonBlock className="h-80 lg:col-span-4" />
        </div>
      </div>
    );
  }

  if (overviewQuery.isError || jobsQuery.isError) {
    return (
      <ErrorState
        message={(overviewQuery.error as Error)?.message || (jobsQuery.error as Error)?.message}
        onRetry={() => {
          overviewQuery.refetch();
          jobsQuery.refetch();
          logsQuery.refetch();
        }}
      />
    );
  }

  const overview = overviewQuery.data!;
  const jobs = jobsQuery.data!.jobs || [];
  const logs = logsQuery.data?.logs || [];
  const latestCompleted = jobs.find((j) => j.status === "COMPLETED");
  const latestLog = logs[0] || null;

  if (overview.total_analyses === 0 && jobs.length === 0) {
    return (
      <div>
        <PageHeader
          title="Dashboard Overview"
          subtitle="Monitor vehicle activity, review recent analyses and inspect traffic insights."
        />
        <Card className="overflow-hidden border-dashed">
          <div className="grid gap-8 p-8 sm:p-10 lg:grid-cols-2 lg:items-center">
            <div>
              <Badge variant="blue">Operator Workspace</Badge>
              <h2 className="mt-4 text-2xl font-semibold tracking-tight text-foreground sm:text-3xl">
                Start your first traffic analysis
              </h2>
              <p className="mt-3 text-sm leading-relaxed text-fg-secondary">
                Upload a recorded traffic video to detect vehicles, track movement, review
                potential violations and generate structured CSV reports.
              </p>
              <div className="mt-6 flex flex-wrap gap-3">
                <Button size="lg" asChild>
                  <Link to="/analysis/new">
                    <Upload className="h-4 w-4" />
                    Upload Traffic Video
                  </Link>
                </Button>
                <Button size="lg" variant="secondary" asChild>
                  <Link to="/about">How It Works</Link>
                </Button>
              </div>
            </div>
            <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-1">
              {[
                { num: "01", title: "Upload footage", desc: "Drag and drop MP4, AVI, MOV or MKV traffic recordings." },
                { num: "02", title: "Process with AI", desc: "YOLOv8s + ByteTrack detect, classify and track every vehicle." },
                { num: "03", title: "Review insights", desc: "Inspect annotated playback, alerts, plates and CSV exports." },
              ].map((step) => (
                <div
                  key={step.num}
                  className="flex items-start gap-4 rounded-card border border-border bg-secondary/40 p-4"
                >
                  <span className="font-mono text-sm font-semibold text-primary">{step.num}</span>
                  <div>
                    <div className="text-sm font-medium text-foreground">{step.title}</div>
                    <p className="mt-0.5 text-xs text-fg-muted">{step.desc}</p>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </Card>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Dashboard Overview"
        subtitle={`Combined metrics across ${overview.total_analyses} of your completed ${overview.total_analyses === 1 ? "analysis" : "analyses"}.`}
        actions={
          <Button asChild>
            <Link to="/analysis/new">
              <Plus className="h-4 w-4" />
              New Analysis
            </Link>
          </Button>
        }
      />

      {/* SECTION A — KPI CARDS */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="Total Vehicles"
          value={formatNumber(overview.total_vehicles)}
          hint={`${overview.total_entries} IN · ${overview.total_exits} OUT crossings`}
          icon={Car}
          tone="blue"
        />
        <KpiCard
          label="Estimated Avg Speed"
          value={overview.avg_speed_kmh !== null ? overview.avg_speed_kmh.toFixed(1) : "Unavailable"}
          unit={overview.avg_speed_kmh !== null ? "km/h" : undefined}
          hint="Pixel-based estimate unless BEV calibrated"
          icon={Gauge}
          tone="success"
        />
        <KpiCard
          label="Potential Alerts"
          value={formatNumber(overview.total_alerts)}
          hint={`${overview.total_fines_records} simulated E-Challan records`}
          icon={ShieldAlert}
          tone="warning"
        />
        <KpiCard
          label="Videos Analyzed"
          value={formatNumber(overview.total_analyses)}
          hint={`${overview.total_plates} validated plate entries`}
          icon={FileVideo}
          tone="info"
        />
      </div>

      {/* SECTION B — RECENT ANALYSIS PREVIEW & VEHICLE DISTRIBUTION */}
      <div className="grid gap-6 lg:grid-cols-12">
        <Card className="flex flex-col lg:col-span-8">
          <CardHeader className="flex-row items-start justify-between space-y-0">
            <div className="min-w-0">
              <CardTitle>
                {latestCompleted ? "Latest Analysis Preview" : "Latest Recorded Analysis"}
              </CardTitle>
              <CardDescription className="truncate">
                {latestCompleted
                  ? `${latestCompleted.original_filename} · ${formatDateTime(latestCompleted.completed_at || latestCompleted.created_at)}`
                  : latestLog
                  ? `${latestLog.filename} · ${formatDateTime(latestLog.created_at)} (Legacy log #${latestLog.id})`
                  : "Upload a video to inspect annotated computer-vision playback."}
              </CardDescription>
            </div>
            {latestCompleted ? (
              <Button variant="secondary" size="sm" asChild className="shrink-0">
                <Link to={`/analysis/${latestCompleted.job_id}`}>
                  Open Analysis
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </Button>
            ) : (
              <Button size="sm" asChild className="shrink-0">
                <Link to="/analysis/new">
                  <Upload className="h-3.5 w-3.5" />
                  Analyze Video
                </Link>
              </Button>
            )}
          </CardHeader>
          <CardContent className="flex flex-1 flex-col justify-between">
            {latestCompleted ? (
              <div className="overflow-hidden rounded-lg border border-border bg-[#06090F]">
                <video
                  controls
                  preload="metadata"
                  src={`/api/v1/jobs/${latestCompleted.job_id}/video`}
                  poster={`/api/v1/jobs/${latestCompleted.job_id}/thumbnail`}
                  className="mx-auto max-h-[340px] w-full object-contain"
                />
              </div>
            ) : latestLog ? (
              <div className="space-y-4">
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  {[
                    { label: "Cars", val: latestLog.cars },
                    { label: "Two-Wheelers", val: latestLog.motorcycles },
                    { label: "Buses", val: latestLog.buses },
                    { label: "Trucks", val: latestLog.trucks },
                  ].map((item) => (
                    <div key={item.label} className="rounded-lg border border-border bg-secondary/35 p-3.5">
                      <div className="text-[11px] text-fg-muted">{item.label}</div>
                      <div className="mt-1 tabular-nums text-2xl font-semibold text-foreground">{item.val}</div>
                    </div>
                  ))}
                </div>
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-secondary/25 px-4 py-3 text-xs">
                  <div className="flex flex-wrap items-center gap-3">
                    <span className="text-fg-secondary">
                      Avg Speed: <b className="font-mono text-foreground">{latestLog.avg_speed} km/h</b>
                    </span>
                    <span className="text-fg-secondary">
                      Flow: <b className="font-mono text-foreground">{latestLog.entries} IN / {latestLog.exits} OUT</b>
                    </span>
                    <Badge variant={congestionBadgeVariant(latestLog.congestion_level)}>
                      {latestLog.congestion_level}
                    </Badge>
                    <Badge variant={latestLog.lighting_mode === "NIGHT" ? "ai" : "info"}>
                      {latestLog.lighting_mode}
                    </Badge>
                  </div>
                  <span className="text-fg-muted">{latestLog.alerts.length} alert(s)</span>
                </div>
                <div className="flex flex-col gap-2 rounded-lg border border-dashed border-border bg-secondary/20 px-4 py-3.5 sm:flex-row sm:items-center sm:justify-between">
                  <p className="text-xs text-fg-secondary">
                    This summary comes from a pre-v2 run. Upload a video in <b className="text-foreground">New Analysis</b> for interactive annotated playback and isolated CSV/MP4 downloads.
                  </p>
                  <Button variant="secondary" size="sm" asChild className="shrink-0">
                    <Link to="/history">View History</Link>
                  </Button>
                </div>
              </div>
            ) : null}
          </CardContent>
        </Card>

        <Card className="lg:col-span-4">
          <CardHeader>
            <CardTitle>Vehicle Distribution</CardTitle>
            <CardDescription>Combined across your {overview.total_analyses} analyses</CardDescription>
          </CardHeader>
          <CardContent>
            <VehicleDoughnutChart distribution={overview.vehicle_distribution} height={210} />
          </CardContent>
        </Card>
      </div>

      {/* SECTION C — ACTIVITY CHART & RECENT ALERTS */}
      <div className="grid gap-6 lg:grid-cols-12">
        <Card className="lg:col-span-7">
          <CardHeader>
            <CardTitle>Traffic Activity</CardTitle>
            <CardDescription>Vehicles detected and average estimated speed per analysis</CardDescription>
          </CardHeader>
          <CardContent>
            <TrafficActivityChart series={overview.history_series} height={265} />
          </CardContent>
        </Card>

        <Card className="lg:col-span-5">
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <div>
              <CardTitle>Recent Alerts</CardTitle>
              <CardDescription>Latest automated behavior and congestion alerts</CardDescription>
            </div>
            <Link to="/violations" className="text-xs font-medium text-primary hover:underline">
              View all
            </Link>
          </CardHeader>
          <CardContent>
            {overview.recent_alerts.length === 0 ? (
              <div className="flex h-[220px] items-center justify-center text-xs text-fg-muted">
                No alerts recorded yet.
              </div>
            ) : (
              <div className="max-h-[265px] space-y-2.5 overflow-y-auto pr-1">
                {overview.recent_alerts.slice(0, 6).map((alert, i) => (
                  <div
                    key={`${alert.log_id}-${i}`}
                    className="rounded-lg border border-border bg-secondary/40 p-3"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <Badge variant={severityBadgeVariant(alert.severity)}>{alert.type}</Badge>
                      <span className="font-mono text-[10px] text-fg-muted">
                        {formatDateTime(alert.created_at)}
                      </span>
                    </div>
                    <p className="mt-1.5 text-xs text-fg-secondary">{alert.message}</p>
                    <div className="mt-1 truncate text-[11px] text-fg-muted">{alert.filename}</div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* SECTION D — RECENT ANALYSES TABLE */}
      <Card>
        <CardHeader className="flex-row items-center justify-between space-y-0">
          <div>
            <CardTitle>Recent Analyses</CardTitle>
            <CardDescription>Latest uploaded jobs and earlier recorded runs</CardDescription>
          </div>
          <Link to="/history" className="text-xs font-medium text-primary hover:underline">
            View history
          </Link>
        </CardHeader>
        <CardContent>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[680px] text-left text-[13px]">
              <thead>
                <tr className="border-b border-border text-[11px] uppercase tracking-wider text-fg-muted">
                  <th className="py-2.5 pr-4 font-medium">Video</th>
                  <th className="py-2.5 pr-4 font-medium">Date</th>
                  <th className="py-2.5 pr-4 font-medium">Vehicles</th>
                  <th className="py-2.5 pr-4 font-medium">Congestion</th>
                  <th className="py-2.5 pr-4 font-medium">Status</th>
                  <th className="py-2.5 text-right font-medium">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {jobs.slice(0, 4).map((job) => {
                  const count = totalFromDetections(job.summary?.total_detections);
                  return (
                    <tr key={job.job_id} className="hover:bg-secondary/30">
                      <td className="py-3 pr-4">
                        <div className="flex items-center gap-3">
                          <img
                            src={`/api/v1/jobs/${job.job_id}/thumbnail`}
                            alt=""
                            className="h-9 w-14 shrink-0 rounded-md border border-border bg-black object-cover"
                            onError={(e) => {
                              (e.currentTarget as HTMLImageElement).style.display = "none";
                            }}
                          />
                          <span className="max-w-[240px] truncate font-medium text-foreground">
                            {job.original_filename}
                          </span>
                        </div>
                      </td>
                      <td className="py-3 pr-4 font-mono text-xs text-fg-secondary">
                        {formatDateTime(job.created_at)}
                      </td>
                      <td className="py-3 pr-4 tabular-nums text-foreground">
                        {job.status === "COMPLETED" ? count : "—"}
                      </td>
                      <td className="py-3 pr-4">
                        {job.summary?.congestion_level ? (
                          <Badge variant={congestionBadgeVariant(job.summary.congestion_level)}>
                            {job.summary.congestion_level}
                          </Badge>
                        ) : (
                          "—"
                        )}
                      </td>
                      <td className="py-3 pr-4">
                        <Badge variant={statusBadgeVariant(job.status)}>{job.status}</Badge>
                      </td>
                      <td className="py-3 text-right">
                        <Button variant="ghost" size="sm" asChild>
                          <Link to={`/analysis/${job.job_id}`}>
                            <Play className="h-3.5 w-3.5" />
                            Open
                          </Link>
                        </Button>
                      </td>
                    </tr>
                  );
                })}
                {jobs.length === 0 &&
                  logs.slice(0, 5).map((l) => (
                    <tr key={`log-${l.id}`} className="hover:bg-secondary/30">
                      <td className="py-3 pr-4">
                        <div className="flex items-center gap-2">
                          <span className="max-w-[240px] truncate font-medium text-foreground">{l.filename}</span>
                          <Badge variant="neutral">LOG #{l.id}</Badge>
                        </div>
                      </td>
                      <td className="py-3 pr-4 font-mono text-xs text-fg-secondary">
                        {formatDateTime(l.created_at)}
                      </td>
                      <td className="py-3 pr-4 tabular-nums">
                        {l.cars + l.motorcycles + l.buses + l.trucks}
                      </td>
                      <td className="py-3 pr-4">
                        <Badge variant={congestionBadgeVariant(l.congestion_level)}>
                          {l.congestion_level}
                        </Badge>
                      </td>
                      <td className="py-3 pr-4">
                        <Badge variant="neutral">LEGACY</Badge>
                      </td>
                      <td className="py-3 text-right">
                        <Button variant="ghost" size="sm" asChild>
                          <Link to="/history">Details</Link>
                        </Button>
                      </td>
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

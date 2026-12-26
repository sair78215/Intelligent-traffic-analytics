import React, { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  BarChart3,
  Car,
  ChevronDown,
  Film,
  Gauge,
  Play,
  Plus,
  ScanText,
  Search,
  ShieldAlert,
} from "lucide-react";
import { KpiCard } from "@/components/analytics/KpiCard";
import {
  EntryExitChart,
  HorizontalBarChart,
  TrafficActivityChart,
  VehicleBarChart,
  VehicleDoughnutChart,
} from "@/components/charts/VehicleCharts";
import { EmptyState, ErrorState, PageHeader, SkeletonBlock } from "@/components/feedback/StatePanels";
import { Badge, congestionBadgeVariant, severityBadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useAuth } from "@/hooks/useAuth";
import { PlatesPage } from "@/pages/PlatesPage";
import { ViolationsPage } from "@/pages/ViolationsPage";
import { api } from "@/services/api";
import { cn } from "@/utils/cn";
import { formatCurrencyINR, formatDateTime, formatNumber, VEHICLE_COLORS } from "@/utils/format";

export function TrafficAnalyticsPage() {
  const { user } = useAuth();
  const [selectedVideo, setSelectedVideo] = useState<string>("ALL");
  const [alertSearch, setAlertSearch] = useState("");
  const [alertTypeFilter, setAlertTypeFilter] = useState("ALL");

  const query = useQuery({ queryKey: ["overview"], queryFn: api.getOverview });
  const logsQuery = useQuery({ queryKey: ["user-logs"], queryFn: api.listLogs });
  const jobsQuery = useQuery({ queryKey: ["jobs"], queryFn: api.listJobs });
  const finesQuery = useQuery({ queryKey: ["fines"], queryFn: api.listFines });
  const metaQuery = useQuery({ queryKey: ["meta"], queryFn: api.getMeta });

  const logs = logsQuery.data?.logs || [];
  const jobs = jobsQuery.data?.jobs || [];
  const allFines = finesQuery.data?.fines || [];

  // Selected individual stored video log (or null when viewing Combined)
  const activeLog = useMemo(() => {
    if (selectedVideo === "ALL") return null;
    return logs.find((l) => String(l.id) === selectedVideo) || null;
  }, [logs, selectedVideo]);

  // Match corresponding playable job when one exists for the selected video log
  const matchedJob = useMemo(() => {
    if (!activeLog) return null;
    return (
      jobs.find(
        (j) =>
          j.status === "COMPLETED" &&
          j.original_filename === activeLog.filename &&
          (j.completed_at || j.created_at || "").slice(0, 16) === (activeLog.created_at || "").slice(0, 16)
      ) ||
      jobs.find((j) => j.status === "COMPLETED" && j.original_filename === activeLog.filename) ||
      null
    );
  }, [activeLog, jobs]);

  // Compute scoped analytics view: either ONE specific video or ALL combined
  const scoped = useMemo(() => {
    const ov = query.data;
    if (!activeLog && ov) {
      return {
        totalAnalyses: ov.total_analyses,
        totalVehicles: ov.total_vehicles,
        avgSpeed: ov.avg_speed_kmh,
        totalEntries: ov.total_entries,
        totalExits: ov.total_exits,
        totalPlates: ov.total_plates,
        totalFinesRecords: ov.total_fines_records,
        totalFineAmount: ov.total_fine_amount,
        vehicleDistribution: ov.vehicle_distribution,
        congestionDistribution: ov.congestion_distribution,
        alertCategories: ov.alert_categories,
        historySeries: ov.history_series,
      };
    }

    if (activeLog) {
      const dist = {
        Car: activeLog.cars || 0,
        Motorcycle: activeLog.motorcycles || 0,
        Bus: activeLog.buses || 0,
        Truck: activeLog.trucks || 0,
      };
      const totalVeh = dist.Car + dist.Motorcycle + dist.Bus + dist.Truck;
      const alertCats: Record<string, number> = {};
      for (const al of activeLog.alerts || []) {
        const k = al.type || "ALERT";
        alertCats[k] = (alertCats[k] || 0) + 1;
      }
      const cong = (activeLog.congestion_level || "LOW").toUpperCase();
      const matchingFines = allFines.filter(
        (f) =>
          f.filename === activeLog.filename &&
          (!f.created_at || f.created_at.slice(0, 16) === activeLog.created_at.slice(0, 16))
      );
      return {
        totalAnalyses: 1,
        totalVehicles: totalVeh,
        avgSpeed: activeLog.avg_speed ?? null,
        totalEntries: activeLog.entries || 0,
        totalExits: activeLog.exits || 0,
        totalPlates: Object.keys(activeLog.plates || {}).length,
        totalFinesRecords: matchingFines.length,
        totalFineAmount: activeLog.total_fines || 0,
        vehicleDistribution: dist,
        congestionDistribution: { [cong]: 1 },
        alertCategories: alertCats,
        historySeries: [
          {
            label: (activeLog.created_at || "").slice(0, 16),
            filename: activeLog.filename,
            vehicles: totalVeh,
            avg_speed: activeLog.avg_speed || 0,
            entries: activeLog.entries || 0,
            exits: activeLog.exits || 0,
            alerts: (activeLog.alerts || []).length,
          },
        ],
      };
    }

    return null;
  }, [activeLog, query.data, allFines]);

  // Flatten alerts for the active selection (individual video OR all videos)
  const scopedAlerts = useMemo(() => {
    const sourceLogs = activeLog ? [activeLog] : logs;
    const list: Array<{
      key: string;
      type: string;
      severity: string;
      message: string;
      filename: string;
      username: string;
      created_at: string;
    }> = [];
    for (const l of sourceLogs) {
      (l.alerts || []).forEach((al, idx) => {
        list.push({
          key: `${l.id}-${idx}`,
          type: al.type || "ALERT",
          severity: al.severity || "WARNING",
          message: al.message || "",
          filename: l.filename,
          username: l.username,
          created_at: l.created_at,
        });
      });
    }
    return list;
  }, [activeLog, logs]);

  const alertTypes = useMemo(
    () => Array.from(new Set(scopedAlerts.map((a) => a.type))).sort(),
    [scopedAlerts]
  );

  const filteredAlerts = useMemo(() => {
    const q = alertSearch.trim().toLowerCase();
    return scopedAlerts.filter((a) => {
      if (alertTypeFilter !== "ALL" && a.type !== alertTypeFilter) return false;
      if (!q) return true;
      return (
        a.message.toLowerCase().includes(q) ||
        a.type.toLowerCase().includes(q) ||
        a.filename.toLowerCase().includes(q)
      );
    });
  }, [scopedAlerts, alertSearch, alertTypeFilter]);

  if (query.isLoading || logsQuery.isLoading) {
    return (
      <div className="space-y-6">
        <SkeletonBlock className="h-12 w-72" />
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {[1, 2, 3, 4].map((i) => (
            <SkeletonBlock key={i} className="h-28" />
          ))}
        </div>
        <div className="grid gap-6 lg:grid-cols-2">
          <SkeletonBlock className="h-72" />
          <SkeletonBlock className="h-72" />
        </div>
      </div>
    );
  }

  if (query.isError || !scoped) {
    return <ErrorState message={(query.error as Error)?.message} onRetry={() => query.refetch()} />;
  }

  const classEntries = Object.entries(scoped.vehicleDistribution).sort((a, b) => b[1] - a[1]);
  const topClass = classEntries.length > 0 && classEntries[0][1] > 0 ? classEntries[0] : null;
  const scopeLabel = activeLog
    ? `Video #${activeLog.id}`
    : user?.role === "admin"
    ? `Organization-wide · ${scoped.totalAnalyses} ${scoped.totalAnalyses === 1 ? "video" : "videos"}`
    : `Your account · ${scoped.totalAnalyses} ${scoped.totalAnalyses === 1 ? "video" : "videos"}`;

  const handleVideoChange = (val: string) => {
    setSelectedVideo(val);
    setAlertSearch("");
    setAlertTypeFilter("ALL");
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Traffic Analytics"
        subtitle="View combined analytics or switch to any individual stored video for dedicated insights."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="blue">{scopeLabel}</Badge>
            <Button size="sm" asChild>
              <Link to="/analysis/new">
                <Plus className="h-3.5 w-3.5" />
                New Analysis
              </Link>
            </Button>
          </div>
        }
      />

      {/* Per-Video Selector Bar */}
      {logs.length > 0 && (
        <Card>
          <CardContent className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex flex-1 flex-col gap-2 sm:flex-row sm:items-center sm:gap-3 min-w-0">
              <div className="flex items-center gap-2 text-xs font-semibold text-foreground shrink-0">
                <Film className="h-4 w-4 text-primary" />
                <span>Select Video</span>
              </div>
              <div className="relative flex-1 max-w-xl">
                <select
                  value={selectedVideo}
                  onChange={(e) => handleVideoChange(e.target.value)}
                  aria-label="Select video for separate analytics"
                  className="h-10 w-full appearance-none rounded-control border border-border bg-background pl-3.5 pr-9 text-xs font-medium text-foreground"
                >
                  <option value="ALL">
                    All Videos Combined ({logs.length} stored {logs.length === 1 ? "video" : "videos"})
                  </option>
                  {logs.map((l) => {
                    const tot = (l.cars || 0) + (l.motorcycles || 0) + (l.buses || 0) + (l.trucks || 0);
                    return (
                      <option key={l.id} value={String(l.id)}>
                        #{l.id} · {l.filename} ({tot} vehicles · {l.congestion_level} · {formatDateTime(l.created_at)})
                      </option>
                    );
                  })}
                </select>
                <ChevronDown className="pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-muted" />
              </div>
            </div>

            {activeLog && (
              <div className="flex flex-wrap items-center gap-2 shrink-0">
                <Badge variant={congestionBadgeVariant(activeLog.congestion_level)}>
                  {activeLog.congestion_level}
                </Badge>
                <Badge variant={activeLog.lighting_mode === "NIGHT" ? "ai" : "info"}>
                  {activeLog.lighting_mode}
                </Badge>
                {matchedJob && (
                  <Button variant="secondary" size="sm" asChild>
                    <Link to={`/analysis/${matchedJob.job_id}`}>
                      <Play className="h-3.5 w-3.5" />
                      Open Video
                    </Link>
                  </Button>
                )}
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* Top KPI Row */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="Total Vehicles"
          value={formatNumber(scoped.totalVehicles)}
          hint={`${scoped.totalEntries} IN · ${scoped.totalExits} OUT crossings`}
          icon={Car}
          tone="blue"
        />
        <KpiCard
          label="Estimated Avg Speed"
          value={scoped.avgSpeed !== null ? scoped.avgSpeed.toFixed(1) : "—"}
          unit={scoped.avgSpeed !== null ? "km/h" : undefined}
          hint={activeLog ? `Video #${activeLog.id} estimate` : "Pixel-based unless BEV calibrated"}
          icon={Gauge}
          tone="success"
        />
        <KpiCard
          label="Alerts"
          value={formatNumber(scopedAlerts.length)}
          hint={`${scoped.totalFinesRecords} simulated E-Challans (${formatCurrencyINR(scoped.totalFineAmount)})`}
          icon={ShieldAlert}
          tone="warning"
        />
        <KpiCard
          label="Number Plates"
          value={formatNumber(scoped.totalPlates)}
          hint={activeLog ? activeLog.filename : `Across ${scoped.totalAnalyses} completed run(s)`}
          icon={ScanText}
          tone="info"
        />
      </div>

      {/* Exact 6-Tab Structure */}
      <Tabs defaultValue="overview">
        <TabsList>
          <TabsTrigger value="overview">Overview</TabsTrigger>
          <TabsTrigger value="vehicles">Vehicle Analytics</TabsTrigger>
          <TabsTrigger value="alerts">Alerts ({scopedAlerts.length})</TabsTrigger>
          <TabsTrigger value="plates">Number Plates ({scoped.totalPlates})</TabsTrigger>
          <TabsTrigger value="violations">Violations ({scoped.totalFinesRecords})</TabsTrigger>
          <TabsTrigger value="technical">Technical Details</TabsTrigger>
        </TabsList>

        {/* OVERVIEW */}
        <TabsContent value="overview" className="space-y-6">
          {logs.length === 0 ? (
            <EmptyState
              icon={BarChart3}
              title="No analytics data yet"
              description="Upload a traffic video to store its analytics separately and compare vehicles, alerts, speed and congestion."
              action={
                <Button asChild>
                  <Link to="/analysis/new">Upload Traffic Video</Link>
                </Button>
              }
            />
          ) : (
            <>
              <div className="grid gap-6 lg:grid-cols-12">
                <Card className="lg:col-span-5">
                  <CardHeader>
                    <CardTitle>Vehicle Distribution</CardTitle>
                    <CardDescription>
                      {activeLog ? `${activeLog.filename}` : "Share of each vehicle category across all videos"}
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    <VehicleDoughnutChart distribution={scoped.vehicleDistribution} height={240} />
                  </CardContent>
                </Card>

                <Card className="lg:col-span-7">
                  <CardHeader>
                    <CardTitle>Vehicle Category Comparison</CardTitle>
                    <CardDescription>
                      {activeLog ? `Counts stored for Video #${activeLog.id}` : "Total unique detections per class"}
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    <VehicleBarChart distribution={scoped.vehicleDistribution} height={290} />
                  </CardContent>
                </Card>
              </div>

              {/* Stored Videos Quick Cards (when viewing Combined) */}
              {!activeLog && logs.length > 0 && (
                <Card>
                  <CardHeader>
                    <CardTitle>Stored Videos ({logs.length})</CardTitle>
                    <CardDescription>
                      Click any video to open its separate analytics, alerts and vehicle IDs
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
                    {logs.map((l) => {
                      const tot = (l.cars || 0) + (l.motorcycles || 0) + (l.buses || 0) + (l.trucks || 0);
                      return (
                        <button
                          key={l.id}
                          onClick={() => handleVideoChange(String(l.id))}
                          className="rounded-lg border border-border bg-secondary/30 p-4 text-left transition-colors hover:border-primary/50 hover:bg-secondary/50"
                        >
                          <div className="flex items-start justify-between gap-2">
                            <div className="min-w-0">
                              <div className="truncate text-sm font-medium text-foreground">{l.filename}</div>
                              <div className="mt-0.5 font-mono text-[10px] text-fg-muted">
                                Video #{l.id} · {l.username} · {formatDateTime(l.created_at)}
                              </div>
                            </div>
                            <Badge variant={congestionBadgeVariant(l.congestion_level)}>
                              {l.congestion_level}
                            </Badge>
                          </div>
                          <div className="mt-3 grid grid-cols-3 gap-2 text-xs">
                            <div>
                              <div className="text-[10px] text-fg-muted">Vehicles</div>
                              <div className="tabular-nums font-semibold text-foreground">{tot}</div>
                            </div>
                            <div>
                              <div className="text-[10px] text-fg-muted">Avg Speed</div>
                              <div className="font-mono font-semibold text-foreground">{l.avg_speed} km/h</div>
                            </div>
                            <div>
                              <div className="text-[10px] text-fg-muted">Alerts</div>
                              <div className="tabular-nums font-semibold text-warning">{(l.alerts || []).length}</div>
                            </div>
                          </div>
                        </button>
                      );
                    })}
                  </CardContent>
                </Card>
              )}

              <Card>
                <CardHeader>
                  <CardTitle>Key Observations</CardTitle>
                  <CardDescription>
                    {activeLog
                      ? `Stored findings for ${activeLog.filename} (Video #${activeLog.id})`
                      : `Verified findings calculated from ${scoped.totalAnalyses} analysis run(s)`}
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-3 text-sm text-fg-secondary">
                  <div className="rounded-lg border border-border bg-secondary/35 p-3.5">
                    Detected <b className="text-foreground">{formatNumber(scoped.totalVehicles)}</b> unique vehicles
                    {activeLog ? ` in ${activeLog.filename}` : ` across ${scoped.totalAnalyses} completed video(s)`}
                    {topClass
                      ? `, led by ${topClass[0]}s (${topClass[1]} detections, ${((topClass[1] / Math.max(1, scoped.totalVehicles)) * 100).toFixed(1)}%).`
                      : "."}
                  </div>
                  <div className="rounded-lg border border-border bg-secondary/35 p-3.5">
                    Recorded <b className="text-foreground">{scopedAlerts.length}</b> alert(s),{" "}
                    <b className="text-foreground">{scoped.totalEntries}</b> gate entries (IN), and{" "}
                    <b className="text-foreground">{scoped.totalExits}</b> exits (OUT).
                    {activeLog && (
                      <>
                        {" "}Lighting mode: <b className="text-foreground">{activeLog.lighting_mode}</b>.
                      </>
                    )}
                  </div>
                  {scoped.totalPlates === 0 && (
                    <div className="rounded-lg border border-border bg-secondary/35 p-3.5 text-xs text-fg-muted">
                      No validated license plates were matched for this selection.
                    </div>
                  )}
                </CardContent>
              </Card>
            </>
          )}
        </TabsContent>

        {/* VEHICLE ANALYTICS */}
        <TabsContent value="vehicles" className="space-y-6">
          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Historical Analysis Activity</CardTitle>
                <CardDescription>
                  {activeLog ? `Activity snapshot for Video #${activeLog.id}` : "Vehicles detected and average speed per run"}
                </CardDescription>
              </CardHeader>
              <CardContent>
                <TrafficActivityChart series={scoped.historySeries} height={270} />
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Entry &amp; Exit Comparison</CardTitle>
                <CardDescription>Directed gate crossings recorded</CardDescription>
              </CardHeader>
              <CardContent>
                <EntryExitChart series={scoped.historySeries} height={270} />
              </CardContent>
            </Card>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Alert &amp; Violation Categories</CardTitle>
                <CardDescription>Frequency of triggered alerts</CardDescription>
              </CardHeader>
              <CardContent>
                <HorizontalBarChart dataMap={scoped.alertCategories} color="#F59E0B" height={250} />
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Congestion Distribution</CardTitle>
                <CardDescription>LOW, MODERATE, or HIGH congestion classification</CardDescription>
              </CardHeader>
              <CardContent>
                <HorizontalBarChart dataMap={scoped.congestionDistribution} color="#3B82F6" height={250} />
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader>
              <CardTitle>Vehicle Class Breakdown</CardTitle>
              <CardDescription>
                {activeLog ? `Counts stored for ${activeLog.filename}` : "Exact unique counts and share percentages"}
              </CardDescription>
            </CardHeader>
            <CardContent>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-[13px]">
                  <thead>
                    <tr className="border-b border-border text-[11px] uppercase tracking-wider text-fg-muted">
                      <th className="py-2 pr-4">Category</th>
                      <th className="py-2 pr-4 text-right">Count</th>
                      <th className="py-2 text-right">Share</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {classEntries.map(([name, val]) => (
                      <tr key={name}>
                        <td className="py-2.5 pr-4">
                          <div className="flex items-center gap-2">
                            <span
                              className="h-2.5 w-2.5 rounded-full"
                              style={{ backgroundColor: VEHICLE_COLORS[name] || "#60A5FA" }}
                            />
                            <span>{name}</span>
                          </div>
                        </td>
                        <td className="py-2.5 pr-4 text-right tabular-nums font-medium">{val}</td>
                        <td className="py-2.5 text-right font-mono text-xs text-fg-secondary">
                          {scoped.totalVehicles > 0 ? ((val / scoped.totalVehicles) * 100).toFixed(1) : "0.0"}%
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>
        </TabsContent>

        {/* ALERTS (ALL WITH VEHICLE IDs) */}
        <TabsContent value="alerts">
          <Card>
            <CardHeader>
              <CardTitle>Alerts Timeline</CardTitle>
              <CardDescription>
                {activeLog
                  ? `All alerts with Vehicle IDs for ${activeLog.filename}`
                  : "All debounced driving behavior, overspeed and congestion alerts with Vehicle IDs"}
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {scopedAlerts.length > 0 && (
                <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                  <div className="relative w-full sm:max-w-xs">
                    <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-muted" />
                    <Input
                      value={alertSearch}
                      onChange={(e) => setAlertSearch(e.target.value)}
                      placeholder="Search Vehicle ID, type or video..."
                      className="h-9 pl-9 text-xs"
                    />
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {["ALL", ...alertTypes].map((t) => (
                      <button
                        key={t}
                        onClick={() => setAlertTypeFilter(t)}
                        className={cn(
                          "rounded-md border px-2.5 py-1 text-[11px] font-medium transition-colors",
                          alertTypeFilter === t
                            ? "border-primary/40 bg-primary/15 text-primary"
                            : "border-border bg-secondary/40 text-fg-secondary hover:text-foreground"
                        )}
                      >
                        {t}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {filteredAlerts.length === 0 ? (
                <p className="py-8 text-center text-xs text-fg-muted">
                  {scopedAlerts.length === 0
                    ? "No alerts recorded for this selection."
                    : "No alerts match your current search or filter."}
                </p>
              ) : (
                <div className="space-y-2.5">
                  {filteredAlerts.map((al) => (
                    <div
                      key={al.key}
                      className={cn(
                        "flex flex-col gap-1.5 rounded-lg border border-border border-l-2 bg-secondary/35 p-3.5 sm:flex-row sm:items-center sm:justify-between",
                        al.severity === "CRITICAL"
                          ? "border-l-critical"
                          : al.severity === "INFO"
                          ? "border-l-info"
                          : "border-l-warning"
                      )}
                    >
                      <div className="flex flex-wrap items-center gap-2.5">
                        <Badge variant={severityBadgeVariant(al.severity)}>{al.type}</Badge>
                        <span className="text-xs text-fg-secondary">{al.message}</span>
                      </div>
                      <div className="flex shrink-0 items-center gap-2 font-mono text-[10px] text-fg-muted">
                        <span className="max-w-[160px] truncate">{al.filename}</span>
                        <span>·</span>
                        <span>{formatDateTime(al.created_at)}</span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        {/* NUMBER PLATES */}
        <TabsContent value="plates">
          <PlatesPage embedded filterLogId={activeLog?.id} />
        </TabsContent>

        {/* VIOLATIONS */}
        <TabsContent value="violations">
          <ViolationsPage
            embedded
            filterFilename={activeLog?.filename}
            filterCreatedAt={activeLog?.created_at}
          />
        </TabsContent>

        {/* TECHNICAL DETAILS */}
        <TabsContent value="technical">
          <Card>
            <CardHeader>
              <CardTitle>Technical Pipeline Details</CardTitle>
              <CardDescription>
                {activeLog
                  ? `Stored run metadata for Video #${activeLog.id} & backend specifications`
                  : "Verified runtime specifications queried from the FastAPI backend"}
              </CardDescription>
            </CardHeader>
            <CardContent>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 text-xs">
                {[
                  ...(activeLog
                    ? [
                        { label: "Video File", value: activeLog.filename },
                        { label: "Analyzed By", value: activeLog.username },
                        { label: "Recorded At", value: formatDateTime(activeLog.created_at) },
                        { label: "Lighting Mode", value: activeLog.lighting_mode },
                        { label: "Congestion Level", value: activeLog.congestion_level },
                        { label: "Duplicate Plate Events", value: String(activeLog.duplicate_count || 0) },
                      ]
                    : []),
                  { label: "Detection Model", value: metaQuery.data?.model_name || "YOLOv8s (OpenVINO IR)" },
                  { label: "Multi-Object Tracker", value: metaQuery.data?.tracker_name || "ByteTrack" },
                  { label: "OCR Engine", value: metaQuery.data?.ocr_engine || "EasyOCR (CPU)" },
                  { label: "ANPR Mode", value: (metaQuery.data?.anpr_mode || "v2").toUpperCase() },
                  { label: "Dedicated Plate Detector", value: metaQuery.data?.plate_model_loaded ? "Loaded" : "Fallback crop" },
                  { label: "Frame Skip", value: `Every ${metaQuery.data?.frame_skip ?? 2} frames` },
                  { label: "Max Processing Width", value: `${metaQuery.data?.process_width ?? 960} px` },
                  { label: "H.264 FFmpeg Transcode", value: metaQuery.data?.ffmpeg_available ? "Enabled" : "Not installed (mp4v)" },
                ].map((item) => (
                  <div key={item.label} className="rounded-lg border border-border bg-secondary/35 p-3">
                    <div className="text-fg-muted">{item.label}</div>
                    <div className="mt-1 truncate font-mono font-medium text-foreground">{item.value}</div>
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

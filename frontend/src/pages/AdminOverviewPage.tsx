import React from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  Car,
  ClipboardCheck,
  FileVideo,
  Plus,
  ShieldAlert,
  UserPlus,
  Users,
} from "lucide-react";
import { KpiCard } from "@/components/analytics/KpiCard";
import { TrafficActivityChart, VehicleDoughnutChart } from "@/components/charts/VehicleCharts";
import { ErrorState, PageHeader, SkeletonBlock } from "@/components/feedback/StatePanels";
import { Badge, statusBadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/services/api";
import { formatDateTime, formatNumber } from "@/utils/format";

export function AdminOverviewPage() {
  const overviewQuery = useQuery({ queryKey: ["overview"], queryFn: api.getOverview });
  const logsQuery = useQuery({ queryKey: ["admin-logs"], queryFn: api.adminListLogs });
  const usersQuery = useQuery({ queryKey: ["admin-users"], queryFn: api.adminListUsers });

  if (overviewQuery.isLoading || logsQuery.isLoading || usersQuery.isLoading) {
    return (
      <div className="space-y-6">
        <SkeletonBlock className="h-12 w-72" />
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
          {[1, 2, 3, 4, 5].map((i) => (
            <SkeletonBlock key={i} className="h-28" />
          ))}
        </div>
        <SkeletonBlock className="h-80" />
      </div>
    );
  }

  if (overviewQuery.isError) {
    return <ErrorState message={(overviewQuery.error as Error)?.message} onRetry={() => overviewQuery.refetch()} />;
  }

  const ov = overviewQuery.data!;
  const recentLogs = (logsQuery.data?.logs || []).slice(0, 6);
  const users = usersQuery.data?.users || [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Admin Overview"
        subtitle="Organization-wide traffic analytics, operator activity and violation review queue."
        actions={
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" asChild>
              <Link to="/admin/users">
                <UserPlus className="h-4 w-4" />
                Manage Users
              </Link>
            </Button>
            <Button asChild>
              <Link to="/analysis/new">
                <Plus className="h-4 w-4" />
                New Analysis
              </Link>
            </Button>
          </div>
        }
      />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="Total Analyses"
          value={formatNumber(ov.total_analyses)}
          hint={`${ov.active_operators ?? 0} active operator(s) · ${users.length} total`}
          icon={FileVideo}
          tone="blue"
        />
        <KpiCard
          label="Vehicles Analyzed"
          value={formatNumber(ov.total_vehicles)}
          hint={`${ov.avg_speed_kmh !== null ? `${ov.avg_speed_kmh.toFixed(1)} km/h avg` : "All completed runs"}`}
          icon={Car}
          tone="success"
        />
        <KpiCard
          label="Potential Alerts"
          value={formatNumber(ov.total_alerts)}
          hint={`${ov.total_fines_records} simulated violation(s)`}
          icon={ShieldAlert}
          tone="warning"
        />
        <KpiCard
          label="Pending Reviews"
          value={formatNumber(ov.pending_reviews)}
          hint={`${ov.failed_jobs} failed job(s)`}
          icon={ClipboardCheck}
          tone={ov.pending_reviews > 0 ? "critical" : "info"}
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-12">
        <Card className="lg:col-span-8">
          <CardHeader>
            <CardTitle>Historical Analysis Activity</CardTitle>
            <CardDescription>Volume and estimated average speed across all operators</CardDescription>
          </CardHeader>
          <CardContent>
            <TrafficActivityChart series={ov.history_series} height={270} />
          </CardContent>
        </Card>

        <Card className="lg:col-span-4">
          <CardHeader>
            <CardTitle>Vehicle Distribution</CardTitle>
            <CardDescription>Organization-wide class breakdown</CardDescription>
          </CardHeader>
          <CardContent>
            <VehicleDoughnutChart distribution={ov.vehicle_distribution} height={220} />
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-6 lg:grid-cols-12">
        <Card className="lg:col-span-8">
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <div>
              <CardTitle>Recent Detection Logs</CardTitle>
              <CardDescription>Latest analyses submitted across all accounts</CardDescription>
            </div>
            <Link to="/admin/logs" className="text-xs font-medium text-primary hover:underline">
              View all logs
            </Link>
          </CardHeader>
          <CardContent>
            {recentLogs.length === 0 ? (
              <p className="py-8 text-center text-xs text-fg-muted">No detection logs recorded yet.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[600px] text-left text-[13px]">
                  <thead>
                    <tr className="border-b border-border text-[11px] uppercase tracking-wider text-fg-muted">
                      <th className="py-2 pr-3">Operator</th>
                      <th className="py-2 pr-3">File</th>
                      <th className="py-2 pr-3">Vehicles</th>
                      <th className="py-2 pr-3">Congestion</th>
                      <th className="py-2">Date</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {recentLogs.map((l) => (
                      <tr key={l.id}>
                        <td className="py-2.5 pr-3 font-medium">{l.username}</td>
                        <td className="py-2.5 pr-3 max-w-[220px] truncate text-fg-secondary">{l.filename}</td>
                        <td className="py-2.5 pr-3 tabular-nums">
                          {l.cars + l.motorcycles + l.buses + l.trucks}
                        </td>
                        <td className="py-2.5 pr-3">
                          <Badge variant={l.congestion_level === "HIGH" ? "critical" : l.congestion_level === "MODERATE" ? "warning" : "success"}>
                            {l.congestion_level}
                          </Badge>
                        </td>
                        <td className="py-2.5 font-mono text-xs text-fg-muted">{formatDateTime(l.created_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>

        <Card className="lg:col-span-4">
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <div>
              <CardTitle>Accounts</CardTitle>
              <CardDescription>Registered operators &amp; admins</CardDescription>
            </div>
            <Link to="/admin/health" className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline">
              <Activity className="h-3.5 w-3.5" />
              Health
            </Link>
          </CardHeader>
          <CardContent className="space-y-2.5">
            {users.slice(0, 6).map((u) => (
              <div
                key={u.id}
                className="flex items-center justify-between rounded-lg border border-border bg-secondary/35 px-3 py-2.5 text-xs"
              >
                <div>
                  <div className="font-medium text-foreground">{u.username}</div>
                  <div className="text-[11px] text-fg-muted">{u.total_runs} analyses</div>
                </div>
                <div className="flex items-center gap-1.5">
                  <Badge variant={u.role === "admin" ? "ai" : "blue"}>{u.role}</Badge>
                  <Badge variant={statusBadgeVariant(u.is_active ? "ACTIVE" : "INACTIVE")}>
                    {u.is_active ? "Active" : "Inactive"}
                  </Badge>
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

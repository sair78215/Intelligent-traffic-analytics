import React, { useMemo } from "react";
import type * as echarts from "echarts";
import { EChartBox } from "@/components/charts/EChartBox";
import { VEHICLE_COLORS } from "@/utils/format";
import { useTheme } from "@/hooks/useTheme";

export function VehicleDoughnutChart({
  distribution,
  height = 220,
}: {
  distribution: Record<string, number>;
  height?: number;
}) {
  const { resolvedTheme } = useTheme();
  const isDark = resolvedTheme === "dark";

  const entries = useMemo(
    () => Object.entries(distribution).filter(([, value]) => value > 0),
    [distribution]
  );
  const total = useMemo(() => entries.reduce((sum, [, v]) => sum + v, 0), [entries]);

  const option = useMemo<echarts.EChartsOption>(() => {
    const data = entries.map(([name, value]) => ({
      name,
      value,
      itemStyle: { color: VEHICLE_COLORS[name] || "#60A5FA" },
    }));

    return {
      tooltip: {
        trigger: "item",
        backgroundColor: isDark ? "#1B2231" : "#FFFFFF",
        borderColor: isDark ? "#293345" : "#E2E8F0",
        textStyle: { color: isDark ? "#F1F5F9" : "#0F172A", fontSize: 12 },
        formatter: "{b}: <b>{c}</b> ({d}%)",
      },
      title: {
        text: String(total),
        subtext: "vehicles",
        left: "center",
        top: "38%",
        itemGap: 2,
        textStyle: {
          color: isDark ? "#F1F5F9" : "#0F172A",
          fontSize: 24,
          fontWeight: 600,
          fontFamily: "Inter, sans-serif",
        },
        subtextStyle: {
          color: isDark ? "#8996AC" : "#64748B",
          fontSize: 11,
          fontFamily: "Inter, sans-serif",
        },
      },
      series: [
        {
          name: "Vehicles",
          type: "pie",
          radius: ["62%", "84%"],
          center: ["50%", "50%"],
          avoidLabelOverlap: true,
          itemStyle: {
            borderRadius: 4,
            borderColor: isDark ? "#151B28" : "#FFFFFF",
            borderWidth: 2,
          },
          label: { show: false },
          emphasis: { scale: true, scaleSize: 4 },
          data,
        },
      ],
    };
  }, [entries, total, isDark]);

  if (total === 0) {
    return (
      <div className="flex h-[200px] items-center justify-center text-xs text-fg-muted">
        No vehicle distribution data yet.
      </div>
    );
  }

  return (
    <div>
      <EChartBox option={option} height={height} />
      <div className="mt-3 grid grid-cols-2 gap-2">
        {entries.map(([name, value]) => {
          const pct = total > 0 ? ((value / total) * 100).toFixed(1) : "0.0";
          return (
            <div
              key={name}
              className="flex items-center justify-between gap-2 rounded-lg bg-secondary/50 px-2.5 py-1.5 text-xs"
            >
              <div className="flex min-w-0 items-center gap-2">
                <span
                  className="h-2.5 w-2.5 shrink-0 rounded-full"
                  style={{ backgroundColor: VEHICLE_COLORS[name] || "#60A5FA" }}
                />
                <span className="truncate text-fg-secondary">{name}</span>
              </div>
              <span className="shrink-0 tabular-nums font-medium text-foreground">
                {value} <span className="text-fg-muted">({pct}%)</span>
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function VehicleBarChart({
  distribution,
  height = 280,
}: {
  distribution: Record<string, number>;
  height?: number;
}) {
  const { resolvedTheme } = useTheme();
  const isDark = resolvedTheme === "dark";

  const option = useMemo<echarts.EChartsOption>(() => {
    const names = Object.keys(distribution);
    const values = names.map((n) => ({
      value: distribution[n] || 0,
      itemStyle: { color: VEHICLE_COLORS[n] || "#3B82F6", borderRadius: [6, 6, 0, 0] },
    }));
    return {
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        backgroundColor: isDark ? "#1B2231" : "#FFFFFF",
        borderColor: isDark ? "#293345" : "#E2E8F0",
        textStyle: { color: isDark ? "#F1F5F9" : "#0F172A", fontSize: 12 },
      },
      grid: { left: 16, right: 16, top: 40, bottom: 16, containLabel: true },
      xAxis: {
        type: "category",
        data: names,
        axisLine: { lineStyle: { color: isDark ? "#293345" : "#CBD5E1" } },
        axisLabel: { color: isDark ? "#A6B2C7" : "#475569", fontSize: 12 },
      },
      yAxis: {
        type: "value",
        min: 0,
        minInterval: 1,
        name: "Count",
        nameGap: 14,
        nameTextStyle: { color: isDark ? "#8996AC" : "#64748B", fontSize: 11, align: "left", padding: [0, 0, 0, -24] },
        splitLine: { lineStyle: { color: isDark ? "#1B2231" : "#E2E8F0" } },
        axisLabel: { color: isDark ? "#8996AC" : "#64748B", fontSize: 11 },
      },
      series: [
        {
          type: "bar",
          barMaxWidth: 46,
          label: {
            show: true,
            position: "top",
            color: isDark ? "#CBD5E1" : "#334155",
            fontSize: 11,
            fontWeight: 500,
          },
          data: values,
        },
      ],
    };
  }, [distribution, isDark]);

  return <EChartBox option={option} height={height} />;
}

export function TrafficActivityChart({
  series,
  height = 270,
}: {
  series: Array<{ label: string; vehicles: number; avg_speed: number; alerts: number; filename: string }>;
  height?: number;
}) {
  const { resolvedTheme } = useTheme();
  const isDark = resolvedTheme === "dark";

  const option = useMemo<echarts.EChartsOption>(() => {
    const labels = series.map((s) => s.label || s.filename.slice(0, 12));
    return {
      tooltip: {
        trigger: "axis",
        backgroundColor: isDark ? "#1B2231" : "#FFFFFF",
        borderColor: isDark ? "#293345" : "#E2E8F0",
        textStyle: { color: isDark ? "#F1F5F9" : "#0F172A", fontSize: 12 },
      },
      legend: {
        top: 0,
        left: "center",
        itemGap: 20,
        textStyle: { color: isDark ? "#A6B2C7" : "#475569", fontSize: 11 },
      },
      grid: { left: 16, right: 18, top: 52, bottom: 20, containLabel: true },
      xAxis: {
        type: "category",
        data: labels,
        axisLine: { lineStyle: { color: isDark ? "#293345" : "#CBD5E1" } },
        axisLabel: { color: isDark ? "#8996AC" : "#64748B", fontSize: 10, rotate: labels.length > 5 ? 18 : 0 },
      },
      yAxis: [
        {
          type: "value",
          min: 0,
          minInterval: 1,
          name: "Vehicles",
          nameGap: 14,
          nameTextStyle: { color: isDark ? "#8996AC" : "#64748B", fontSize: 11, align: "left", padding: [0, 0, 0, -24] },
          splitLine: { lineStyle: { color: isDark ? "#1B2231" : "#E2E8F0" } },
          axisLabel: { color: isDark ? "#8996AC" : "#64748B", fontSize: 11 },
        },
        {
          type: "value",
          min: 0,
          name: "km/h",
          nameGap: 14,
          nameTextStyle: { color: isDark ? "#8996AC" : "#64748B", fontSize: 11, align: "right", padding: [0, -18, 0, 0] },
          splitLine: { show: false },
          axisLabel: { color: isDark ? "#8996AC" : "#64748B", fontSize: 11 },
        },
      ],
      series: [
        {
          name: "Vehicles",
          type: "line",
          smooth: true,
          symbolSize: 7,
          itemStyle: { color: "#3B82F6" },
          areaStyle: { color: "rgba(59, 130, 246, 0.14)" },
          data: series.map((s) => s.vehicles),
        },
        {
          name: "Avg Speed",
          type: "line",
          yAxisIndex: 1,
          smooth: true,
          symbolSize: 6,
          itemStyle: { color: "#22C55E" },
          data: series.map((s) => s.avg_speed),
        },
      ],
    };
  }, [series, isDark]);

  if (series.length === 0) {
    return (
      <div className="flex h-[220px] items-center justify-center text-xs text-fg-muted">
        Complete an analysis to view historical traffic activity.
      </div>
    );
  }

  return <EChartBox option={option} height={height} />;
}

export function HorizontalBarChart({
  dataMap,
  color = "#F59E0B",
  height = 260,
}: {
  dataMap: Record<string, number>;
  color?: string;
  height?: number;
}) {
  const { resolvedTheme } = useTheme();
  const isDark = resolvedTheme === "dark";

  const option = useMemo<echarts.EChartsOption>(() => {
    const entries = Object.entries(dataMap).sort((a, b) => a[1] - b[1]);
    return {
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        backgroundColor: isDark ? "#1B2231" : "#FFFFFF",
        borderColor: isDark ? "#293345" : "#E2E8F0",
        textStyle: { color: isDark ? "#F1F5F9" : "#0F172A", fontSize: 12 },
      },
      grid: { left: 12, right: 32, top: 14, bottom: 18, containLabel: true },
      xAxis: {
        type: "value",
        min: 0,
        minInterval: 1,
        splitLine: { lineStyle: { color: isDark ? "#1B2231" : "#E2E8F0" } },
        axisLabel: { color: isDark ? "#8996AC" : "#64748B", fontSize: 11 },
      },
      yAxis: {
        type: "category",
        data: entries.map(([k]) => k),
        axisLine: { lineStyle: { color: isDark ? "#293345" : "#CBD5E1" } },
        axisLabel: { color: isDark ? "#A6B2C7" : "#475569", fontSize: 11 },
      },
      series: [
        {
          type: "bar",
          barMaxWidth: 22,
          label: {
            show: true,
            position: "right",
            color: isDark ? "#CBD5E1" : "#334155",
            fontSize: 11,
          },
          itemStyle: { color, borderRadius: [0, 4, 4, 0] },
          data: entries.map(([, v]) => v),
        },
      ],
    };
  }, [dataMap, color, isDark]);

  if (Object.keys(dataMap).length === 0) {
    return (
      <div className="flex h-[200px] items-center justify-center text-xs text-fg-muted">
        No records available yet.
      </div>
    );
  }

  return <EChartBox option={option} height={height} />;
}

export function EntryExitChart({
  series,
  height = 270,
}: {
  series: Array<{ label: string; entries: number; exits: number }>;
  height?: number;
}) {
  const { resolvedTheme } = useTheme();
  const isDark = resolvedTheme === "dark";

  const option = useMemo<echarts.EChartsOption>(() => {
    return {
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        backgroundColor: isDark ? "#1B2231" : "#FFFFFF",
        borderColor: isDark ? "#293345" : "#E2E8F0",
        textStyle: { color: isDark ? "#F1F5F9" : "#0F172A", fontSize: 12 },
      },
      legend: {
        top: 0,
        left: "center",
        itemGap: 20,
        textStyle: { color: isDark ? "#A6B2C7" : "#475569", fontSize: 11 },
      },
      grid: { left: 16, right: 16, top: 52, bottom: 20, containLabel: true },
      xAxis: {
        type: "category",
        data: series.map((s) => s.label),
        axisLine: { lineStyle: { color: isDark ? "#293345" : "#CBD5E1" } },
        axisLabel: { color: isDark ? "#8996AC" : "#64748B", fontSize: 10, rotate: series.length > 5 ? 18 : 0 },
      },
      yAxis: {
        type: "value",
        min: 0,
        minInterval: 1,
        name: "Count",
        nameGap: 14,
        nameTextStyle: { color: isDark ? "#8996AC" : "#64748B", fontSize: 11, align: "left", padding: [0, 0, 0, -24] },
        splitLine: { lineStyle: { color: isDark ? "#1B2231" : "#E2E8F0" } },
        axisLabel: { color: isDark ? "#8996AC" : "#64748B", fontSize: 11 },
      },
      series: [
        { name: "Entries (IN)", type: "bar", barMaxWidth: 26, itemStyle: { color: "#22C55E", borderRadius: [4, 4, 0, 0] }, data: series.map((s) => s.entries) },
        { name: "Exits (OUT)", type: "bar", barMaxWidth: 26, itemStyle: { color: "#38BDF8", borderRadius: [4, 4, 0, 0] }, data: series.map((s) => s.exits) },
      ],
    };
  }, [series, isDark]);

  if (series.length === 0) {
    return (
      <div className="flex h-[200px] items-center justify-center text-xs text-fg-muted">
        No entry/exit crossing data yet.
      </div>
    );
  }
  return <EChartBox option={option} height={height} />;
}

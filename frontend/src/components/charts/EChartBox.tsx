import React, { useEffect, useRef } from "react";
import * as echarts from "echarts";
import { useTheme } from "@/hooks/useTheme";

export interface EChartBoxProps {
  option: echarts.EChartsOption;
  height?: number | string;
  className?: string;
}

export function EChartBox({ option, height = 280, className }: EChartBoxProps) {
  const ref = useRef<HTMLDivElement>(null);
  const instanceRef = useRef<echarts.ECharts | null>(null);
  const { resolvedTheme } = useTheme();

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const chart = echarts.init(el, undefined, { renderer: "canvas" });
    instanceRef.current = chart;

    const ro = new ResizeObserver(() => {
      chart.resize();
    });
    ro.observe(el);

    return () => {
      ro.disconnect();
      chart.dispose();
      instanceRef.current = null;
    };
  }, []);

  useEffect(() => {
    const chart = instanceRef.current;
    if (!chart) return;
    const isDark = resolvedTheme === "dark";
    const themedOption: echarts.EChartsOption = {
      backgroundColor: "transparent",
      textStyle: {
        fontFamily: "Inter, system-ui, sans-serif",
        color: isDark ? "#A6B2C7" : "#475569",
      },
      ...option,
    };
    chart.setOption(themedOption, { notMerge: true });
  }, [option, resolvedTheme]);

  return <div ref={ref} style={{ height }} className={className ?? "w-full"} />;
}

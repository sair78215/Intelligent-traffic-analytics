import React from "react";
import type { LucideIcon } from "lucide-react";
import { cn } from "@/utils/cn";

export function KpiCard({
  label,
  value,
  unit,
  hint,
  icon: Icon,
  tone = "blue",
  className,
}: {
  label: string;
  value: string | number;
  unit?: string;
  hint?: string;
  icon: LucideIcon;
  tone?: "blue" | "success" | "warning" | "critical" | "ai" | "info";
  className?: string;
}) {
  const toneClasses: Record<string, string> = {
    blue: "bg-primary/10 text-primary border-primary/20",
    success: "bg-success/10 text-success border-success/20",
    warning: "bg-warning/10 text-warning border-warning/20",
    critical: "bg-critical/10 text-critical border-critical/20",
    ai: "bg-ai/10 text-ai border-ai/20",
    info: "bg-info/10 text-info border-info/20",
  };

  return (
    <div
      className={cn(
        "rounded-card border border-border bg-surface p-5 transition-colors hover:border-border/80",
        className
      )}
    >
      <div className="flex items-start justify-between gap-3">
        <span className="text-xs font-medium text-fg-secondary">{label}</span>
        <div className={cn("flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border", toneClasses[tone])}>
          <Icon className="h-4 w-4" />
        </div>
      </div>
      <div className="mt-3 flex items-baseline gap-1.5">
        <span className="tabular-nums text-[28px] font-semibold leading-none tracking-tight text-foreground">
          {value}
        </span>
        {unit && <span className="text-xs font-medium text-fg-muted">{unit}</span>}
      </div>
      {hint && <p className="mt-2 text-xs text-fg-muted">{hint}</p>}
    </div>
  );
}

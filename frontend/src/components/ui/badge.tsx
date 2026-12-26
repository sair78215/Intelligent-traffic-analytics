import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/utils/cn";

const badgeVariants = cva(
  "inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-medium tracking-wide whitespace-nowrap",
  {
    variants: {
      variant: {
        neutral: "border-border bg-secondary text-fg-secondary",
        blue: "border-primary/30 bg-primary/10 text-primary",
        success: "border-success/30 bg-success/10 text-success",
        warning: "border-warning/30 bg-warning/10 text-warning",
        critical: "border-critical/30 bg-critical/10 text-critical",
        info: "border-info/30 bg-info/10 text-info",
        ai: "border-ai/30 bg-ai/10 text-ai",
      },
    },
    defaultVariants: {
      variant: "neutral",
    },
  }
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

export function Badge({ className, variant, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />;
}

export function congestionBadgeVariant(level?: string | null) {
  const v = (level || "").toUpperCase();
  if (v === "HIGH") return "critical" as const;
  if (v === "MODERATE") return "warning" as const;
  return "success" as const;
}

export function statusBadgeVariant(status?: string | null) {
  const v = (status || "").toUpperCase();
  if (v === "COMPLETED" || v === "APPROVED" || v === "PAID" || v === "ACTIVE") return "success" as const;
  if (v === "RUNNING" || v === "QUEUED") return "info" as const;
  if (v === "PENDING_REVIEW" || v === "DISPUTED" || v === "UNPAID") return "warning" as const;
  if (v === "FAILED" || v === "DISMISSED" || v === "INACTIVE") return "critical" as const;
  return "neutral" as const;
}

export function severityBadgeVariant(severity?: string | null) {
  const v = (severity || "").toUpperCase();
  if (v === "CRITICAL") return "critical" as const;
  if (v === "WARNING") return "warning" as const;
  return "info" as const;
}

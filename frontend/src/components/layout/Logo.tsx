import React from "react";
import { cn } from "@/utils/cn";

export function BrandLogo({
  compact = false,
  className,
  onDark = false,
}: {
  compact?: boolean;
  className?: string;
  onDark?: boolean;
}) {
  return (
    <div className={cn("flex items-center gap-2.5 select-none", className)}>
      <div className="relative flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-primary/40 bg-primary/15">
        <svg viewBox="0 0 28 28" className="h-5 w-5" fill="none" aria-hidden="true">
          {/* Minimalist road lane + computer-vision detection bracket mark */}
          <path d="M5 10V6.5C5 5.67 5.67 5 6.5 5H10" stroke="#3B82F6" strokeWidth="2" strokeLinecap="round" />
          <path d="M18 5H21.5C22.33 5 23 5.67 23 6.5V10" stroke="#3B82F6" strokeWidth="2" strokeLinecap="round" />
          <path d="M23 18V21.5C23 22.33 22.33 23 21.5 23H18" stroke="#3B82F6" strokeWidth="2" strokeLinecap="round" />
          <path d="M10 23H6.5C5.67 23 5 22.33 5 21.5V18" stroke="#3B82F6" strokeWidth="2" strokeLinecap="round" />
          <path d="M10.5 20L12.7 8" stroke={onDark ? "#E2E8F0" : "currentColor"} strokeWidth="1.8" strokeLinecap="round" opacity="0.85" />
          <path d="M17.5 20L15.3 8" stroke={onDark ? "#E2E8F0" : "currentColor"} strokeWidth="1.8" strokeLinecap="round" opacity="0.85" />
          <path d="M14 10V12.5M14 15.5V18" stroke="#38BDF8" strokeWidth="1.8" strokeLinecap="round" />
        </svg>
      </div>
      {!compact && (
        <span className={cn("text-[15px] font-semibold tracking-tight", onDark ? "text-white" : "text-foreground")}>
          TrafficLens <span className="text-primary">AI</span>
        </span>
      )}
    </div>
  );
}

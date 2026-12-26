import React from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowDown, ArrowLeft } from "lucide-react";
import { BrandLogo } from "@/components/layout/Logo";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { BRANDING } from "@/config/branding";
import { useAuth } from "@/hooks/useAuth";
import { api } from "@/services/api";

const WORKFLOW_STEPS = [
  "Video Input",
  "Frame Extraction",
  "Vehicle Detection",
  "Multi-Object Tracking",
  "Traffic Analytics",
  "Violation Identification",
  "Reports & Visualization",
];

export function AboutPage() {
  const { user } = useAuth();
  const metaQuery = useQuery({ queryKey: ["meta"], queryFn: api.getMeta });
  const a = BRANDING.academic;
  const hasAcademicInfo = Boolean(a.department || a.college || a.academicYear || a.guideName || a.teamMembers.length);

  return (
    <div className="mx-auto max-w-5xl space-y-6 px-4 py-6 sm:px-6">
      {!user && (
        <div className="flex items-center justify-between border-b border-border pb-4">
          <BrandLogo />
          <Link
            to="/login"
            className="inline-flex items-center gap-1.5 text-xs font-medium text-fg-secondary hover:text-foreground"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Sign In
          </Link>
        </div>
      )}

      <div>
        <Badge variant="blue">Final-Year Engineering Project</Badge>
        <h1 className="mt-3 text-3xl font-semibold tracking-tight text-foreground">{BRANDING.fullTitle}</h1>
        <p className="mt-2 max-w-3xl text-sm leading-relaxed text-fg-secondary">{BRANDING.tagline}</p>
      </div>

      <div className="grid gap-6 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Problem Statement</CardTitle>
          </CardHeader>
          <CardContent className="text-sm leading-relaxed text-fg-secondary">
            Manual inspection of road surveillance footage is slow, error-prone, and difficult to
            audit. Traffic operators need an automated, explainable tool to extract vehicle counts,
            directional movement, congestion conditions, and reviewable violation records from
            recorded video.
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Proposed Solution</CardTitle>
          </CardHeader>
          <CardContent className="text-sm leading-relaxed text-fg-secondary">
            An authorized web-based computer vision workspace combining YOLOv8s OpenVINO inference,
            deterministic ByteTrack multi-object tracking, confidence-weighted class voting,
            optional BEV homography calibration, debounced alerts, and 2-stage ANPR with human-in-the-loop
            evidence review.
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>System Workflow</CardTitle>
          <CardDescription>End-to-end processing pipeline executed per uploaded video job</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="flex flex-col items-center gap-2 lg:flex-row lg:justify-between lg:gap-1.5">
            {WORKFLOW_STEPS.map((step, i) => (
              <React.Fragment key={step}>
                <div className="w-full rounded-lg border border-border bg-secondary/45 px-2.5 py-2 text-center text-[11px] font-medium text-foreground lg:w-auto lg:flex-1 lg:whitespace-nowrap">
                  {step}
                </div>
                {i < WORKFLOW_STEPS.length - 1 && (
                  <ArrowDown className="h-3.5 w-3.5 shrink-0 text-fg-muted lg:-rotate-90" />
                )}
              </React.Fragment>
            ))}
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Verified Implementation Stack</CardTitle>
          <CardDescription>Populated directly from the running backend configuration</CardDescription>
        </CardHeader>
        <CardContent className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 text-xs">
          {[
            { label: "Backend API", value: "Python · FastAPI · Uvicorn" },
            { label: "Object Detection", value: metaQuery.data?.model_name || "YOLOv8s (OpenVINO IR)" },
            { label: "Multi-Object Tracking", value: metaQuery.data?.tracker_name || "ByteTrack" },
            { label: "OCR Engine", value: metaQuery.data?.ocr_engine || "EasyOCR (CPU)" },
            { label: "Database", value: "SQLite (WAL mode)" },
            { label: "Frontend", value: "React · TS · Tailwind · ECharts" },
          ].map((t) => (
            <div key={t.label} className="rounded-lg border border-border bg-secondary/35 p-3">
              <div className="text-fg-muted">{t.label}</div>
              <div className="mt-1 truncate font-mono text-[11px] font-medium text-foreground">{t.value}</div>
            </div>
          ))}
        </CardContent>
      </Card>

      <div className="grid gap-6 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Current Limitations</CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="list-disc space-y-1.5 pl-4 text-xs leading-relaxed text-fg-secondary">
              <li>Speed estimates require per-camera 4-point BEV homography for real-world accuracy.</li>
              <li>Without a dedicated license plate detector, OCR relies on lower-vehicle heuristic crops.</li>
              <li>CPU inference processes recorded footage slower than real-time (no live RTSP stream).</li>
              <li>E-Challan outputs are simulated for academic demonstration and require human review.</li>
            </ul>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Future Enhancements</CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="list-disc space-y-1.5 pl-4 text-xs leading-relaxed text-fg-secondary">
              <li>Interactive browser canvas editor for drawing ROI polygons, gates, and BEV points.</li>
              <li>Dedicated YOLOv8/YOLOv11 plate detection model with GPU acceleration.</li>
              <li>PostgreSQL + Redis/Celery worker pool for concurrent multi-camera processing.</li>
              <li>Gold-standard labeled evaluation suite reporting mAP, IDF1, and speed MAE.</li>
            </ul>
          </CardContent>
        </Card>
      </div>

      {hasAcademicInfo && (
        <Card>
          <CardHeader>
            <CardTitle>Academic Details</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-3 sm:grid-cols-2 text-xs text-fg-secondary">
            {a.college && <div><span className="text-fg-muted">College:</span> {a.college}</div>}
            {a.department && <div><span className="text-fg-muted">Department:</span> {a.department}</div>}
            {a.guideName && <div><span className="text-fg-muted">Guide:</span> {a.guideName}</div>}
            {a.academicYear && <div><span className="text-fg-muted">Academic Year:</span> {a.academicYear}</div>}
            {a.teamMembers.length > 0 && (
              <div className="sm:col-span-2">
                <span className="text-fg-muted">Team:</span> {a.teamMembers.join(", ")}
              </div>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}

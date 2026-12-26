import React, { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Download,
  FileVideo,
  Info,
  Loader2,
  Trash2,
  UploadCloud,
} from "lucide-react";
import { PageHeader } from "@/components/feedback/StatePanels";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Label } from "@/components/ui/input";
import { api, ApiError } from "@/services/api";
import type { JobConfigPayload, JobRecord } from "@/types/api";
import { cn } from "@/utils/cn";
import { formatBytes, formatDuration, totalFromDetections } from "@/utils/format";

type Step = 1 | 2 | 3 | 4;

const STEP_LABELS = ["Upload", "Configure", "Analyze", "Results"];

export function NewAnalysisPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const metaQuery = useQuery({ queryKey: ["meta"], queryFn: api.getMeta });

  const allowedExts = metaQuery.data?.allowed_extensions || [".mp4", ".avi", ".mov", ".mkv"];
  const maxUploadMb = metaQuery.data?.max_upload_mb || 200;

  const [step, setStep] = useState<Step>(1);
  const [dragging, setDragging] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [videoMeta, setVideoMeta] = useState<{ width: number; height: number; duration: number } | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);

  // Supported configuration state
  const [speedLimit, setSpeedLimit] = useState(60);
  const [flowDirection, setFlowDirection] = useState<"DOWN" | "UP" | "AUTO" | "ANY">("DOWN");
  const [plateRegion, setPlateRegion] = useState<"IN" | "PH" | "GENERIC">("IN");
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [pixelsPerMeter, setPixelsPerMeter] = useState(10);
  const [persistenceFrames, setPersistenceFrames] = useState(3);
  const [minTrackAge, setMinTrackAge] = useState(4);
  const [countingLineJson, setCountingLineJson] = useState("");
  const [roiJson, setRoiJson] = useState("");

  // Processing state
  const [submitting, setSubmitting] = useState(false);
  const [activeJob, setActiveJob] = useState<JobRecord | null>(null);

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  // Poll genuine backend job progress
  useEffect(() => {
    if (!activeJob || activeJob.status === "COMPLETED" || activeJob.status === "FAILED") return;
    const timer = window.setInterval(async () => {
      try {
        const updated = await api.getJob(activeJob.job_id);
        setActiveJob(updated);
        if (updated.status === "COMPLETED") {
          queryClient.invalidateQueries({ queryKey: ["jobs"] });
          queryClient.invalidateQueries({ queryKey: ["user-logs"] });
          queryClient.invalidateQueries({ queryKey: ["admin-logs"] });
          queryClient.invalidateQueries({ queryKey: ["overview"] });
          queryClient.invalidateQueries({ queryKey: ["fines"] });
          queryClient.invalidateQueries({ queryKey: ["admin-fines"] });
          queryClient.invalidateQueries({ queryKey: ["plates"] });
          setStep(4);
          toast.success("Traffic analysis completed successfully.");
        } else if (updated.status === "FAILED") {
          toast.error(updated.error_message || "Video analysis failed.");
        }
      } catch {
        // retry on next tick
      }
    }, 1000);
    return () => window.clearInterval(timer);
  }, [activeJob, queryClient]);

  const validateAndSelect = (selected: File | null) => {
    setUploadError(null);
    if (!selected) return;
    const ext = "." + (selected.name.split(".").pop() || "").toLowerCase();
    if (!allowedExts.includes(ext)) {
      setUploadError(`Unsupported format "${ext}". Allowed formats: ${allowedExts.join(", ")}.`);
      return;
    }
    if (selected.size === 0) {
      setUploadError("The selected file is empty.");
      return;
    }
    if (selected.size > maxUploadMb * 1024 * 1024) {
      setUploadError(`File exceeds the ${maxUploadMb} MB upload limit.`);
      return;
    }
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setFile(selected);
    setVideoMeta(null);
    setPreviewUrl(URL.createObjectURL(selected));
  };

  const resetAll = () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setFile(null);
    setPreviewUrl(null);
    setVideoMeta(null);
    setUploadError(null);
    setActiveJob(null);
    setStep(1);
  };

  const buildConfigPayload = (): JobConfigPayload | { error: string } => {
    const payload: JobConfigPayload = {
      speed_limit_kmh: Number(speedLimit) || 60,
      flow_direction: flowDirection,
      plate_region: plateRegion,
      pixels_per_meter: Number(pixelsPerMeter) || 10,
      alert_persistence_frames: Number(persistenceFrames) || 3,
      min_track_age: Number(minTrackAge) || 4,
    };
    if (countingLineJson.trim()) {
      try {
        payload.counting_line = JSON.parse(countingLineJson);
      } catch {
        return { error: "Counting line must be valid JSON, e.g. [[0, 620], [478, 620]]." };
      }
    }
    if (roiJson.trim()) {
      try {
        payload.roi_polygon = JSON.parse(roiJson);
      } catch {
        return { error: "ROI polygon must be valid JSON array of [x, y] points." };
      }
    }
    return payload;
  };

  const startAnalysis = async () => {
    if (!file) return;
    const cfg = buildConfigPayload();
    if ("error" in cfg) {
      toast.error(cfg.error);
      return;
    }
    setSubmitting(true);
    setUploadError(null);
    try {
      const created = await api.createJob(file, cfg);
      setActiveJob({
        job_id: created.job_id,
        username: "",
        original_filename: created.original_filename,
        status: "QUEUED",
        progress: 0,
        stage: "Queued for processing",
        created_at: new Date().toISOString(),
      });
      setStep(3);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Failed to start analysis job.";
      setUploadError(msg);
      toast.error(msg);
    } finally {
      setSubmitting(false);
    }
  };

  const stageList = useMemo(
    () => [
      { label: "Validating footage", minPct: 2 },
      { label: "Waiting for AI engine", minPct: 5 },
      { label: "Detecting & tracking vehicles", minPct: 8 },
      { label: "Analyzing speed, alerts & plates", minPct: 50 },
      { label: "Encoding output & CSV report", minPct: 90 },
    ],
    []
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="New Traffic Analysis"
        subtitle="Upload recorded road footage, configure analysis rules and monitor AI processing."
      />

      {/* Stepper */}
      <div className="grid grid-cols-4 gap-2 sm:gap-3">
        {STEP_LABELS.map((label, idx) => {
          const num = (idx + 1) as Step;
          const active = step === num;
          const done = step > num;
          return (
            <div
              key={label}
              className={cn(
                "flex items-center gap-2.5 rounded-control border px-3 py-2.5 text-xs font-medium",
                active && "border-primary/40 bg-primary/10 text-primary",
                done && "border-success/30 bg-success/10 text-success",
                !active && !done && "border-border bg-surface text-fg-muted"
              )}
            >
              <span className="font-mono text-[11px]">0{num}</span>
              <span className="truncate">{label}</span>
            </div>
          );
        })}
      </div>

      {/* STEP 1 — UPLOAD */}
      {step === 1 && (
        <Card>
          <CardHeader>
            <CardTitle>Upload Traffic Footage</CardTitle>
            <CardDescription>
              Supported: {allowedExts.join(", ").toUpperCase()} · Max file size: {maxUploadMb} MB
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-5">
            {uploadError && (
              <div className="rounded-control border border-critical/30 bg-critical/10 px-4 py-3 text-xs text-critical">
                {uploadError}
              </div>
            )}

            {!file ? (
              <div
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragging(true);
                }}
                onDragLeave={() => setDragging(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setDragging(false);
                  validateAndSelect(e.dataTransfer.files?.[0] || null);
                }}
                onClick={() => fileInputRef.current?.click()}
                role="button"
                tabIndex={0}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") fileInputRef.current?.click();
                }}
                className={cn(
                  "flex cursor-pointer flex-col items-center justify-center rounded-card border-2 border-dashed px-6 py-16 text-center transition-colors",
                  dragging
                    ? "border-primary bg-primary/10"
                    : "border-border bg-secondary/25 hover:border-primary/50 hover:bg-secondary/40"
                )}
              >
                <div className="flex h-14 w-14 items-center justify-center rounded-xl border border-primary/30 bg-primary/10 text-primary">
                  <UploadCloud className="h-7 w-7" />
                </div>
                <h3 className="mt-4 text-base font-semibold text-foreground">Upload Traffic Footage</h3>
                <p className="mt-1.5 text-sm text-fg-secondary">
                  Drag and drop your video here, or browse from your computer
                </p>
                <Button type="button" variant="secondary" className="mt-5">
                  Browse Files
                </Button>
                <input
                  ref={fileInputRef}
                  type="file"
                  className="hidden"
                  accept={allowedExts.join(",")}
                  onChange={(e) => validateAndSelect(e.target.files?.[0] || null)}
                />
              </div>
            ) : (
              <div className="grid gap-6 lg:grid-cols-12">
                <div className="overflow-hidden rounded-lg border border-border bg-black lg:col-span-7">
                  {previewUrl && (
                    <video
                      controls
                      src={previewUrl}
                      onLoadedMetadata={(e) => {
                        const el = e.currentTarget;
                        setVideoMeta({
                          width: el.videoWidth,
                          height: el.videoHeight,
                          duration: el.duration,
                        });
                      }}
                      className="mx-auto max-h-[340px] w-full object-contain"
                    />
                  )}
                </div>
                <div className="flex flex-col justify-between space-y-4 lg:col-span-5">
                  <div className="space-y-3 rounded-card border border-border bg-secondary/30 p-4">
                    <div className="flex items-start gap-3">
                      <FileVideo className="mt-0.5 h-5 w-5 shrink-0 text-primary" />
                      <div className="min-w-0">
                        <div className="truncate text-sm font-medium text-foreground">{file.name}</div>
                        <div className="text-xs text-fg-muted">Ready for configuration</div>
                      </div>
                    </div>
                    <div className="grid grid-cols-2 gap-3 border-t border-border pt-3 text-xs">
                      <div>
                        <div className="text-fg-muted">File Size</div>
                        <div className="mt-0.5 font-mono font-medium text-foreground">{formatBytes(file.size)}</div>
                      </div>
                      <div>
                        <div className="text-fg-muted">Duration</div>
                        <div className="mt-0.5 font-mono font-medium text-foreground">
                          {videoMeta ? formatDuration(videoMeta.duration) : "Reading..."}
                        </div>
                      </div>
                      <div>
                        <div className="text-fg-muted">Resolution</div>
                        <div className="mt-0.5 font-mono font-medium text-foreground">
                          {videoMeta ? `${videoMeta.width} × ${videoMeta.height}` : "Reading..."}
                        </div>
                      </div>
                      <div>
                        <div className="text-fg-muted">Format</div>
                        <div className="mt-0.5 font-mono font-medium uppercase text-foreground">
                          {file.name.split(".").pop()}
                        </div>
                      </div>
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <Button variant="secondary" onClick={() => fileInputRef.current?.click()}>
                      Replace Video
                    </Button>
                    <Button variant="danger" onClick={resetAll}>
                      <Trash2 className="h-3.5 w-3.5" />
                      Remove
                    </Button>
                    <input
                      ref={fileInputRef}
                      type="file"
                      className="hidden"
                      accept={allowedExts.join(",")}
                      onChange={(e) => validateAndSelect(e.target.files?.[0] || null)}
                    />
                  </div>
                </div>
              </div>
            )}

            <div className="flex justify-end border-t border-border pt-4">
              <Button disabled={!file} onClick={() => setStep(2)}>
                Continue to Configuration
                <ArrowRight className="h-4 w-4" />
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      {/* STEP 2 — CONFIGURE */}
      {step === 2 && (
        <Card>
          <CardHeader>
            <CardTitle>Analysis Configuration</CardTitle>
            <CardDescription>
              Adjust supported detection, speed limit, flow direction and ANPR validation rules for this video.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="flex items-start gap-3 rounded-control border border-info/25 bg-info/10 p-3.5 text-xs text-fg-secondary">
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-info" />
              <p>
                Speed values are estimated from pixel displacement unless a 4-point Bird&apos;s-Eye View homography
                is configured. Uncalibrated estimates should be treated as approximate.
              </p>
            </div>

            <div className="grid gap-5 sm:grid-cols-3">
              <div className="space-y-2">
                <Label htmlFor="speedLimit">Speed Limit (km/h)</Label>
                <Input
                  id="speedLimit"
                  type="number"
                  min={10}
                  max={250}
                  value={speedLimit}
                  onChange={(e) => setSpeedLimit(Number(e.target.value))}
                />
              </div>

              <div className="space-y-2">
                <Label htmlFor="flowDir">Expected Traffic Flow</Label>
                <div className="relative">
                  <select
                    id="flowDir"
                    value={flowDirection}
                    onChange={(e) => setFlowDirection(e.target.value as typeof flowDirection)}
                    className="flex h-11 w-full appearance-none rounded-control border border-border bg-background pl-3.5 pr-9 text-sm text-foreground"
                  >
                    <option value="DOWN">Toward camera (DOWN)</option>
                    <option value="UP">Away from camera (UP)</option>
                    <option value="AUTO">Auto-infer dominant flow</option>
                    <option value="ANY">Bidirectional (ANY)</option>
                  </select>
                  <ChevronDown className="pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-muted" />
                </div>
              </div>

              <div className="space-y-2">
                <Label htmlFor="plateRegion">Plate Validation Profile</Label>
                <div className="relative">
                  <select
                    id="plateRegion"
                    value={plateRegion}
                    onChange={(e) => setPlateRegion(e.target.value as typeof plateRegion)}
                    className="flex h-11 w-full appearance-none rounded-control border border-border bg-background pl-3.5 pr-9 text-sm text-foreground"
                  >
                    <option value="IN">India (Standard &amp; BH Series)</option>
                    <option value="PH">Philippines</option>
                    <option value="GENERIC">Generic Alphanumeric</option>
                  </select>
                  <ChevronDown className="pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-muted" />
                </div>
              </div>
            </div>

            {/* Collapsible Advanced Settings */}
            <div className="rounded-card border border-border">
              <button
                type="button"
                onClick={() => setShowAdvanced((v) => !v)}
                className="flex w-full items-center justify-between px-4 py-3 text-left text-xs font-semibold text-foreground hover:bg-secondary/40"
              >
                <span>Advanced Calibration &amp; ROI Settings</span>
                {showAdvanced ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
              </button>
              {showAdvanced && (
                <div className="space-y-4 border-t border-border p-4">
                  <div className="grid gap-4 sm:grid-cols-3">
                    <div className="space-y-1.5">
                      <Label htmlFor="ppm">Pixels per Meter (fallback)</Label>
                      <Input
                        id="ppm"
                        type="number"
                        step="0.5"
                        min={1}
                        max={200}
                        value={pixelsPerMeter}
                        onChange={(e) => setPixelsPerMeter(Number(e.target.value))}
                      />
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="persist">Alert Persistence (frames)</Label>
                      <Input
                        id="persist"
                        type="number"
                        min={1}
                        max={20}
                        value={persistenceFrames}
                        onChange={(e) => setPersistenceFrames(Number(e.target.value))}
                      />
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="minAge">Minimum Track Age (frames)</Label>
                      <Input
                        id="minAge"
                        type="number"
                        min={1}
                        max={30}
                        value={minTrackAge}
                        onChange={(e) => setMinTrackAge(Number(e.target.value))}
                      />
                    </div>
                  </div>
                  <div className="grid gap-4 sm:grid-cols-2">
                    <div className="space-y-1.5">
                      <Label htmlFor="lineJson">Custom Counting Line JSON (optional)</Label>
                      <Input
                        id="lineJson"
                        placeholder="[[0, 620], [478, 620]]"
                        value={countingLineJson}
                        onChange={(e) => setCountingLineJson(e.target.value)}
                        className="font-mono text-xs"
                      />
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="roiJson">ROI Polygon JSON (optional)</Label>
                      <Input
                        id="roiJson"
                        placeholder="[[40, 420], [440, 420], [478, 850], [0, 850]]"
                        value={roiJson}
                        onChange={(e) => setRoiJson(e.target.value)}
                        className="font-mono text-xs"
                      />
                    </div>
                  </div>
                </div>
              )}
            </div>

            {uploadError && (
              <div className="rounded-control border border-critical/30 bg-critical/10 px-4 py-3 text-xs text-critical">
                {uploadError}
              </div>
            )}

            <div className="flex items-center justify-between border-t border-border pt-4">
              <Button variant="secondary" onClick={() => setStep(1)}>
                <ArrowLeft className="h-4 w-4" />
                Back
              </Button>
              <Button disabled={submitting} onClick={startAnalysis}>
                {submitting ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Submitting...
                  </>
                ) : (
                  <>
                    Start AI Analysis
                    <ArrowRight className="h-4 w-4" />
                  </>
                )}
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      {/* STEP 3 — PROCESSING */}
      {step === 3 && activeJob && (
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between gap-3">
              <div>
                <CardTitle>
                  {activeJob.status === "FAILED" ? "Analysis Failed" : "Processing Traffic Footage"}
                </CardTitle>
                <CardDescription>{activeJob.original_filename}</CardDescription>
              </div>
              <Badge variant={activeJob.status === "FAILED" ? "critical" : "info"}>
                {activeJob.status}
              </Badge>
            </div>
          </CardHeader>
          <CardContent className="space-y-6">
            {activeJob.status === "FAILED" ? (
              <div className="space-y-4">
                <div className="rounded-control border border-critical/30 bg-critical/10 p-4 text-sm text-critical">
                  {activeJob.error_message || "An error occurred while processing this video."}
                </div>
                <Button variant="secondary" onClick={resetAll}>
                  Try Another Video
                </Button>
              </div>
            ) : (
              <>
                <div>
                  <div className="mb-2 flex items-center justify-between text-xs">
                    <span className="font-medium text-foreground">{activeJob.stage || "Processing..."}</span>
                    <span className="font-mono text-primary">{activeJob.progress || 0}%</span>
                  </div>
                  <div className="h-2.5 w-full overflow-hidden rounded-full bg-secondary">
                    <div
                      className="h-full rounded-full bg-primary transition-[width] duration-300"
                      style={{ width: `${Math.max(2, activeJob.progress || 0)}%` }}
                    />
                  </div>
                </div>

                <div className="grid gap-2 sm:grid-cols-5">
                  {stageList.map((st) => {
                    const reached = (activeJob.progress || 0) >= st.minPct;
                    return (
                      <div
                        key={st.label}
                        className={cn(
                          "rounded-lg border px-3 py-2 text-[11px]",
                          reached
                            ? "border-primary/30 bg-primary/10 text-foreground"
                            : "border-border bg-secondary/30 text-fg-muted"
                        )}
                      >
                        {st.label}
                      </div>
                    );
                  })}
                </div>

                <p className="text-xs text-fg-muted">
                  Processing runs on the server CPU using YOLOv8s (OpenVINO) and ByteTrack. You can keep this tab
                  open or return to Analysis History at any time — the job continues in the background.
                </p>
              </>
            )}
          </CardContent>
        </Card>
      )}

      {/* STEP 4 — COMPLETE */}
      {step === 4 && activeJob && activeJob.summary && (
        <Card>
          <CardContent className="p-8 text-center">
            <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-full border border-success/30 bg-success/10 text-success">
              <CheckCircle2 className="h-7 w-7" />
            </div>
            <h2 className="mt-4 text-2xl font-semibold text-foreground">Analysis Complete</h2>
            <p className="mt-1.5 text-sm text-fg-secondary">{activeJob.original_filename}</p>

            <div className="mx-auto mt-6 grid max-w-2xl grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="rounded-lg border border-border bg-secondary/40 p-3">
                <div className="text-[11px] text-fg-muted">Vehicles</div>
                <div className="mt-1 font-mono text-xl font-semibold text-foreground">
                  {totalFromDetections(activeJob.summary.total_detections)}
                </div>
              </div>
              <div className="rounded-lg border border-border bg-secondary/40 p-3">
                <div className="text-[11px] text-fg-muted">Frames</div>
                <div className="mt-1 font-mono text-xl font-semibold text-foreground">
                  {activeJob.summary.frames_processed}
                </div>
              </div>
              <div className="rounded-lg border border-border bg-secondary/40 p-3">
                <div className="text-[11px] text-fg-muted">Alerts</div>
                <div className="mt-1 font-mono text-xl font-semibold text-warning">
                  {activeJob.summary.alerts.length}
                </div>
              </div>
              <div className="rounded-lg border border-border bg-secondary/40 p-3">
                <div className="text-[11px] text-fg-muted">Congestion</div>
                <div className="mt-1 text-base font-semibold text-foreground">
                  {activeJob.summary.congestion_level}
                </div>
              </div>
            </div>

            <div className="mt-7 flex flex-wrap items-center justify-center gap-3">
              <Button size="lg" onClick={() => navigate(`/analysis/${activeJob.job_id}`)}>
                View Full Results
                <ArrowRight className="h-4 w-4" />
              </Button>
              <Button size="lg" variant="secondary" asChild>
                <a href={`/api/v1/jobs/${activeJob.job_id}/report`} download>
                  <Download className="h-4 w-4" />
                  Download CSV Report
                </a>
              </Button>
              <Button size="lg" variant="outline" onClick={resetAll}>
                Analyze Another Video
              </Button>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}

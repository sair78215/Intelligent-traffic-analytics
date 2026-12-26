import React, { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { CheckCircle2, Eye, Info, ShieldAlert, XCircle } from "lucide-react";
import { KpiCard } from "@/components/analytics/KpiCard";
import { EmptyState, ErrorState, PageHeader, SkeletonBlock } from "@/components/feedback/StatePanels";
import { Badge, statusBadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input, Label } from "@/components/ui/input";
import { BRANDING } from "@/config/branding";
import { useAuth } from "@/hooks/useAuth";
import { api } from "@/services/api";
import type { FineRecord } from "@/types/api";
import { formatCurrencyINR, formatDateTime } from "@/utils/format";

export function ViolationsPage({
  embedded = false,
  filterFilename,
  filterCreatedAt,
}: {
  embedded?: boolean;
  filterFilename?: string;
  filterCreatedAt?: string;
} = {}) {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const queryClient = useQueryClient();

  const [selected, setSelected] = useState<FineRecord | null>(null);
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [remarks, setRemarks] = useState("");
  const [evidenceMeta, setEvidenceMeta] = useState<Record<string, unknown> | null>(null);

  const finesQuery = useQuery({ queryKey: ["fines"], queryFn: api.listFines });

  const reviewMut = useMutation({
    mutationFn: ({ id, status, text }: { id: number; status: string; text?: string }) =>
      api.adminReviewFine(id, status, text),
    onSuccess: (res) => {
      toast.success(`Record #${res.id} marked as ${res.status}.`);
      queryClient.invalidateQueries({ queryKey: ["fines"] });
      queryClient.invalidateQueries({ queryKey: ["overview"] });
      setSelected(null);
      setRemarks("");
    },
    onError: (err: Error) => toast.error(err.message),
  });

  const openDetails = async (fine: FineRecord) => {
    setSelected(fine);
    setRemarks(fine.remarks || "");
    setEvidenceMeta(null);
    if (fine.id && fine.has_evidence) {
      try {
        const meta = await api.getFineEvidenceMeta(fine.id);
        setEvidenceMeta(meta);
      } catch {
        setEvidenceMeta(null);
      }
    }
  };

  const fines = useMemo(() => {
    const raw = finesQuery.data?.fines || [];
    if (!filterFilename) return raw;
    return raw.filter((f) => {
      if (f.filename !== filterFilename) return false;
      if (filterCreatedAt && f.created_at && f.created_at.slice(0, 16) !== filterCreatedAt.slice(0, 16)) {
        return false;
      }
      return true;
    });
  }, [finesQuery.data, filterFilename, filterCreatedAt]);
  const filteredFines = useMemo(() => {
    if (statusFilter === "ALL") return fines;
    if (statusFilter === "APPROVED") return fines.filter((f) => f.status === "APPROVED" || f.status === "PAID");
    return fines.filter((f) => f.status === statusFilter);
  }, [fines, statusFilter]);
  const counts = useMemo(() => {
    return {
      total: fines.length,
      pending: fines.filter((f) => f.status === "PENDING_REVIEW").length,
      approved: fines.filter((f) => f.status === "APPROVED" || f.status === "PAID").length,
      dismissed: fines.filter((f) => f.status === "DISMISSED").length,
    };
  }, [fines]);

  if (finesQuery.isLoading) {
    return (
      <div className="space-y-4">
        <SkeletonBlock className="h-12 w-72" />
        <SkeletonBlock className="h-80" />
      </div>
    );
  }
  if (finesQuery.isError) {
    return <ErrorState message={(finesQuery.error as Error)?.message} onRetry={() => finesQuery.refetch()} />;
  }

  return (
    <div className="space-y-6">
      {!embedded && (
        <PageHeader
          title="Violations & Review"
          subtitle="Inspect simulated E-Challan records, review captured evidence and manage verification status."
        />
      )}

      <div className="flex items-start gap-3 rounded-control border border-warning/30 bg-warning/10 p-3.5 text-xs text-fg-secondary">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-warning" />
        <p>{BRANDING.disclaimer}</p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="Potential Violations" value={counts.total} icon={ShieldAlert} tone="warning" />
        <KpiCard label="Pending Review" value={counts.pending} icon={Eye} tone="info" />
        <KpiCard label="Approved Simulations" value={counts.approved} icon={CheckCircle2} tone="success" />
        <KpiCard label="Dismissed Records" value={counts.dismissed} icon={XCircle} tone="critical" />
      </div>

      <Card>
        <CardContent className="p-4">
          <div className="mb-4 flex flex-wrap gap-1.5">
            {[
              { id: "ALL", label: "All" },
              { id: "PENDING_REVIEW", label: "Pending Review" },
              { id: "APPROVED", label: "Approved / Paid" },
              { id: "DISMISSED", label: "Dismissed" },
            ].map((pill) => (
              <button
                key={pill.id}
                onClick={() => setStatusFilter(pill.id)}
                className={
                  statusFilter === pill.id
                    ? "rounded-md border border-primary/40 bg-primary/15 px-3 py-1.5 text-xs font-medium text-primary"
                    : "rounded-md border border-border bg-secondary/40 px-3 py-1.5 text-xs font-medium text-fg-secondary hover:text-foreground"
                }
              >
                {pill.label}
              </button>
            ))}
          </div>
          {filteredFines.length === 0 ? (
            <EmptyState
              icon={ShieldAlert}
              title={fines.length === 0 ? "No violation records" : "No matching violations"}
              description={
                fines.length === 0
                  ? "Simulated E-Challan records are created only when a vehicle exceeds the configured speed limit AND has a validated number plate."
                  : "No violation records match the selected status filter."
              }
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[820px] text-left text-[13px]">
                <thead>
                  <tr className="border-b border-border text-[11px] uppercase tracking-wider text-fg-muted">
                    <th className="py-2.5 pr-3">Ref</th>
                    <th className="py-2.5 pr-3">Plate</th>
                    <th className="py-2.5 pr-3">Category</th>
                    <th className="py-2.5 pr-3">Est. Speed</th>
                    <th className="py-2.5 pr-3">Simulated Amount</th>
                    <th className="py-2.5 pr-3">Confidence</th>
                    <th className="py-2.5 pr-3">Date</th>
                    <th className="py-2.5 pr-3">Status</th>
                    <th className="py-2.5 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {filteredFines.map((fn) => (
                    <tr key={fn.id ?? `${fn.track_id}-${fn.plate}`} className="hover:bg-secondary/30">
                      <td className="py-3 pr-3 font-mono text-xs text-fg-muted">#{fn.id ?? fn.track_id}</td>
                      <td className="py-3 pr-3 font-mono font-semibold text-foreground">{fn.plate}</td>
                      <td className="py-3 pr-3">{fn.vehicle_type}</td>
                      <td className="py-3 pr-3 font-mono text-xs">
                        {fn.speed_kmh} / {fn.speed_limit} km/h
                      </td>
                      <td className="py-3 pr-3 font-mono">{formatCurrencyINR(fn.fine_amount)}</td>
                      <td className="py-3 pr-3 font-mono text-xs">
                        {fn.plate_confidence ? `${(fn.plate_confidence * 100).toFixed(0)}%` : "—"}
                      </td>
                      <td className="py-3 pr-3 font-mono text-xs text-fg-secondary">
                        {formatDateTime(fn.created_at)}
                      </td>
                      <td className="py-3 pr-3">
                        <Badge variant={statusBadgeVariant(fn.status)}>{fn.status}</Badge>
                      </td>
                      <td className="py-3 text-right">
                        <Button variant="secondary" size="sm" onClick={() => openDetails(fn)}>
                          <Eye className="h-3.5 w-3.5" />
                          Review
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

      <Dialog open={Boolean(selected)} onOpenChange={(o) => !o && setSelected(null)}>
        <DialogContent className="max-w-3xl">
          <DialogHeader>
            <DialogTitle>Violation Evidence &amp; Review — {selected?.plate}</DialogTitle>
            <DialogDescription>
              Simulated reference #{selected?.id} · {selected?.vehicle_type} · {selected?.speed_kmh} km/h
              (limit {selected?.speed_limit} km/h)
            </DialogDescription>
          </DialogHeader>

          {selected && (
            <div className="space-y-4">
              {selected.has_evidence && selected.id ? (
                <div className="space-y-3">
                  <div className="grid gap-3 sm:grid-cols-2">
                    <div className="rounded-lg border border-border bg-background p-2">
                      <div className="mb-1 text-[11px] text-fg-muted">Vehicle Crop</div>
                      <img
                        src={`/api/v1/fines/${selected.id}/evidence/vehicle.jpg`}
                        alt="Vehicle evidence crop"
                        className="max-h-48 w-full rounded object-contain"
                      />
                    </div>
                    <div className="rounded-lg border border-border bg-background p-2">
                      <div className="mb-1 text-[11px] text-fg-muted">Plate Crop</div>
                      <img
                        src={`/api/v1/fines/${selected.id}/evidence/plate.jpg`}
                        alt="License plate crop"
                        className="max-h-48 w-full rounded object-contain"
                      />
                    </div>
                  </div>
                  <div className="rounded-lg border border-border bg-background p-2">
                    <div className="mb-1 text-[11px] text-fg-muted">Full Context Frame</div>
                    <img
                      src={`/api/v1/fines/${selected.id}/evidence/frame.jpg`}
                      alt="Full traffic context frame"
                      className="max-h-72 w-full rounded object-contain"
                    />
                  </div>
                </div>
              ) : (
                <div className="rounded-lg border border-dashed border-border bg-secondary/30 p-6 text-center text-xs text-fg-muted">
                  Evidence images are unavailable for this record. Approval is disabled when mandatory evidence is missing.
                </div>
              )}

              {evidenceMeta && (
                <pre className="max-h-40 overflow-auto rounded-lg border border-border bg-background p-3 font-mono text-[11px] text-fg-secondary">
                  {JSON.stringify(evidenceMeta, null, 2)}
                </pre>
              )}

              {isAdmin && selected.id && (
                <div className="space-y-3 border-t border-border pt-4">
                  <div className="space-y-1.5">
                    <Label htmlFor="fineRemarks">Reviewer Remarks (optional)</Label>
                    <Input
                      id="fineRemarks"
                      value={remarks}
                      onChange={(e) => setRemarks(e.target.value)}
                      placeholder="Add verification note..."
                    />
                  </div>
                  <div className="flex flex-wrap justify-end gap-2">
                    {selected.status === "PENDING_REVIEW" && (
                      <>
                        <Button
                          variant="danger"
                          disabled={reviewMut.isPending}
                          onClick={() =>
                            reviewMut.mutate({ id: selected.id!, status: "DISMISSED", text: remarks })
                          }
                        >
                          Dismiss
                        </Button>
                        <Button
                          variant="success"
                          disabled={reviewMut.isPending || !selected.has_evidence}
                          onClick={() =>
                            reviewMut.mutate({ id: selected.id!, status: "APPROVED", text: remarks })
                          }
                        >
                          Approve Simulation
                        </Button>
                      </>
                    )}
                    {(selected.status === "APPROVED" ||
                      selected.status === "UNPAID" ||
                      selected.status === "DISPUTED") && (
                      <Button
                        variant="danger"
                        disabled={reviewMut.isPending}
                        onClick={() =>
                          reviewMut.mutate({ id: selected.id!, status: "DISMISSED", text: remarks })
                        }
                      >
                        Dismiss
                      </Button>
                    )}
                  </div>
                </div>
              )}
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}

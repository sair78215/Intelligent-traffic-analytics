import type {
  AdminUserRecord,
  AnalyticsOverview,
  AppMeta,
  AuthUser,
  DetectionLogRecord,
  FineRecord,
  JobConfigPayload,
  JobRecord,
  PlateRecord,
  SystemHealth,
} from "@/types/api";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(path, {
    credentials: "same-origin",
    ...init,
  });
  const contentType = res.headers.get("content-type") || "";
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    if (contentType.includes("application/json")) {
      const body = await res.json().catch(() => null);
      if (body && typeof body.detail === "string") detail = body.detail;
    }
    throw new ApiError(detail, res.status);
  }
  if (contentType.includes("application/json")) {
    return (await res.json()) as T;
  }
  return (await res.text()) as unknown as T;
}

export const api = {
  getMeta: () => request<AppMeta>("/api/v1/meta"),
  getMe: () => request<AuthUser>("/me"),
  login: (username: string, password: string) => {
    const fd = new FormData();
    fd.append("username", username);
    fd.append("password", password);
    return request<AuthUser & { message: string }>("/login", { method: "POST", body: fd });
  },
  logout: () => request<{ message: string }>("/logout", { method: "POST" }),

  getOverview: () => request<AnalyticsOverview>("/api/v1/analytics/overview"),
  listJobs: () => request<{ jobs: JobRecord[] }>("/api/v1/jobs"),
  getJob: (jobId: string) => request<JobRecord>(`/api/v1/jobs/${encodeURIComponent(jobId)}`),
  createJob: (file: File, config?: JobConfigPayload) => {
    const fd = new FormData();
    fd.append("file", file);
    if (config && Object.keys(config).length > 0) {
      fd.append("config_json", JSON.stringify(config));
    }
    return request<{ job_id: string; status: string; original_filename: string }>("/api/v1/jobs", {
      method: "POST",
      body: fd,
    });
  },
  deleteJob: (jobId: string) =>
    request<{ message: string; job_id: string; deleted_logs?: number }>(`/api/v1/jobs/${encodeURIComponent(jobId)}`, {
      method: "DELETE",
    }),
  deleteLog: (logId: number) =>
    request<{ message: string; log_id: number; deleted_job_id?: string | null }>(`/api/v1/logs/${logId}`, {
      method: "DELETE",
    }),

  listFines: () => request<{ fines: FineRecord[] }>("/api/v1/fines"),
  listPlates: () => request<{ plates: PlateRecord[] }>("/api/v1/plates"),
  listLogs: () => request<{ logs: DetectionLogRecord[] }>("/api/v1/logs"),
  getFineEvidenceMeta: (fineId: number) =>
    request<Record<string, unknown>>(`/api/v1/fines/${fineId}/evidence/metadata.json`),

  // Admin
  adminListUsers: () => request<{ users: AdminUserRecord[] }>("/admin/users"),
  adminCreateUser: (payload: { username: string; password: string; role: "user" | "admin" }) =>
    request<AdminUserRecord>("/admin/users", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  adminUpdateUser: (userId: number, payload: { is_active?: boolean; role?: "user" | "admin"; password?: string }) =>
    request<{ id: number; username: string; role: string; is_active: boolean }>(`/admin/users/${userId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  adminDeleteUser: (userId: number) =>
    request<{ message: string }>(`/admin/users/${userId}`, { method: "DELETE" }),
  adminListLogs: () => request<{ logs: DetectionLogRecord[] }>("/admin/logs"),
  adminListFines: () => request<{ fines: FineRecord[] }>("/admin/fines"),
  adminReviewFine: (fineId: number, status: string, remarks?: string) =>
    request<{ id: number; status: string; remarks: string; reviewed_by: string; reviewed_at: string }>(
      `/admin/fines/${fineId}`,
      {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status, remarks }),
      }
    ),
  adminGetSystemHealth: () => request<SystemHealth>("/admin/system-health"),
};

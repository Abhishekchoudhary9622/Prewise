import type {
  AnalyticsOverview,
  AuditLog,
  EvalRun,
  FollowUpJob,
  FunnelData,
  Lead,
  LeadDetailResponse,
  Meeting,
  ReviewTask,
  TimelineEvent,
} from "./types";

const RAW_API_BASE = (
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1"
)
  .trim()
  .replace(/\/+$/, "");
const API_BASE = RAW_API_BASE.endsWith("/api/v1")
  ? RAW_API_BASE
  : `${RAW_API_BASE}/api/v1`;

export class ApiError extends Error {
  status: number;
  correlationId?: string;
  constructor(message: string, status: number, correlationId?: string) {
    super(message);
    this.status = status;
    this.correlationId = correlationId;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    cache: "no-store",
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
  });
  const cid = res.headers.get("X-Correlation-ID") || undefined;
  if (!res.ok) {
    let msg = `API error ${res.status}`;
    try {
      const err = await res.json();
      msg = err.detail || err.title || msg;
    } catch {
      // ignore non-json error body
    }
    throw new ApiError(msg, res.status, cid);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () =>
    request<{
      status: string;
      storage_backend: string;
      model_provider: string;
      model_name: string;
      demo_auth_bypass: boolean;
    }>("/health/ready"),

  overview: () => request<AnalyticsOverview>("/analytics/overview"),
  funnel: () => request<FunnelData>("/analytics/funnel"),

  listLeads: (params?: {
    tier?: string;
    channel?: string;
    status?: string;
    search?: string;
    limit?: number;
  }) => {
    const qs = new URLSearchParams();
    if (params?.tier) qs.set("tier", params.tier);
    if (params?.channel) qs.set("channel", params.channel);
    if (params?.status) qs.set("status", params.status);
    if (params?.search) qs.set("search", params.search);
    if (params?.limit) qs.set("limit", String(params.limit));
    const q = qs.toString();
    return request<{ data: Lead[]; total: number }>(`/leads${q ? `?${q}` : ""}`);
  },

  leadDetail: (id: string) => request<LeadDetailResponse>(`/leads/${id}`),
  leadTimeline: (id: string) => request<{ lead_id: string; events: TimelineEvent[] }>(`/leads/${id}/timeline`),

  sendManualMessage: (id: string, body: string, channel: "email" | "instagram") =>
    request(`/leads/${id}/messages`, {
      method: "POST",
      body: JSON.stringify({ body, channel }),
    }),

  optOutLead: (id: string, reason = "operator_request") =>
    request<{ cancelled_jobs: number }>(`/leads/${id}/opt-out`, {
      method: "POST",
      body: JSON.stringify({ channel: "all", reason }),
    }),

  reprocessLead: (id: string) =>
    request(`/leads/${id}/reprocess`, { method: "POST" }),

  listReviews: (status?: string) =>
    request<{ data: ReviewTask[]; total: number }>(`/reviews${status ? `?status=${status}` : ""}`),

  approveReview: (taskId: string, edited_message?: string, reviewer_notes?: string) =>
    request(`/reviews/${taskId}/approve`, {
      method: "POST",
      body: JSON.stringify({ edited_message, reviewer_notes }),
    }),

  rejectReview: (taskId: string, reviewer_notes?: string) =>
    request(`/reviews/${taskId}/reject`, {
      method: "POST",
      body: JSON.stringify({ reviewer_notes }),
    }),

  overrideReview: (taskId: string, new_tier: "hot" | "warm" | "cold", override_reason: string) =>
    request(`/reviews/${taskId}/override`, {
      method: "POST",
      body: JSON.stringify({ new_tier, override_reason }),
    }),

  listMeetings: () => request<{ data: Meeting[]; total: number }>("/meetings"),
  proposeMeeting: (leadId: string) =>
    request<Meeting>(`/leads/${leadId}/meetings/propose`, {
      method: "POST",
      body: JSON.stringify({ allow_override: false }),
    }),
  confirmMeeting: (meetingId: string, slot_start: string, slot_end: string) =>
    request<Meeting>(`/meetings/${meetingId}/confirm`, {
      method: "POST",
      body: JSON.stringify({ slot_start, slot_end }),
    }),
  cancelMeeting: (meetingId: string) =>
    request<Meeting>(`/meetings/${meetingId}/cancel`, { method: "POST" }),

  auditLogs: (params?: { action?: string; actor_type?: string; limit?: number }) => {
    const qs = new URLSearchParams();
    if (params?.action) qs.set("action", params.action);
    if (params?.actor_type) qs.set("actor_type", params.actor_type);
    if (params?.limit) qs.set("limit", String(params.limit));
    const q = qs.toString();
    return request<{ data: AuditLog[]; total: number }>(`/audit-logs${q ? `?${q}` : ""}`);
  },

  dlq: () => request<{ inbound_events: Record<string, unknown>[]; follow_up_jobs: FollowUpJob[] }>("/jobs/dlq"),
  followUps: () => request<{ data: FollowUpJob[]; total: number }>("/follow-ups"),
  retryJob: (jobId: string) => request(`/follow-ups/${jobId}/retry`, { method: "POST" }),

  evalRuns: () => request<{ data: EvalRun[]; total: number }>("/evaluations/runs"),
  evalRun: (id: string) => request<EvalRun>(`/evaluations/runs/${encodeURIComponent(id)}`),
  compareEvals: (baseline: string, candidate: string) =>
    request<{ baseline: EvalRun; candidate: EvalRun; deltas: Record<string, number> }>(
      `/evaluations/compare?baseline=${encodeURIComponent(baseline)}&candidate=${encodeURIComponent(candidate)}`
    ),

  submitForm: (payload: {
    full_name: string;
    email: string;
    phone?: string;
    company_name?: string;
    role_title?: string;
    budget_hint?: string;
    timeline_hint?: string;
    message: string;
    submission_id?: string;
  }) =>
    request<Record<string, unknown>>("/forms/submit", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};

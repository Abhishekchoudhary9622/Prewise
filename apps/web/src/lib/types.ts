export type LeadTier = "hot" | "warm" | "cold" | "unscored";

export interface Lead {
  id: string;
  full_name: string | null;
  primary_email: string | null;
  primary_phone: string | null;
  company_name: string | null;
  status: string;
  current_tier: LeadTier;
  current_score: number | null;
  current_confidence: number | null;
  opt_out: boolean;
  opt_out_at: string | null;
  opt_out_reason: string | null;
  source_channel: "instagram" | "web_form";
  clarification_turns: number;
  is_synthetic: boolean;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface ScoreFactor {
  factor: string;
  points: number;
  max: number;
  value: string;
  evidence: string | null;
}

export interface LeadScore {
  id: string;
  rubric_version: string;
  total_score: number;
  tier: LeadTier;
  confidence: number;
  factor_breakdown: ScoreFactor[];
  confidence_breakdown: Record<string, unknown>;
  disqualifiers: string[];
  explanation: string;
  overridden_by?: string | null;
  override_reason?: string | null;
  created_at: string;
}

export interface QualificationRun {
  id: string;
  lead_id: string;
  status: string;
  prompt_version: string;
  prompt_hash: string;
  model_provider: string;
  model_name: string;
  extracted_fields: Record<string, unknown>;
  missing_fields: string[];
  evidence_quotes: Record<string, string>;
  evidence_grounding_ratio: number | null;
  injection_risk_score: number;
  injection_flags: string[];
  latency_ms: number;
  input_tokens: number;
  output_tokens: number;
  estimated_cost_usd: number;
  error_message: string | null;
  started_at: string;
}

export interface RoutingDecision {
  id: string;
  rule_version: string;
  route: string;
  reasons: string[];
  allowed_actions: string[];
  requires_human_review: boolean;
  blocked_by_opt_out: boolean;
  created_at: string;
}

export interface LeadMessage {
  id: string;
  channel: string;
  direction: "inbound" | "outbound";
  sender_type: "lead" | "system" | "human";
  body: string;
  delivery_status: string;
  prompt_version: string | null;
  created_at: string;
}

export interface ReviewTask {
  id: string;
  lead_id: string;
  lead?: Lead | null;
  task_type: string;
  status: string;
  priority: "high" | "normal" | "low";
  proposed_payload: {
    route?: string;
    tier?: string;
    score?: number;
    confidence?: number;
    draft_message?: string;
    draft_job_type?: string;
    reasons?: string[];
    injection_flags?: string[];
    policy_violations?: string[];
  };
  reviewer_id?: string | null;
  reviewer_notes?: string | null;
  sla_due_at?: string | null;
  created_at: string;
  resolved_at?: string | null;
}

export interface Meeting {
  id: string;
  lead_id: string;
  lead?: Lead | null;
  status: "proposed" | "confirmed" | "rescheduled" | "cancelled" | "completed";
  proposed_slots: { start: string; end: string; timezone: string }[];
  scheduled_start?: string | null;
  scheduled_end?: string | null;
  timezone: string;
  calendar_provider: string;
  external_booking_id?: string | null;
  booking_url?: string | null;
  handoff_brief?: string | null;
  created_at: string;
}

export interface FollowUpJob {
  id: string;
  lead_id: string;
  channel: string;
  job_type: string;
  status: string;
  attempts: number;
  max_attempts: number;
  last_error: string | null;
  payload: Record<string, unknown>;
  created_at: string;
  sent_at?: string | null;
}

export interface AuditLog {
  id: string;
  lead_id: string | null;
  actor_type: string;
  actor_id: string;
  action: string;
  entity_type: string;
  entity_id: string | null;
  before_state: Record<string, unknown> | null;
  after_state: Record<string, unknown> | null;
  correlation_id: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface AnalyticsOverview {
  total_leads: number;
  synthetic_leads: number;
  tier_counts: Record<string, number>;
  channel_counts: Record<string, number>;
  qualification_runs: number;
  median_latency_ms: number;
  avg_cost_usd: number;
  open_review_tasks: number;
  opt_out_count: number;
  dlq_count: number;
  sent_followups: number;
  meetings_proposed: number;
  meetings_confirmed: number;
  storage_backend: string;
  model_provider: string;
  model_name: string;
}

export interface FunnelData {
  stages: { stage: string; count: number }[];
}

export interface EvalCaseResult {
  id?: string;
  case_id: string;
  expected_tier: string;
  predicted_tier: string;
  expected_route: string;
  predicted_route: string;
  predicted_score: number | null;
  predicted_confidence: number | null;
  extraction_checks: Record<string, boolean>;
  tier_correct: boolean;
  route_correct: boolean;
  latency_ms: number;
  cost_usd: number;
  error_message?: string | null;
}

export interface EvalRun {
  id: string;
  name: string;
  dataset_version: string;
  total_cases: number;
  prompt_version: string;
  prompt_hash: string;
  model_provider: string;
  model_name: string;
  rubric_version: string;
  summary_metrics: {
    accuracy: number;
    macro_f1: number;
    hot_recall: number;
    extraction_accuracy: number;
    routing_correctness: number;
    safety_pass_rate: number;
    per_class: Record<string, { precision: number; recall: number; f1: number; support: number }>;
  };
  confusion_matrix: Record<string, Record<string, number>>;
  avg_latency_ms: number;
  p95_latency_ms: number;
  avg_cost_usd: number;
  created_at: string;
  case_results?: EvalCaseResult[];
}

export interface LeadDetailResponse {
  lead: Lead;
  latest_run: QualificationRun | null;
  latest_score: LeadScore | null;
  latest_routing: RoutingDecision | null;
  messages: LeadMessage[];
  open_review_task: ReviewTask | null;
  meetings: Meeting[];
  follow_up_jobs: FollowUpJob[];
}

export interface TimelineEvent {
  kind: string;
  ts: string;
  data: Record<string, unknown>;
}

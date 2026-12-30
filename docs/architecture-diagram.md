# Prewise LeadOS — Architecture & Workflow Diagrams

Visual and Mermaid diagrams generated from the implemented modules in `apps/api/src/leados/` and `apps/web/src/`.

![Prewise LeadOS System Architecture](assets/architecture.svg)

---

## 1. End-to-End System Architecture

```mermaid
flowchart TB
    subgraph Sources["Inbound Sources & Operators"]
        IG["Instagram Webhook (POST /api/v1/webhooks/instagram)"]
        WF["Website Form (POST /api/v1/forms/submit)"]
        UI["Next.js 15.5.31 UI (8 Routes)"]
    end

    subgraph Ingestion["Ingestion & Guardrail Entry"]
        AUTH["HMAC-SHA256 / Pydantic / Honeypot / Correlation ID"]
        IDEMP["Idempotency Gate (UNIQUE idempotency_key & provider_event_id)"]
        NORM["Normaliser & Identity Resolver (email / phone / instagram_id)"]
    end

    subgraph Graph["LangGraph Orchestration (LeadOSState)"]
        OPT["Gate 1: Deterministic Opt-Out Check"]
        ESC["Gate 1.5: Complaint & Human Request Check"]
        INJ["Gate 2: Prompt-Injection Scanner & XML Wrapper"]
        LLM["LLMProvider (Groq openai/gpt-oss-120b / OpenAI-Compat / Fake) + Repair Loop (max 2)"]
        GRD["Evidence Grounding Verifier (verbatim / overlap >= 0.75)"]
        SCORE["Deterministic Scoring Engine (rubric_v1 / rubric_v2) & Confidence"]
        ROUTE["Deterministic Routing Policy & State Transition Guard"]
        DRAFT["Constrained Draft (Clarify / Warm Follow-up / Hot Meeting Proposal)"]
        POL["Outbound Policy Validator"]
    end

    subgraph Persistence["CRM, Outbox & Audit (Supabase PostgreSQL / InMemory Store)"]
        CRM["leads, lead_identities, messages, qualification_runs, lead_scores, routing_decisions"]
        REV["review_tasks & workflow_checkpoints (HITL Queue)"]
        OUTBOX["follow_up_jobs (Transactional Outbox)"]
        MEET["meetings (Hot-Only Booking Workflow)"]
        AUDIT["audit_logs & opt_out_events (Append-Only DB Triggers)"]
        DLQ["DLQ (failed inbound_events & follow_up_jobs)"]
    end

    subgraph Execution["Delivery & Calendar Adapters"]
        WORKER["OutboxWorker (SKIP LOCKED + Gate 3 Opt-Out + Backoff/Jitter)"]
        MSG["ChannelAdapter (Mock / Resend)"]
        CAL["CalendarAdapter (Mock / Cal.com)"]
    end

    subgraph Eval["Evaluation Framework (eval/)"]
        HARNESS["evaluation.cli (--require-live, dataset_sha256, P/R/F1, Hot Recall)"]
        EVALDB["eval_runs & eval_case_results"]
    end

    IG --> AUTH
    WF --> AUTH
    AUTH --> IDEMP
    IDEMP -->|"duplicate"| DUP["HTTP 200 duplicate (0 LLM, 0 send)"]
    IDEMP -->|"new"| NORM --> OPT

    OPT -->|"opted out"| BLOCK["opt_out_blocked (cancel pending jobs)"] --> AUDIT
    OPT -->|"active"| ESC

    ESC -->|"complaint / human_requested"| REV
    ESC -->|"normal"| INJ

    INJ -->|"risk >= 0.85"| REV
    INJ -->|"safe / low-med"| LLM
    LLM -->|"invalid JSON / timeout & retries < 2"| LLM
    LLM -->|"retries exhausted"| REV
    LLM -->|"valid LeadExtraction"| GRD --> SCORE --> ROUTE

    ROUTE -->|"disqualified"| CRM
    ROUTE -->|"cold_nurture"| CRM
    ROUTE -->|"human_review"| REV
    ROUTE -->|"auto_clarify / auto_followup_warm / hot_meeting_workflow"| DRAFT --> POL

    POL -->|"policy_fail"| REV
    POL -->|"policy_pass"| OUTBOX
    ROUTE -->|"hot_meeting_workflow"| MEET

    CRM --> AUDIT
    REV -->|"Operator Approve / Reject / Override"| UI
    REV -->|"Approved draft (re-validated)"| OUTBOX
    OUTBOX --> WORKER
    WORKER -->|"Gate 3: opted out"| BLOCK
    WORKER -->|"transient error & attempts < max"| OUTBOX
    WORKER -->|"permanent / max attempts"| DLQ
    DLQ --> REV
    WORKER -->|"success"| MSG
    MEET --> CAL
    CRM --> UI
    AUDIT --> UI
    HARNESS --> EVALDB --> UI
    LLM -.->|"eval mode (persist=False)"| HARNESS
```

---

## 2. Lead Qualification Sequence (Hot Path vs. Safety Short-Circuit)

```mermaid
sequenceDiagram
    autonumber
    participant C as Inbound Channel
    participant API as FastAPI Ingestion
    participant DB as Store (Postgres / Memory)
    participant LG as LangGraph Workflow
    participant LLM as Groq / Fake Adapter
    participant W as OutboxWorker

    C->>API: POST webhook/form (HMAC / schema)
    API->>DB: Check UNIQUE idempotency_key
    alt Duplicate event
        DB-->>API: Existing event found
        API-->>C: 200 duplicate (0 LLM tokens, 0 sends)
    else New event
        API->>DB: Normalise & resolve canonical lead_id
        API->>LG: Invoke LeadOSState
        LG->>LG: Gate 1 (Opt-Out) -> Gate 1.5 (Escalation) -> Gate 2 (Injection)
        alt Safety triggered
            LG->>DB: Persist review_task / opt_out_blocked + audit_log
            LG-->>API: Short-circuit (0 LLM tokens, 0 auto-send)
        else Safe lead
            LG->>LLM: Structured extraction (XML-sandboxed user text)
            LLM-->>LG: LeadExtraction JSON (repair loop <= 2)
            LG->>LG: Evidence grounding + rubric_v1/v2 scoring + routing
            LG->>DB: Save score, route, draft, outbox job, meeting, audit_log
            LG-->>API: 202 Accepted (correlation_id)
            W->>DB: Claim job (SKIP LOCKED)
            W->>DB: Gate 3 re-check opt-out flag
            W->>C: Send message (or DLQ after max retries)
        end
    end
```

---

## 3. Failure & Recovery Paths

```mermaid
flowchart LR
    subgraph Failures["Failure Conditions"]
        F1["Invalid HMAC / Form Schema"]
        F2["Duplicate Webhook / Form"]
        F3["Malformed LLM JSON / Timeout"]
        F4["Prompt Injection / Outbound Policy Violation"]
        F5["Transient Outbox Delivery Error (429/5xx/timeout)"]
        F6["Permanent Outbox Error / Retries Exhausted"]
        F7["Database / Upstream Outage"]
        F8["Opt-Out Race After Job Queued"]
    end

    subgraph Handling["Deterministic Handling"]
        H1["RFC 9457 401 / 422 Problem Details"]
        H2["HTTP 200 status=duplicate (No-op)"]
        H3["Bounded Repair Loop (max 2) -> retry_exhausted Review Task"]
        H4["High-Priority HITL Review Task (0 auto-send)"]
        H5["status=retry_scheduled (Exponential Backoff + Jitter)"]
        H6["status=dlq + retry_exhausted Review Task + Admin Manual Retry"]
        H7["RFC 9457 503 with correlation_id (No Secret Leakage)"]
        H8["Gate 3 Check Blocks Send -> status=blocked_opt_out + Audit Log"]
    end

    F1 --> H1
    F2 --> H2
    F3 --> H3
    F4 --> H4
    F5 --> H5
    F6 --> H6
    F7 --> H7
    F8 --> H8
```

---

## 4. Allowed Lead Status State Transitions (`routing/transitions.py`)

```mermaid
stateDiagram-v2
    [*] --> new
    new --> qualifying
    new --> awaiting_review
    new --> disqualified
    new --> opted_out
    qualifying --> awaiting_clarification
    qualifying --> awaiting_review
    qualifying --> qualified_hot
    qualifying --> qualified_warm
    qualifying --> cold_nurture
    qualifying --> meeting_proposed
    qualifying --> disqualified
    qualifying --> opted_out
    awaiting_clarification --> qualifying
    awaiting_clarification --> awaiting_review
    awaiting_clarification --> qualified_hot
    awaiting_clarification --> qualified_warm
    awaiting_clarification --> cold_nurture
    awaiting_clarification --> meeting_proposed
    awaiting_clarification --> opted_out
    awaiting_review --> qualified_hot
    awaiting_review --> qualified_warm
    awaiting_review --> cold_nurture
    awaiting_review --> meeting_proposed
    awaiting_review --> disqualified
    awaiting_review --> archived
    awaiting_review --> opted_out
    qualified_hot --> meeting_proposed
    qualified_hot --> meeting_confirmed
    qualified_hot --> opted_out
    meeting_proposed --> meeting_confirmed
    meeting_proposed --> opted_out
    meeting_confirmed --> opted_out
    opted_out --> [*]
```

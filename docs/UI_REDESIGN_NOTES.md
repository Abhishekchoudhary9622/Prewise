# Prewise LeadOS — UI Redesign Notes

## 1. Design Direction & Reference Translation
Inspired by the editorial discipline of modern AI operations products (referencing `https://parsewave.ai/` for visual language only — **no** cloned logos, illustrations, text, or exact page layouts):

- **Color Palette (`apps/web/src/app/globals.css`, `tailwind.config.ts`):**
  - Light theme (default): Warm Alabaster canvas (`#F1F0EC`), Paper White surfaces (`#FFFFFF`), Stone subtle surface (`#E8E6E0`), Hairline borders (`#DDDAD2` / `#C6C2B8`), Deep Charcoal ink (`#171917`).
  - Embedded **Deep Charcoal Analytics Panels** (`#171917` / `#202320` with faint `28px` `.panel-grid-bg` rule pattern) inside the light workspace for Overview telemetry, Lead Detail score panel, Evaluations benchmark hero, expanded Audit payloads, and Intake Result panel.
  - Selective **Lime Accent (`#B6F23A`, ink `#171917`)**: reserved strictly for primary CTAs, Hot tier indicators, key chart bars, active focus rings, and key metric highlights.
  - Optional **Dark Theme**: `#111311` canvas, `#171917` card, `#0C0E0C` panel, `#282C28` hairline borders, `#F1F0EC` ink, `#B6F23A` lime.
- **Typography:**
  - Editorial sans-serif stack (`"Space Grotesk", "Inter", system-ui`) with tight `-0.03em` display tracking.
  - Monospace stack (`"JetBrains Mono", "IBM Plex Mono", ui-monospace`) for `[ SECTION / LABEL ]` eyebrows, IDs, timestamps, scores, axis ticks, logs, and status pills.
  - System-safe stacks avoid build-time font-fetch failures in offline/CI environments while preserving crisp hierarchy.
- **Geometry & Restraint:** `3px`–`4px` subtle corners (`rounded-control`, `rounded-panel`), `1px` hairline rules and horizontal dividers, zero heavy shadows, zero glassmorphism, zero neon gradients, zero nested card soup.

## 2. Components & Routes Updated (Zero Backend Changes)
- **Design Tokens & Primitives:**
  - `apps/web/tailwind.config.ts`, `apps/web/src/app/globals.css`
  - `apps/web/src/components/shared/StatusBadge.tsx` (`TierBadge` with Hot=lime dot on charcoal, Warm=muted amber, Cold=stone grey; `StatusPill`; `Eyebrow`)
  - `apps/web/src/components/shared/EmptyState.tsx` (`EmptyState`, `ErrorBanner`)
  - `apps/web/src/lib/types.ts`, `apps/web/src/lib/api.ts` (added `EvalCaseResult` and `api.evalRun(id)` matching existing backend endpoint `GET /api/v1/evaluations/runs/{id}`)
- **App Shell:** `apps/web/src/components/layout/AppShell.tsx`
  - `PREWISE / LeadOS` wordmark, numbered sidebar (`01`–`07`), bottom technical dock (system health dot, env label, operator badge, theme toggle), dynamic header breadcrumbs, `⌘K` dark command palette with Enter-key jump, mobile quick nav strip.
- **All 8 Routes Redesigned:**
  1. `/` (`src/app/page.tsx`) — Command Centre: KPI hairline strip (real backend metrics), embedded dark charcoal analytics panel (tier histogram + funnel), recent lead activity, attention queue, latest executions.
  2. `/leads` (`src/app/leads/page.tsx`) — Editorial CRM table with monospace short IDs, channel filter, search, square tier tabs, inline score micro-bars.
  3. `/leads/[id]` (`src/app/leads/[id]/page.tsx`) — Lead Intelligence Workspace: dark primary score panel, structured Evidence Grid distinguishing **Verified** signals (with verbatim lime-bordered quotes) from **Unknown** fields, conversation thread, and timeline.
  4. `/reviews` (`src/app/reviews/page.tsx`) — Split master-detail Human Review Queue showing original inbound message (fetched live via `api.leadDetail`), risk flags, recommendations, Approve / Reject / Audited Tier Override controls.
  5. `/meetings` (`src/app/meetings/page.tsx`) — Clean policy-gated meeting cards with handoff briefs, UTC slot confirmation, cancellation, and dark confirmed strip.
  6. `/evaluations` (`src/app/evaluations/page.tsx`) — Dark benchmark hero with explicit `OFFLINE · FAKE ADAPTER` / `LIVE · GROQ INFERENCE` badge, Recharts histogram, 3×3 confusion matrix, run ledger, and expandable **case-level results table**.
  7. `/audit` (`src/app/audit/page.tsx`) — Technical monospace audit ledger with actor/action filters, DLQ retry banner, and inline expandable dark JSON payload inspector.
  8. `/intake` (`src/app/intake/page.tsx`) — Numbered 6-step workflow (`01 SOURCE` → `06 RESULT`), 5 presets (incl. Complaint / Human Request), form validation, and dark pipeline result panel.

## 3. Preserved Functionality
- Zero changes to backend logic, FastAPI contracts, database migrations, scoring weights, rubrics (`rubric_v1`/`rubric_v2`), routing rules, auth/RBAC, or evaluation datasets/artifacts.
- No fake charts or hardcoded metrics arrays.

## 4. Known Limitations
- **ESLint:** `eslint-config-next` is not installed in `apps/web` (only `tsc --noEmit` and `next build` run).
- **Interactive Chrome visual verification:** Pending Chrome remote debugging enablement on this host (`DevToolsActivePort` unavailable); all routes and compiled CSS are verified via `next build` and HTTP `200` smoke checks.
- **Note on `next start`:** Because `next.config.ts` sets `output: "standalone"`, `next start` logs a non-blocking standalone notice; use `node .next/standalone/server.js` for standalone prod serving or `npm run dev` locally.

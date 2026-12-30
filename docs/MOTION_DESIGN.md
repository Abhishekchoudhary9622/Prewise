# Prewise LeadOS — Motion Design System

A lightweight, **CSS-first** motion-design layer built on top of the Parsewave-inspired Prewise LeadOS design system. Zero heavy animation dependencies added; every value displayed remains real backend data.

---

## 1. Visual Textures & Signature Identity (`apps/web/src/app/globals.css`)

| Texture / Class | Implementation | Opacity / Feel |
|---|---|---|
| `.grain-overlay` | Fixed inline SVG `feTurbulence` data URI (`pointer-events: none`) | `0.028` opacity — tactile editorial paper feel |
| `.dot-matrix-bg` | CSS `radial-gradient` halftone dot matrix (`14px` pitch) | Restrained monochrome |
| `.panel-grid-bg` + `.panel-grid-animated` | Fine `28px` hairline grid drifting via `grid-drift` (`32s linear infinite`) | Almost imperceptible depth inside dark `#171917` panels |
| `StippleField` | Inline SVG halftone constellation (`17` dots, `3` lime `#B6F23A`, `aria-hidden="true"`) | Soft `stipple-breathe` CSS opacity cycle (`3.4s–5.2s`) |

## 2. Reusable Motion Primitives (`apps/web/src/components/motion/`)

| Component | Purpose | Performance & Safety |
|---|---|---|
| **`Reveal.tsx`** | Once-only `IntersectionObserver` fade-up reveal (`10px` Y offset, configurable `delay` ms) | Disconnects immediately after first intersect (never restarts on scroll); renders visible instantly under `prefers-reduced-motion` or missing `IntersectionObserver`. |
| **`CountUp.tsx`** | Animates real numeric metrics from `0` → exact target (`easeOutCubic`, `620ms`) once on first visibility | Never invents numbers; snaps instantly to exact value under `prefers-reduced-motion` or when target is `0`. |
| **`SpotlightPanel.tsx`** | Dark `#171917` analytics container with slow grid drift + cursor-following radial lime highlight (`rgba(182,242,58,0.065)`) | Driven purely by CSS variables (`--spot-x`, `--spot-y`, `--spot-opacity`); ignores touch pointers (`e.pointerType !== "mouse"`), hidden via `@media (hover: none), (pointer: coarse)` and `prefers-reduced-motion`. |
| **`StippleField.tsx`** | Minimal editorial halftone dot illustration in Overview header | Zero JavaScript animation loop. |

## 3. Micro-Interactions & Component Behaviour

- **Navigation & Shell (`AppShell.tsx`):** Route container keys on `pathname` for a subtle `260ms` `animate-content-in` transition; command palette enters via `animate-cmd-in` (`170ms`, `-8px` + `scale(0.985) → 1`); `+ Simulate` button uses `.cta-arrow-x` glide; buttons globally apply tactile `scale(0.985)` press feedback.
- **Links:** `.link-underline` draws a `1px` underline left-to-right via `scaleX(0 → 1)`; `.cta-arrow` nudges diagonal arrows `(+2px, -1px)`.
- **Overview (`/`):** Staggered `Reveal` (`0ms` header + `StippleField` → `70ms` KPI strip with `CountUp` and subtle `animate-lime-pulse` ring on `HOT LEADS` → `140ms` `SpotlightPanel` charts with Recharts bar animation → `200ms` activity/attention/execution panels).
- **Lead Intelligence (`/leads/[id]`):** `SpotlightPanel` dark score hero with `CountUp` exact score & confidence, `.bar-fill` animated confidence meter (`680ms`), staggered `Reveal` on Evidence grid and Timeline.
- **Evaluations (`/evaluations`):** `SpotlightPanel` hero with `CountUp` metrics, animated Recharts bar histogram, staggered `animate-matrix-cell` confusion matrix cells (`45ms` per cell + subtle hover scale), `Reveal` on Run Ledger & Case-Level table.
- **Intake Simulator (`/intake`):** Smooth `.bar-fill` lime progress line across `01 SOURCE` → `06 RESULT`, pulsing active dot while submitting, `SpotlightPanel` result transition with `CountUp` score (never fakes success on HTTP error).

## 4. Accessibility & Reduced Motion

- **Global `@media (prefers-reduced-motion: reduce)` rule** in `globals.css`:
  - Clamps all `animation-duration` / `transition-duration` to `0.01ms`.
  - Disables `.panel-grid-animated` and `.animate-lime-pulse`.
  - Forces `[data-reveal]` to `opacity: 1; transform: none`.
  - Hides `.spotlight-panel::before`.
- **Keyboard focus:** Crisp `2px` `#B6F23A` `:focus-visible` outline preserved globally.
- **Touch devices:** Pointer spotlight hidden via `@media (hover: none), (pointer: coarse)`.
- **Zero layout shifts:** All animations use `opacity`, `transform`, `width` (inside fixed-height tracks), and `background-position`.

## 5. Verification Status
- `tsc --noEmit`: verified (`0` errors)
- `next build`: verified (`0` warnings/errors)
- Live HTTP route checks (`/`..`/intake`, `/leads/[id]`, CSS): verified (`HTTP 200`)
- Interactive Chrome reduced-motion / cursor spotlight check: pending Chrome remote debugging access on this host (not claimed as visually verified).
- Backend contracts, scoring rules, datasets, and evaluation artifacts: completely untouched.

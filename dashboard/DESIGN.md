# DESIGN.md — Research Assistant Dashboard

**Reference: Linear (primary) + Vercel (secondary) — chosen because an agent run-replay tool is an _observability_ surface: it must read like a developer's command deck (a quiet near-black canvas where a single accent acts as a status light), and Linear is the canonical expression of that aesthetic, with Vercel's hairline-border, near-monochrome discipline keeping the layout honest.**

> Distilled from the Refero Styles design systems for Linear (`linear.app`) and Vercel (`vercel.com`). We take the _vibe_ — rationed accent, tight type, border-defined elevation — never pixel-for-pixel copy, never a logo or brand name.

---

## Palette

The dashboard ships **two themes from the same token contract**: a default
**Light** ("Daylight deck") and an opt-in **Dark** ("Midnight deck"). Every
component styles itself only through CSS variables (`--bg`, `--surface`,
`--text`, `--accent`, the four semantics, …); the two themes are pure value
swaps, so no component code branches on theme. Both obey the same rules:
a near-monochrome neutral ladder, **one rationed indigo accent**, semantic
status colors used for status only, hairline-border elevation, no gradients
on surfaces.

### Light — "Daylight deck" (default)

Not an inversion of dark — a re-derived daylight palette. The canvas is a
**warm paper** (`#fbfbfa`), not pure white, so cards (`#ffffff`) read as a
gentle elevation _above_ the page rather than merging with it. The neutral
ladder climbs in lightness (paper → card → well), elevation is defined by a
hairline border plus one **soft, low-opacity shadow** (dark mode leans on
border alone). The indigo accent is **deepened to `#4b4fc4`** so links, active
states and the brand mark clear WCAG-AA on white (≈6.5:1, vs the lighter
`#5e6ad2` which would fail on a light surface). Semantic colors are darkened to
their AA-on-light variants. Verified contrast: primary text 16:1, secondary
text 5.8–6.4:1, accent 6.5:1, all four semantics ≥4.6:1 on every surface.

| Token | Hex | Role |
|-------|-----|------|
| `--bg` Paper | `#fbfbfa` | Page background, lightest canvas |
| `--surface` White | `#ffffff` | Nav bar, card base (elevation 1) |
| `--surface-2` Mist | `#f4f4f3` | Tool-I/O wells, deep cards, inputs |
| `--border` Cloud | `#e7e7e4` | Hairline borders, dividers |
| `--border-strong` Ash | `#d4d4d0` | Hover borders, active separators |
| `--muted` Stone | `#8a8d92` | Disabled / placeholder / low-emphasis (UI ≥3:1) |
| `--text-dim` Graphite | `#5b5f66` | Secondary text, captions, icon strokes (AA) |
| `--text` Ink | `#1c1d1f` | Primary text (near-ink, not pure black) |
| `--accent` Indigo | `#4b4fc4` | THE interactive accent — deepened for AA on white. Rationed. |
| `--accent-soft` | `rgba(75,79,196,.08)` | Accent wash for active node / selected row |
| `--on-accent` | `#ffffff` | Text/icon on a filled accent button |

**Semantic — AA-safe on light surfaces:**
| Token | Hex | Use |
|-------|-----|-----|
| `--ok` | `#1a7f37` | `completed`, successful observation |
| `--warn` | `#8a5a00` | `needs_review`, recovery events |
| `--err` | `#c4291f` | `failed`, tool/circuit errors |
| `--info` | `#0b7285` | neutral info chips |

### Dark — "Midnight deck" (opt-in)

A monochrome cool-gray ladder on near-black, elevation by border + one faint shadow.

| Token            | Hex       | Role |
|------------------|-----------|------|
| `--bg` Onyx      | `#08090a` | Page background, deepest canvas |
| `--surface` Charcoal | `#0f1011` | Nav bar, card base (elevation 1) |
| `--surface-2` Obsidian | `#161718` | Deep cards, tool-I/O wells, modals |
| `--border` Graphite | `#23252a` | Hairline borders, dividers, card inset edges |
| `--border-strong` Iron | `#323334` | Hover borders, active separators |
| `--muted` Slate  | `#62666d` | Disabled / placeholder / low-emphasis |
| `--text-dim` Fog | `#8a8f98` | Secondary text, captions, metadata, icon strokes |
| `--text` Snow    | `#f7f8f8` | Primary text |
| `--accent` Indigo | `#5e6ad2` | THE interactive accent — links, active states, focus rings, brand mark. Rationed. |
| `--accent-soft`  | `#5e6ad21f` | Accent wash for active timeline node / selected row |

**Semantic (status & recovery only — never decorative):**
| Token | Hex | Use |
|-------|-----|-----|
| `--ok` Emerald | `#3fb950` | `completed`, successful observation |
| `--warn` Amber | `#d29922` | `needs_review`, recovery events |
| `--err` Crimson | `#f85149` | `failed`, tool/circuit errors |
| `--info` Cyan | `#39c5cf` | neutral info chips |

### Theming mechanics

- **Default is Light.** `:root` holds the light values; `:root[data-theme="dark"]`
  holds dark. A user with no stored choice on an OS set to dark is served dark
  via `@media (prefers-color-scheme: dark)` scoped to `:root:not([data-theme])`.
- **No flash.** A tiny inline script (`THEME_INIT_SCRIPT`, in `lib/theme.tsx`)
  sets `data-theme` on `<html>` before first paint, reading `localStorage`
  (`ra-theme`) then the OS preference.
- **Toggle.** A `Sun`/`Moon` lucide toggle in the top nav (`components/ThemeToggle.tsx`)
  flips and **persists** the choice; `body` cross-fades color/background over 200ms.
- **`prefers-reduced-motion`** disables the looping pulses and transitions.

## Typography

- **UI family:** `Inter` (Google Fonts) — fallback `ui-sans-serif, system-ui`. Linear's voice lives in the **400 / 510 / 590** weight split; we map 510→`font-medium`(500), 590→`font-semibold`(600). Never ≥700.
- **Mono family:** `JetBrains Mono` (substitute for Berkeley Mono) — for ALL tool inputs/outputs, run IDs, code blocks, keyboard hints. Its presence signals "this is a tool, not a marketing page."
- **Negative tracking, scaling with size** (never positive on display type):
  - H1 32px / lh 1.2 / `-0.012em` / weight 600
  - H2 20px / lh 1.4 / `-0.011em` / weight 600
  - H3 16px / lh 1.5 / `-0.01em` / weight 590
  - Body 14px / lh 1.6 / `-0.006em` / weight 400
  - Caption 12px / lh 1.4 / weight 400 / `--text-dim`
  - Mono 13px / lh 1.5 / `-0.015em`

## Spacing

- **Scale:** strict 4 / 8 px grid (4, 8, 12, 16, 24, 32, 48, 64).
- **Radius:** cards `12px`, buttons/inputs/nav `8px`, badges `4px`, pills `9999px`.
- **Gaps:** element gap `8–12px`; section gap `32–48px`.
- **Padding:** card `20–24px`; page gutter `24px`; max content width `1200px`.
- **Elevation = border + faint shadow**, never fill alone. Dark leans on the border (`0 1px 2px rgba(0,0,0,.4)`); light adds a soft, low-opacity ambient shadow (`--shadow-1`) so white cards lift off the paper. One soft shadow tier only.

## Components

- **Top nav** — 56px, Charcoal, hairline bottom border, brand mark (Indigo bot glyph) left, run-selector + "Live/Replay" status chip right. Sticky.
- **Run header card** — task as H1, then a row of mono chips: `status`, `model`, `duration`, `tokens`, `tools`, `recoveries`. Status chip uses semantic color at 12% bg + full-color text + dot.
- **Timeline** — vertical rail (`--border`) on the left; each step is a node (colored dot by type) + a card. Active/replaying node gets an Indigo ring + `--accent-soft` row wash. Past steps full opacity, future steps `opacity-40` until replay reaches them.
- **Step card** — left: lucide icon in a 28px rounded square tinted by type (Brain=thought, Wrench=tool_call, Eye=observation, ShieldAlert=recovery, FileCheck=answer). Title (510), optional caption (Fog), body.
- **Tool-call card** — header `web_search` in mono + a Cyan "input" badge; body is a mono well (Obsidian, inset border) showing pretty-printed JSON input; observation rendered as a sibling mono well with an Emerald/Crimson "output" badge and a duration caption.
- **Recovery card** — Amber left border + ShieldAlert icon; a small `LAYER · retry|fallback|circuit_breaker|validator|human` mono badge; detail in Fog. This is the star of the show — recovery must look _designed_, not like an error.
- **Thought/observation block** — thought in body sans; observation in the mono well.
- **Code / tool-I/O well** — Obsidian bg, `1px --border`, 12px radius, JetBrains Mono 13px, horizontal scroll, copy-on-hover.
- **Final report** — rendered Markdown in a wide reading column; H/list/code styled per this doc.
- **Replay controls** — play/pause, restart, step-forward, speed (1×/2×/4×), scrubber. Pill buttons, Indigo when active.
- **States** — empty (no trace selected → centered hint), loading (skeleton shimmer in grays), error (Crimson card), end-of-replay (subtle "replay complete" chip). Never raw.

## Dos
1. Ration `--accent` Indigo — interactive/active only; one primary action per view. Status uses semantic colors, not Indigo.
2. Use mono (`JetBrains Mono`) for every tool input/output, ID, and code fragment — it is the technical voice.
3. Define elevation with hairline borders + one faint shadow; surfaces step canvas → card → well (Onyx → Charcoal → Obsidian in dark; Paper → White → Mist in light).
4. Keep tracking tight and negative; lean on weight 510/590 for emphasis, never ≥700.
5. Give every interactive element a hover + focus-visible state (Indigo ring), and animate transitions ≤200ms ease-out.
6. Make recovery events feel first-class and legible — they are the product's thesis.

## Donts
1. Don't introduce new accent hues — Indigo + the four semantic colors, nothing else.
2. Don't use gradients or heavy shadows on cards; no glassmorphism.
3. Don't use emoji as icons — `lucide-react` only.
4. Don't put body/heading type at weight ≥700, and never use positive letter-spacing on display sizes.
5. Don't fill cards with bright color — they stay on the neutral `--surface`/`--surface-2` step, edges defined by border.
6. Don't hardcode hex in components — read every color from a token so both themes stay in sync; don't ship a light color that fails AA (the deepened `--accent` and darkened semantics exist for exactly this).

## Vibe
A mission-control for an autonomous agent — by day or by night. The screen is calm and almost monochrome, so the eye follows the _run_: a thought lights up, a tool fires, an observation lands, and when something goes wrong a single amber status-light marks the recovery — never alarming, always in control. **Light is the default "daylight deck"** — a clean, confident, paper-and-ink reading surface that feels at home in a portfolio review; **dark is the "midnight deck"** for the same flight-recorder calm after hours. Both should feel precise, technical, and quietly confident.

— Paul-Émile Chenal

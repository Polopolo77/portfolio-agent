# BUILD PROMPT — Portfolio AI Agent (Research Assistant)

You are an autonomous senior AI engineer. Build, test, and deploy this project end-to-end in one run. Read `CLAUDE.md` first. Keys are in `.env.local`. Do NOT ask questions — decide and ship.

## Goal
An autonomous **Research Assistant agent built from scratch** (NO LangChain/LangGraph) with a hand-coded ReAct loop, real tool-calling, 5-layer error recovery, and persistent memory — plus a Next.js dashboard that replays agent runs and is deployable on Vercel without the Python backend running.

## Repo structure
- `backend/` — Python 3.11 FastAPI agent service.
- `dashboard/` — Next.js 16 + TS + Tailwind UI (the only part deployed to Vercel).

## Backend (`backend/`)
- Pure-Python ReAct loop calling Anthropic `claude-sonnet-4-6` with tool-use (fallback `claude-haiku-4-5`, then OpenRouter).
- Tools (each a typed function + JSON schema): `web_search` (DuckDuckGo via `duckduckgo-search` / `ddgs`, free, no key), `read_file`, `run_python` (sandboxed `exec` with timeout + restricted builtins), `write_report`.
- **5-layer recovery**: (1) per-call retry with exponential backoff, (2) provider fallback chain, (3) circuit breaker per tool (open after N failures), (4) output validator (re-prompt the model if tool output/schema invalid), (5) human-in-the-loop escape (flag run as needs-review and stop cleanly).
- Persistent memory in SQLite: every run, step, thought, tool call, observation persisted; resumable.
- FastAPI endpoints: `POST /run` (start research task, SSE stream of steps), `GET /runs`, `GET /runs/{id}` (full trace).
- Export each completed run's trace to `dashboard/public/traces/*.json` so the UI can replay without the backend.
- `pytest` tests for: ReAct loop control flow (mock LLM), circuit breaker, retry/backoff, tool schema validation. Must pass.
- `Dockerfile` + `docker-compose.yml` to run the backend locally.

## Dashboard (`dashboard/`)
- Next.js 16 App Router, Tailwind, TS strict.
- **Demo mode without backend**: read committed `public/traces/*.json` and replay an agent run step-by-step (thought → tool call → observation → answer), with a timeline, tool-call inspector, and the final report rendered as Markdown.
- If `NEXT_PUBLIC_BACKEND_URL` is set, allow live runs against the FastAPI backend; otherwise stay in replay/demo mode.
- `npm run build` must pass.

## Deliverables
- `README.md` (English): architecture, the 5 recovery layers explained, how to run backend (Docker) + dashboard, live Vercel link, why no LangChain.
- `DECISIONS.md`: justify from-scratch design, recovery strategy, memory schema.

## DESIGN — mandatory reflection BEFORE coding the dashboard (Refero Styles)
A portfolio for AI-engineering job applications must look *exceptional*. Before writing the dashboard UI, do real design reflection: decide which well-known site's design system to emulate, then distill it into `dashboard/DESIGN.md` you obey for every component. A generic Tailwind look undersells the work.

**Source — Refero Styles** (https://styles.refero.design), curated design systems from 1290+ well-known sites, public JSON API (no auth):
- `GET /api/styles?limit=100` (+ `&cursor=<id>`) → list: `siteName`, `url`, `colorScheme`, `thumbnailUrl`, `colors[]`
- `GET /api/styles/<uuid>` → full detail: `designSystem.{dos, donts, colors, typography, spacing, components, description, theme, layout, northStar}`

**Procedure (≤ 5 API calls total per run):**
1. `curl -sL "https://styles.refero.design/api/styles?limit=100" > /tmp/refero-list.json` (1 call).
2. Reason about which aesthetic fits THIS project, then pick 2–3 reference styles. For an agent run-replay dashboard (timeline, tool-call inspector, traces), prioritize a **developer-tool / observability aesthetic**: Linear, Cursor, Vercel, Railway, Braintrust. Justify the choice in one sentence in DESIGN.md.
3. Fetch each chosen style's detail (2–3 calls, `sleep 1` between): `curl -sL "https://styles.refero.design/api/styles/<uuid>" > /tmp/refero-<uuid>.json`.
4. Write `dashboard/DESIGN.md` distilling: a top line `Reference: <siteName(s)> — chosen because <reason>`, then **Palette** (4–6 named hex + role), **Typography** (1–2 families w/ fallback; H1/H2/body, line-height, letter-spacing; a mono for tool I/O), **Spacing** (radius, element & section gaps, padding), **Components** (timeline step, tool-call card, thought/observation block, code block, nav), **Dos** (4–6), **Donts** (3–5), **Vibe** (2–3 sentences).
5. Obey `DESIGN.md` religiously — re-read it before EVERY component. This is what separates generic Tailwind from a UI that *transpires* a style.

**Polish bar (non-negotiable):** consistent 4/8px spacing scale, real type hierarchy, hover/focus states everywhere, subtle transitions, designed empty/loading/error/replay states (never raw), responsive to mobile, WCAG-AA contrast, favicon + page title, real icon set (`lucide-react`) — no emoji-as-icons, mono font for tool inputs/outputs.

**Ethics:** ≤ 5 API calls/run, no persistent cache, take the *vibe* — never copy pixel-perfect or lift a brand's logo/name. UI copy in **English**.

## Build & deploy steps
1. Backend: create venv, `pip install fastapi uvicorn anthropic ddgs pytest httpx`, implement, `pytest` until green. Generate 2–3 sample traces into `dashboard/public/traces/`.
2. Dashboard: scaffold Next.js (non-interactive), implement replay UI, `npm install`, `npm run build` until green.
3. Deploy dashboard:
   `cd dashboard && vercel --prod --yes` (project name portfolio-agent).
   Add env if needed (`NEXT_PUBLIC_BACKEND_URL` optional). Redeploy if env added.
4. Capture deployment URL.

## AUTHORSHIP — Paul-Émile Chenal (mandatory, in every project)
This is Paul-Émile Chenal's portfolio: his authorship must be visible and consistent across the repo (backend + dashboard).
- `package.json` (dashboard) and `pyproject.toml`/setup metadata (backend): author = `Paul-Émile Chenal`.
- `README.md`: a "Built by **Paul-Émile Chenal**" line near the top, and an Author section at the bottom (GitHub / LinkedIn / email placeholders ok).
- `dashboard/DESIGN.md` and `DECISIONS.md`: signed `— Paul-Émile Chenal` at the end.
- Dashboard UI: a footer on every page reading "Built by Paul-Émile Chenal", plus Next.js `metadata` with `authors: [{ name: 'Paul-Émile Chenal' }]` and `<meta name="author" content="Paul-Émile Chenal">`.
- `LICENSE`: MIT, `Copyright (c) 2026 Paul-Émile Chenal`.
- Git commits authored as Paul-Émile Chenal.

## BUILD LOOP & VERIFICATION PROTOCOL (critical — do not skip)
This routine runs unattended. Treat every command's exit code as a signal and loop until green. Never declare success without verifying. NOTE: this is the BUILD-PROCESS loop — distinct from the agent's own 5-layer runtime recovery, which is a product feature you must still implement.

1. **Iterative fix loop (bounded).** For each gate (`pip install` + `pytest` for the backend, `npm install` + `npm run build` for the dashboard): run it, read the FULL error, diagnose root cause (hypothesis → smallest fix), re-run. Repeat up to **8 attempts per gate**. If still red after 8, stub the failing unit (skip that test / simplify that feature) so it goes green — log what you stubbed and why. The dashboard build MUST end green; if the Python backend can't be made green, stub its tests but ensure the dashboard still builds and replays committed sample traces.
2. **Graceful degradation over total failure.** A deployed dashboard with 80% of features beats a perfect one that never deploys. Cut scope rather than fail. Always reach a deployable state for `dashboard/`.
3. **Deploy with retry.** From `dashboard/`, run the Vercel deploy; if it fails, read the error, fix, retry up to **5 times**. If a project-link prompt blocks, run `vercel link --yes` first.
4. **Post-deploy verification gate (mandatory).** Capture the production URL and verify: `curl -s -o /dev/null -w "%{http_code}" <URL>` must be `200`. Then `curl -s <URL> | head -c 2000` and confirm it is the real app, NOT a Vercel error page. If broken, read `vercel logs <URL>`, fix, redeploy. Do NOT log SUCCESS until the URL returns a healthy page that can replay a committed trace.
5. **Definition of Done (ALL true before logging SUCCESS):** dashboard `npm run build` exits 0 · backend `pytest` exits 0 (or stubbed-and-logged) · at least 2 sample traces committed in `dashboard/public/traces/` · Vercel URL verified 200 + healthy page (curl) · `README.md` + `DECISIONS.md` exist and are non-trivial · `build.log` written.
6. **Honest logging.** Only write `STATUS: SUCCESS` + URL if the gate in #4 passed. Otherwise `STATUS: PARTIAL`/`FAILED` with which DoD items passed/failed, the last real error, and anything stubbed. Never claim a URL you didn't curl-verify.

## Logging
Append a full report to `build.log` at repo root: timestamp, `STATUS:` line (SUCCESS/PARTIAL/FAILED per the protocol above), backend pytest result, dashboard build result, sample traces generated, the curl-verified live Vercel URL (or the exact error), and anything stubbed/degraded. Always write build.log even on failure.

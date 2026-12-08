# QUERYVERSE AI — frontend redesign progress

Frontend-only redesign of the Autonomous Data Analyst web app. **No backend, API, payload or auth change.** Every screen reads the
existing endpoints; nothing shown as system information is hardcoded.

## Phase 1 — Audit ✅
- Stack: React 18.3 · TS strict · Vite 6 · Tailwind 3 (shared token preset) · TanStack Query 5 · React Router 6 · Framer Motion 11 · Recharts 2.
- Backend contract preserved (unchanged calls in `src/services/api.ts`):
  - auth: login, logout, me (cookie session + in-memory CSRF token, 401 → sign-in)
  - conversations: list, create, rename, delete, send message (409 while one runs)
  - analyses: get, feedback, chart type `PUT`, history filters, SSE events (`node`, `thought`, `step`, `status`)
  - schema, dataset, health (public)
- Brief items with no backend support. They are built as the closest **honest** version, never as fakes:

| Brief | Reality | Built |
|---|---|---|
| Run manually edited SQL | No "execute SQL" endpoint; only the agent runs validated SQL | Monaco shows the executed SQL. It can be edited, formatted, copied, downloaded or reset; it is not run. **Regenerate** really re-asks. |
| Stop generation | No cancel endpoint | Omitted |
| DB add / edit / disconnect, host | One server-configured connection; host and credentials never reach the browser | Real status card; **Test connection** = real `/health` round trip; edit and disconnect disabled with the reason |
| Favourites, duplicate | Not stored server-side | Favourites on this device (labelled); Duplicate pre-fills Query Studio |
| Workspace selector, notifications | One dataset; no notification API | One real workspace; notifications derived from your recent finished analyses |
| Keys and relationships in the schema | `/schema` reports no PKs, and no FKs to the read-only role (information_schema hides constraints it does not own) | Relationships inferred from key-column names and PKs from relationship targets, both labelled "inferred" |
| Dashboard metrics | No stats endpoint | Computed from the last ≤200 analyses, labelled with the sample size |
| Six-stage pipeline | Graph is contextualize → schema → plan → act (validate + execute) → explain | Stages mapped from real node events; validate and execute read from each step's data |

## Phase 2 — Design system & shell ✅
- **Tokens:** the midnight palette (spec hex values) is applied through the shared CSS variables, so every existing component re-themed with no fork.
- **Fonts:** Space Grotesk, Inter and JetBrains Mono via `@fontsource-variable` (bundled, offline).
- **Chart palette:** re-validated against the new surface.
- `src/ui/kit.tsx`: glass cards, buttons, icon buttons with tooltips, stat tiles, segmented control, empty states, logo.
- `src/ui/Shell.tsx`:
  - **Sidebar:** collapsible, with an animated `layoutId` active indicator, tooltips when collapsed, workspace selector, profile and sign-out.
  - **Top bar:** breadcrumbs, live DB status (30 s), notifications, Ctrl/⌘K command palette, profile menu.
  - **Mobile:** off-canvas drawer.
- `src/lib/store.ts` (zustand, persisted safely): sidebar, effects (auto / full / reduced), 3D on/off, editor font, page size, favourites.
- `src/lib/effects.ts`: one decision point for reduced motion (OS + setting), WebGL support and mobile 2D-first.

## Phase 3 — Landing & Overview ✅
- **Landing (`/`):** R3F universe with a glass DB core, wireframe shell, orbit rings, 46 instanced data nodes with connections, a 2,000-particle disc, and cursor parallax plus a scroll dolly (damped). The headline reveals word by word; feature cards stagger in. There's a static fallback without WebGL.
- **Overview:** greeting and a quick launcher (really creates a chat and sends); DB, model and dataset status; 4 metric tiles; 14-day activity; outcome donut; agent status; recent queries.
  - The **3D data universe** is built from the live schema: hover, select, rotate, zoom. A 2D fallback is included.

## Phase 4 — Query Studio ✅
- **Layout:** chats and thread (left) · live pipeline + Monaco SQL + results workbench (centre) · Answer/Agent insight (right). Below 1280 px it becomes Chat / SQL & Results / Insight tabs.
- **Prompt:** animated gradient focus, suggested prompts, Enter to send, follow-ups. Picker, rename and delete for chats.
- **Monaco:** bundled locally, SQL language only, custom theme. Format (`sql-formatter`), copy, download, reset, Explain SQL (backend explanation), Regenerate.
- **Workbench:** Results (TanStack Table: sort, filter, paginate, resize columns), Visualization (existing chart engine, switcher saved via API), JSON, Execution Details. CSV export.

## Phase 5 — Schema Explorer ✅
- Glass panels with real columns, types, PK (inferred) and FK; animated FK curves.
- Interactions: drag rotate, scroll zoom, hover highlight, click inspect, double-click fly-to (CameraControls), search (Enter flies to the first match), reset view, 2D/3D toggle.
- Right inspector: columns, relationships (click to jump), "Ask about this table".
- 2D SVG fallback with the same model and interactions; an error boundary falls back if WebGL fails at runtime.

## Phase 6 — Agent Monitor, Analytics, History ✅
- **Agent Monitor:** runs list (live first), workflow from replayed events, a node timeline from real start/finish timestamps, steps with the model's *stated* reasoning (labelled as such), raw execution log, retry (real re-ask), trace link.
- **Analytics Studio:** pick any answered question; chart type, X, measures, series with validity checks; full screen; PNG and CSV export; entrance animation.
- **History:** search, status, date range, favourites filter, SQL preview loaded on expand, re-run, duplicate, details.

## Phase 7 — Database Manager & Settings ✅
- **Database Manager:** connection card (status, type, read-only role, host hidden), real test-connection round trip, model, limits, schema row counts, data-quality notes.
- **Settings:** effects mode, 3D on/off, editor font size, rows per page, clear local favourites, account and sign-out.

## Phase 8 — Responsive, performance, verification ✅
- **Code splitting:** every app page is lazy; Monaco and Three.js are separate lazy chunks; the first paint loads only the shell.
- **Reduced effects:** stops continuous motion, blur and 3D animation loops (`frameloop="demand"`); `prefers-reduced-motion` is respected.
- **Mobile:** 2D-first, a drawer nav, Studio tabs; no horizontal overflow in the editor or grid (they scroll inside their panels).
- **Checks:**
  - `tsc --noEmit` clean.
  - Vitest: 22 tests (pipeline honesty, schema model, data grid, command palette, existing answer/trace/chart/login tests).
  - Production build OK.
  - Playwright: 7 of 7 journeys pass against the real stack and model.

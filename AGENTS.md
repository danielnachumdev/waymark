# AGENTS.md

Orientation for coding agents and contributors working in **waymark**.

Product pitch for humans: [`README.md`](README.md). Keep marketing and “why try this” there — this file is the map.

---

## Orientation

| Question | Answer |
| -------- | ------ |
| What is this? | Agent-native task management: FastAPI + SQLite API, Vite/React/TS SPA; humans + agents share one ledger via API tokens + RBAC |
| Services | `services/api` (FastAPI + hosted MCP `/mcp`), `services/web` (SPA + nginx), `services/mcp_stdio` (optional stdio MCP) |
| API entry | `services/api` — `uv run waymark` / image entrypoint runs Alembic then uvicorn |
| Migrations | `cd services/api && uv run alembic upgrade head` |
| SPA | `services/web` — Vite React TS PWA (`vite-plugin-pwa`); Compose nginx proxies `/api` and `/mcp` → `api:8000` |
| Compose | Root [`compose.yml`](compose.yml) for local multi-service run |
| CI hub | Shared reusable workflows pinned `@latest` |
| Thin orchestrator | [`.github/workflows/ci.yml`](.github/workflows/ci.yml) |
| CAPA | [`capabilities.yaml`](capabilities.yaml) — run `capa install` (do not hand-edit generated `.cursor/` / `.claude/`) |
| Semver | PR labels `bumpPatch` / `bumpMinor` / `bumpMajor` / `noBump`; CD creates GitHub Releases + retags `latest` |
| Images | CD on `main` pushes `ghcr.io/danielnachumdev/waymark-api` + `waymark-web` (`:latest`, `:main`, `:<sha>`) |
| VPS deploy | [`danielnachumdev/waymark-deploy`](https://github.com/danielnachumdev/waymark-deploy) — Raft manifests only (not this repo) |
| Secrets | Never commit tokens, keys, live DB, or operator inventory; use dummy data in fixtures/PRs |
| README demo video | GitHub only plays `<video>` when `src` is a **user-attachments** URL; keep `assets/waymark-demo.mp4` as clone fallback. Do not call it “promo” in user-facing copy. |

## Local development (without Docker)

```bash
# API
cd services/api
uv sync --group dev
uv run alembic upgrade head
uv run waymark
# → http://127.0.0.1:8000/api/health

# UI (separate terminal)
cd services/web
npm install && npm run dev
# → http://127.0.0.1:5173/  (proxies /api → :8000)
```

Compose: `docker compose up --build` → UI `http://127.0.0.1:8088/`. SQLite persists in the `waymark-data` volume. Override `TOKEN_PEPPER` / `SESSION_SECRET` for non-dev use.

## Artifact storage

Blob-backed artifacts (`kind=file`) use a pluggable storage backend. Metadata stays in SQLite (`storage_key`, `content_type`); bytes live in storage.

| Env | Default | Meaning |
| --- | ------- | ------- |
| `ARTIFACT_STORAGE` | `local` | `local` or `gcs` |
| `ARTIFACT_LOCAL_ROOT` | `services/api/data/artifacts` | Root directory for local blobs |
| `ARTIFACT_MAX_BYTES` | `10485760` (10 MiB) | Max decoded `content_base64` payload; Compose nginx `client_max_body_size 10m` matches |
| `GCS_BUCKET` | _(empty)_ | Required when `ARTIFACT_STORAGE=gcs` |
| `GCS_PREFIX` | `artifacts` | Object key prefix in the bucket |

```bash
cd services/api
uv sync --extra gcs --group dev
export ARTIFACT_STORAGE=gcs
export GCS_BUCKET=your-bucket
```

Create file artifacts via JSON with `content_base64`. Content streams through `GET /api/tasks/{id}/artifacts/{artifact_id}/content`.

**Admin instance backup** (`users:admin`): `GET /api/admin/backup/export` downloads a versioned zip (`manifest.json` + consistent SQLite snapshot + `artifacts/blobs/*`). `POST /api/admin/backup/import` with multipart zip and `confirm=replace` destructively replaces the live SQLite file and restores blobs via `ArtifactStorage.put` (sqlite `database_url` only). After replace, import normalizes legacy `tasks.body` → `description` (and event payload keys) then Alembic-upgrades or stamps to head. Compose nginx allows `client_max_body_size 512m` on `/api/admin/backup*` (artifact create stays at 10m).

## Auth model

- **Authn:** `AuthnMiddleware` resolves session cookie or `Authorization: Bearer` into `request.state.principal`
- **Authz:** route `Depends(require("tasks:write"))` (etc.) checks RBAC for that principal
- **Agent writes:** Bearer API tokens must hold an active claim/lease on a task to mutate it (`claim` → work → `heartbeat` → `release`). Enforced centrally in `TaskAccessService` via `TaskClaimService.require_agent_lease` (409 if missing). Session users are exempt and may write while an agent holds a lease. Create-task and reads do not require a lease; claim/renew/release stay on `tasks:claim`.
- **MCP (hosted):** Streamable HTTP at `/mcp` on the API (nginx proxies it). Connect with URL + `Authorization: Bearer` API token — same RBAC/claim/lease as REST. Optional stdio client: [`services/mcp_stdio`](services/mcp_stdio).
- **Invites:** after bootstrap, registration is invite-only (`users:admin` mints links). Invites do not grant collaboration; optional `with_collaborator_request` creates a pending collaborator request on register.
- **Collaborators:** explicit request-by-exact-email + accept (`/api/me/collaborators`). Share/add to a task only with accepted collaborators. Mentions/tags are limited to people already on that task; email is shown only when the viewer is an accepted collaborator of that user. Removing a collaborator does not revoke existing task shares.
- **Admin access:** `/access` (`users:admin`) lists/creates users, custom roles, and global memberships. System roles are immutable. Last `users:admin` holder and a user’s last global role cannot be removed. Task shares stay on the task.
- **Admin usage:** `GET /api/admin/usage` and `/usage` show instance-wide anonymized counts (no names, emails, token names, task titles, IPs, or user agents). REST Bearer traffic comes from `api_token_request_logs` (paths under `/mcp` excluded). Hosted MCP tool calls are logged separately in `mcp_tool_call_logs` (tool name + status only; same retention env as token usage) and shown as MCP traffic on `/usage`.

## Rate limiting

- **Per-token (agents):** `RateLimitMiddleware` (after Authn) keys on resolved `token_id` — default **120 requests / 60s** sliding window. Session/cookie humans are **not** under this ceiling (nginx IP safety net covers floods).
- **Exempt:** `/api/health`.
- **Env:** `RATE_LIMIT_TOKEN_ENABLED` (default true), `RATE_LIMIT_TOKEN_REQUESTS` (120), `RATE_LIMIT_TOKEN_WINDOW_SECONDS` (60).
- **Caveat:** in-memory counters are per process; multi-worker uvicorn roughly multiplies effective capacity.
- **Nginx safety net:** Compose/local `services/web/nginx.conf.template` (and waymark-deploy) apply a very high per-IP `limit_req` (~100 r/s, burst 200) on `/api/` so only pathological floods trip at the edge.

## API token usage log

Bearer-authenticated requests are appended to `api_token_request_logs` (method, path, status, client IP, truncated user-agent, timestamp). No Authorization header or raw token value is stored. Owners with `tokens:manage` read trends via `GET /api/tokens/{id}/usage` and a paginated log via `GET /api/tokens/{id}/requests` for **any** of their tokens (independent of token `role_id`). Pruned on write.

| Env | Default | Meaning |
| --- | ------- | ------- |
| `TOKEN_USAGE_LOG_ENABLED` | `true` | Record per-token request rows after Authn |
| `TOKEN_USAGE_LOG_RETENTION_DAYS` | `14` | Drop rows older than this many days |
| `TOKEN_USAGE_LOG_MAX_ROWS_PER_TOKEN` | `5000` | Cap rows kept per token (oldest deleted first) |

## Database connection pool

SQLAlchemy `QueuePool` (including SQLite file URLs on SQLAlchemy 2.1+). Exhausted checkout raises `sqlalchemy.exc.TimeoutError`, mapped to **HTTP 503** (`Database busy; try again shortly`) so clients fail fast instead of hanging on a long pool checkout.

| Env | Default | Meaning |
| --- | ------- | ------- |
| `DB_POOL_SIZE` | `15` | Persistent connections in the pool |
| `DB_POOL_MAX_OVERFLOW` | `30` | Extra connections allowed above `pool_size` |
| `DB_POOL_TIMEOUT_SECONDS` | `5` | Seconds to wait for a free connection before 503 |
| `DB_POOL_RECYCLE_SECONDS` | `1800` | Recycle connections after this many seconds |

Size the pool for concurrent request peak. On Postgres (Cloud SQL / PgBouncer), keep `pool_size + max_overflow` (× uvicorn workers) under the server / bouncer connection budget.

## User preferences

Per-user UI prefs sync via `GET`/`PATCH /api/me/preferences` (authenticated). Stored as JSON text on `users.preferences_json` with an allowlist schema (`theme`, `locale`, …).

- **Server wins** when authenticated and a key is set; if the server key is empty, the SPA seeds once from `localStorage` (`waymark.theme` / `waymark.locale`).
- Guests stay local-only; `localStorage` is a first-paint / pre-auth cache only.
- **Add a key:** extend `schemas/preferences.py` allowlist + `PreferencesCodec`, add a client apply handler in `services/web/src/preferences.tsx`, mirror cache key if needed for FOUC.
- **Notification delivery:** `notification_kinds` = in-app inbox channel; `push_notification_kinds` = Web Push channel. Account UI exposes the full type × channel matrix. Defaults match `DEFAULT_NOTIFICATION_KINDS` (claim/release off).

## Web Push (PWA)

Installed PWAs (and supporting browsers) can receive Web Push. Subscriptions live in `push_subscriptions`; send path is VAPID + `pywebpush` from `NotificationDispatcher` after in-app rows are created.

| Env | Default | Meaning |
| --- | ------- | ------- |
| `VAPID_PUBLIC_KEY` | _(empty)_ | Application server public key (URL-safe base64). Empty → generate once as `vapid.json` beside the SQLite file (or `services/api/data/vapid.json`) for local/dev |
| `VAPID_PRIVATE_KEY` | _(empty)_ | Matching private key; must be set together with public |
| `VAPID_SUBJECT` | `mailto:admin@example.com` | VAPID `sub` claim (mailto: or https:) |
| `PUBLIC_BASE_URL` | `http://127.0.0.1:8000` | Public origin for MCP AuthSettings (`/mcp` resource URL); Compose defaults to `http://127.0.0.1:8088` |
| `MCP_ENABLED` | `true` | Mount Streamable HTTP MCP at `/mcp` |

Client: Account → enable push (permission + `PushManager.subscribe`) then `POST /api/me/push/subscriptions`. Service worker (`services/web/src/sw.ts`, injectManifest) handles `push` / `notificationclick`. iOS requires Home Screen install.

## Stale-bundle / SW refresh

Adapted from **raft** / **tummytime** (`raftBuildId`, `buildRefresh.ts`, `BuildIdMiddleware`). CD already bakes the same git SHA as `WAYMARK_BUILD_ID` into both images (deploy combine fails on mismatch); this wires the SPA to use it.

- **`WAYMARK_BUILD_ID`** = git SHA for freshness / stale-SW refresh only. **`WAYMARK_VERSION`** = human semver for Settings / `GET /api/version`. Never use a SHA as the human version.
- CD passes `WAYMARK_BUILD_ID=<git sha>` into API + web image builds.
- Vite bakes that id into the bundle (`__WAYMARK_BUILD_ID__`) and emits `build.json` (not precached). Local `npm run build` without the env uses a build-time id; API has no header → refresh stays inert.
- API `BuildIdMiddleware` sends `X-Waymark-Build` on every HTTP response when a build id is set (`WAYMARK_BUILD_ID` env or `/app/WAYMARK_BUILD_ID`).
- SPA `api.request` / blob fetches compare the header to the bundle id; on mismatch drops service workers + caches and reloads (once per served id per tab via `sessionStorage`), deferred while a dialog/field is focused.
- Dev (`vite` / no baked id / no header): no forced refresh.

## SPA i18n

UI copy lives under `services/web/src/locales/{en,he}/` (JSON namespaces registered in `services/web/src/i18n/index.ts`). Hebrew mirrors English keys; the shell flips RTL when `locale=he`.

- **Add or rename a string:** update **both** `en` and `he` for that namespace. Hebrew plurals use `_one` / `_two` / `_other`.
- **Check:** `cd services/web && npm run check:locales` (also runs as part of `npm run build`).
- Do not hard-code user-visible English in components when a locale key already exists (or should).

## Conventions

- Prefer SQLite-lean schema; avoid heavyweight deps without need.
- Timestamp columns use `UTCDateTime()` (`waymark.db`), never raw `DateTime`: SQLite drops offsets, and this type converts to UTC on write and returns aware UTC on read, so services compare against `datetime.now(UTC)` directly without per-service `_as_utc` helpers.
- Task history goes in `task_events`; relationships via `parent_task_id` + `task_links`.
- Public task identity is short `public_id` (API/URLs/sharing); API `number` (`#N`) is **per-viewer** (owner: `owner_task_number`; sharee: `membership.viewer_task_number`).
- **Work queue order:** SPA list/subtasks support sort modes via user preference `task_sort_mode` — **`date`** (default: due horizons Overdue→…→No due date) or **`custom`** (owner-global `rank`, lower = do first; drag reorder). Hierarchy (`parent_task_id`) is structure only. Agents reorder with `POST /api/tasks/{id}/reorder` (`before_task_id` / `after_task_id`, or neither for end). `priority` (1–4) remains an urgency badge/filter only. Task notes field is **`description`** (API/DB; not `body`).
- Authorization is RBAC (`permissions` / `roles` / `memberships`); API tokens may downscope via `role_id`.
- Each service owns its Dockerfile and runtime files under `services/<name>/`.
- Raft / host / TLS / live env live in **waymark-deploy**; this repo ships product + GHCR images.
- **UI PR screenshots (required):** If the PR changes any SPA surface (new page, control, layout, empty state, or visible copy), attach light+dark Proof screenshots of **those changed surfaces only** before considering the PR ready. Do this unprompted — do not wait for the reviewer to ask. Flow: [`scripts/pr_screenshots/AGENTS.md`](scripts/pr_screenshots/AGENTS.md) and [`pr-screenshots.yaml`](pr-screenshots.yaml). Run `capa install`, then the `pr-screenshots` skill (`proof` for before/after, or `demo up` → `capture --shots …` → `attach` into the PR **body** via `gh pr edit --attach`). Example.com emails only; never prod. Skip only for pure API/docs/CI changes with no UI delta.

## After template bootstrap

1. Language lanes: `services/api/pyproject.toml` + `services/web/package.json` — keep `allow-empty` **off**.
2. Soft-protect `main`: require **`CI`** and **`Semver / Semver`**; Dependabot auto-merge per actions hub HOW-TO-USE.
3. Every PR needs exactly one of `bumpPatch` \| `bumpMinor` \| `bumpMajor` \| `noBump` (Dependabot gets `noBump`).

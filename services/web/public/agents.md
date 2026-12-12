# Waymark agent API guide

Operational notes for Bearer API tokens (edge agents, bots, automations).

## Getting a token (ask the human)

Agents cannot mint tokens themselves. If you have no Bearer token (or get **401**):

1. Ask the user to open the API tokens screen and create a token for you.
2. Tell them to choose the **`agent_worker`** role (recommended least-privilege role for claim/work/release agents).
3. Send them this deep link (same origin as this Waymark instance):

   **`/tokens`** → full URL `{origin}/tokens`  
   Example on the public deploy: `https://waymark.danielnachum.com/tokens`

4. Have them paste the raw token back once (it is shown only at creation time). Store it securely; never log it.

Do not ask for owner/admin roles unless the user explicitly needs broader permissions.

## Auth

Send `Authorization: Bearer <token>` on every `/api/*` call (except public calendar/share URLs and `/api/health`).

Tokens are minted in the product UI at [`/tokens`](/tokens) and may be downscoped via `role_id` (prefer **`agent_worker`**). Missing/invalid auth → **401**.

## Identity

- Task API `id` is the short **`public_id`** (URLs and mutations use this).
- Response field `number` (`#N`) is **per-viewer** display numbering — do not treat it as a global id.
- Task notes live in **`description`** (not `body`).

## Create tasks (idempotent)

`POST /api/tasks`

```json
{
  "title": "Buy oranges",
  "description": "optional",
  "priority": 3,
  "external_id": "agent:run-42:oranges"
}
```

- **Always set `external_id`** for agent-created work (stable key you control).
- First create → **201** with the new task.
- Retry with the same owner + `external_id` → **200** and the **same** task (no duplicate). Title/description on retry are ignored for the upsert hit.
- Creates do **not** require a claim/lease.
- Unique races on display number / public id are retried server-side; prefer `external_id` so clients can safely retry after network errors without guessing whether the first attempt landed.

## Claim → work → release

Bearer tokens must hold an **active claim** to mutate an existing task (patch, status, comments, artifacts, links, etc.). Session users are exempt.

Typical loop:

1. `POST /api/tasks/{id}/claim` (optional body: `lease_seconds`)
2. Do work (`PATCH`, artifacts, comments, …)
3. `POST /api/tasks/{id}/heartbeat` to renew the lease while still working
4. `POST /api/tasks/{id}/release` when done

Claim/renew/release need `tasks:claim`. Missing or foreign lease on a write → **409**.

## Status codes agents should expect

| Code | Meaning |
|------|---------|
| 200 / 201 | Success (201 = newly created) |
| 401 | Missing/invalid token |
| 403 | Authenticated but RBAC denied |
| 404 | Unknown task id / not visible |
| 409 | Conflict: claim held by another token, or hard create conflict after retries; for create with `external_id`, prefer treating as “check existing by external_id / retry once” |
| 422 | Validation error (bad JSON / schema) |
| 429 | Per-token rate limit (default **120 requests / 60s** sliding window). Back off and retry. `/api/health` is exempt. |
| 503 | Database busy; retry shortly |

## Rate limits

Per-token sliding window (in-process). Defaults: 120 requests / 60 seconds. Env: `RATE_LIMIT_TOKEN_ENABLED`, `RATE_LIMIT_TOKEN_REQUESTS`, `RATE_LIMIT_TOKEN_WINDOW_SECONDS`.

Batch carefully: listing then N× `GET /api/tasks/{id}` can burn the budget quickly. Prefer list endpoints with filters when possible.

## Schema

Full HTTP schema: [`/api/openapi.json`](/api/openapi.json). Interactive docs may be available at `/api/docs` on the API service depending on deployment.

## Discovery

Site index for agents: [`/llms.txt`](/llms.txt). This page is linked from the SPA shell via `rel="describedby"` / `rel="alternate"`.

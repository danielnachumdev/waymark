# Waymark MCP (stdio, optional)

Optional **stdio MCP server** that calls the Waymark REST API with a Bearer API token. Prefer the **API-hosted** MCP at `/mcp` (URL + Bearer) when talking to a running Waymark instance. Use this package when a host can only spawn a local stdio process.

Same auth, RBAC, claim/lease, and rate limits as any other agent client — no separate credential type.

## Setup

1. Run Waymark API (Compose or local `uv run waymark`).
2. In the UI: **API tokens** → mint a token (e.g. `agent_worker`).
3. Point an MCP host at this package:

```bash
cd services/mcp_stdio
uv sync --group dev
export WAYMARK_API_URL=http://127.0.0.1:8000
export WAYMARK_API_TOKEN=dkt_your_token_here
uv run waymark-mcp-stdio
```

### Cursor / Claude Desktop (example)

```json
{
  "mcpServers": {
    "waymark": {
      "command": "uv",
      "args": ["run", "--directory", "/absolute/path/to/waymark/services/mcp_stdio", "waymark-mcp-stdio"],
      "env": {
        "WAYMARK_API_URL": "http://127.0.0.1:8000",
        "WAYMARK_API_TOKEN": "dkt_…"
      }
    }
  }
}
```

Use dummy tokens in docs/PRs only — never commit live secrets.

## v1 tools

| Tool | REST |
| ---- | ---- |
| `whoami` | `GET /api/auth/me` |
| `list_tasks` / `list_inbox` / `get_task` | tasks list / inbox / detail |
| `create_task` / `update_task` / `set_task_status` / `reorder_task` | task mutations |
| `claim_task` / `heartbeat_task` / `release_task` | agent lease |
| `list_comments` / `add_comment` / `update_comment` / `delete_comment` | comments |
| `list_artifacts` / `create_artifact` / `get_artifact` / `get_artifact_content` | artifacts |

**Agent writes** (update/status/artifacts/etc.) require an active **claim** on the task for Bearer tokens — same as the HTTP API (409 without a lease).

## Develop

```bash
cd services/mcp_stdio
uv sync --group dev
uv run ruff check src tests
uv run pytest
```

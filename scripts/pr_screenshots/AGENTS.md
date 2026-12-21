# AGENTS.md — scripts/pr_screenshots

PII-safe local seed + `agent-browser` SPA screenshots for **UI PR Proof**. Dummy data only (`*@example.com`, fabricated titles). Never point these helpers at prod or a live operator DB.

## Agent rule (required)

**Any PR that changes SPA UI must ship Proof screenshots** (light + dark of the changed surfaces). Do this as part of opening/finishing the PR — do not wait to be asked. Skip only when the PR has no UI delta (pure API/docs/CI).

**Do not capture or attach every demo route.** Choose only the SPA surfaces this PR changes (or that prove the bugfix). A new page → `--shots that-page` (and `--extra` if it is not in the built-in catalog yet). A small UI tweak on task detail → `--shots task-detail`, not the whole app.

When the change is a visual delta versus `main`, capture **before** (merge-base) and **after** (PR branch) of those same surfaces and label captions `Before — …` / `After — …`. Same viewport and theme when comparing.

Attach those selected PNGs into the **PR description** Proof section via `attach_to_pr.sh` (`gh pr edit --attach`). **Never** use `gh pr comment --attach` for Proof screenshots.

## Fast path

From the feature worktree, one command starts isolated before/after stacks, reuses `node_modules` when the lockfile matches, seeds dummy data, captures only the requested shots, and writes uniquely named files plus `manifest.txt`:

```bash
scripts/pr_screenshots/proof.sh /tmp/waymark-pr-proof --shots task-detail
# A dialog or other control that the plain page shot does not open:
scripts/pr_screenshots/proof.sh /tmp/waymark-pr-proof --shots task-detail \
  --click "Edit"
# Page missing on the before revision:
scripts/pr_screenshots/proof.sh /tmp/waymark-pr-proof \
  --before-shots tasks --shots webhooks
scripts/pr_screenshots/attach_to_pr.sh <PR_NUMBER> --manifest /tmp/waymark-pr-proof/manifest.txt
```

`--click` / `--fill` apply to the **after** capture. Use `--before-click` / `--before-fill` when the before surface needs the same interaction. `--fill TEXT` types into the open dialog.

`proof.sh` picks free ports (so a busy `:8000` / `:5173` does not block capture) and a throwaway SQLite DB. It stops the stacks when capture finishes. Pass `--keep` to leave them running.

After-only capture (no before stack):

```bash
scripts/pr_screenshots/demo.sh up --root .
# prints WAYMARK_WEB_URL, WAYMARK_API_URL, WAYMARK_DEMO_STATE
source /tmp/waymark-demo/waymark/env.sh   # name matches the checkout folder
scripts/pr_screenshots/screenshots.sh /tmp/waymark-pr-shots --shots task-detail
scripts/pr_screenshots/demo.sh down --root .
```

## Manual flow

Use this when a stack is already running, including Compose on `:8088`.

```bash
# 1) Local API + Vite (or Compose UI on :8088), or:
#    scripts/pr_screenshots/demo.sh up --root .
cd services/api && uv run waymark          # :8000
cd services/web && npm run dev             # :5173

# 2) Seed deterministic demo users/tasks/artifacts
python3 scripts/pr_screenshots/seed_demo.py
# → writes /tmp/waymark-pr-demo/state.json (detail_task_id, etc.)

# 3) Capture ONLY the shots this PR needs (light + dark by default)
scripts/pr_screenshots/screenshots.sh /tmp/waymark-pr-shots --shots progress
# Dialog:
# scripts/pr_screenshots/screenshots.sh /tmp/waymark-pr-shots --shots task-detail \
#   --click "Edit"
# New route not in the catalog yet:
# scripts/pr_screenshots/screenshots.sh /tmp/waymark-pr-shots \
#   --shots my-page --extra my-page:/my-page

# 4) Attach those files into the PR body Proof (not comments)
scripts/pr_screenshots/attach_to_pr.sh <PR_NUMBER> \
  /tmp/waymark-pr-shots/progress-light.png#'Progress light' \
  /tmp/waymark-pr-shots/progress-dark.png#'Progress dark'
```

Before and after files must not share a basename. `proof.sh` prefixes `before-` and `after-`. `attach_to_pr.sh` rejects duplicate basenames and removes leftover relative `./….png` lines after GitHub rewrites the attachments.

## Built-in `--shots` names

Print the live table anytime:

```bash
scripts/pr_screenshots/screenshots.sh --list-shots
```

| Name | Path | Notes |
| ---- | ---- | ----- |
| `login` | `/` | Logged-out; captured in each requested theme |
| `tasks` | `/` | Signed-in work queue |
| `notifications` | `/notifications` | |
| `artifacts` | `/artifacts` | |
| `collaborators` | `/collaborators` | |
| `people` | `/collaborators` | Alias |
| `invites` | `/collaborators#invites` | Admin invite panel |
| `account` | `/account` | |
| `account-calendar` | `/account#calendar` | Calendar feed panel |
| `storage` | `/storage` | Admin |
| `access` | `/access` | Admin |
| `usage` | `/usage` | Admin |
| `progress` | `/progress` | |
| `tokens` | `/tokens` | API tokens |
| `webhooks` | `/webhooks` | |
| `task-detail` | `/tasks/<id>` | Needs seed `detail_task_id` or `WAYMARK_DEMO_TASK_ID` |

### Intentional omissions

| Surface | Why omitted |
| ------- | ----------- |
| `/register?token=` | Needs a live invite token; use `--extra register:/register?token=…` |
| `/reset-password?token=` | Needs a live reset token |
| `/s/<token>` | Needs a live external-share token |

### Adding shots for new feature PRs

When a PR adds a new SPA route on `main`, add a permanent `--shots` name in `screenshots.sh` in that same PR (or a follow-up `noBump` docs PR). Until merge, use `--extra name:/path`. Do not wait for a separate catalog PR if the route ships with the feature.

## Notes

- **Auth:** session cookie. Seed bootstraps `ops@example.com` / `password1234` when the API is empty; otherwise logs in. Invitee `alex@example.com` is created via invite when missing. Override with `WAYMARK_DEMO_*` env vars.
- **Themes:** `WAYMARK_THEMES` or `--themes light dark` (comma form `--themes light,dark` also works). SPA key `localStorage['waymark.theme']`; shots also `PATCH /api/me/preferences`. Soft builtins (`lilac`, `dusk`, …) are valid theme tokens.
- **Locale:** `--locale en` (default) or `--locale he`. Helpers set `localStorage['waymark.locale']` and PATCH preferences so Hebrew Proof shots render RTL.
- **WSL / agent-browser:** `screenshots.sh` rewrites unwritable `XDG_RUNTIME_DIR` to `/tmp/waymark-ab-runtime`, and looks under nvm if the Windows npm `agent-browser` shim is first on `PATH`.
- **Compose UI:** `WAYMARK_WEB_URL=http://127.0.0.1:8088`.
- **Busy default ports:** `demo.sh` / `proof.sh` pick free ports and a throwaway SQLite under `/tmp/waymark-demo`. Do not point helpers at a shared operator DB.
- If login fails on an already-bootstrapped DB, use matching demo credentials, a throwaway SQLite, or `demo.sh` — do not wipe prod.
- Seed sets a mix of due horizons and unread flags so the task list is populated. Artifacts map preview may only partly load in headless screenshots.

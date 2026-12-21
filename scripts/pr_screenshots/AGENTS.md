# AGENTS.md — UI PR screenshots

PII-safe Proof screenshots use the **pr-screenshots** skill and [`pr-screenshots.yaml`](../../pr-screenshots.yaml). Run `capa install` first. Dummy data only (`*@example.com`). Never point the stack at prod or a live operator DB.

The seed adapter stays here: `python3 scripts/pr_screenshots/seed_demo.py`. Capture, demo stacks, proof, and attach live in the skill.

## Agent rule

Any PR that changes SPA UI must ship light and dark Proof screenshots of **those changed surfaces only**. Do this while opening or finishing the PR. Skip only when there is no UI delta.

When the change is visual versus `main`, capture before (merge-base) and after (PR branch). Attach into the PR **body** Proof section. Never use `gh pr comment --attach`.

```bash
SKILL=.cursor/skills/pr-screenshots/scripts/pr-screenshots
$SKILL list-shots
$SKILL proof /tmp/waymark-pr-proof --shots task-detail
$SKILL attach <PR_NUMBER> --manifest /tmp/waymark-pr-proof/manifest.txt
```

`--click` / `--fill` apply to the after capture. `--before-click` / `--before-fill` apply to before. A route missing from the catalog uses `--extra name:/path` until it lands on `main`; then add it to `pr-screenshots.yaml` in that same PR.

Shot catalog, login defaults, and stack ports are in `pr-screenshots.yaml`. CLI flags override that file. Compose UI: `--web-url http://127.0.0.1:8088`.

Intentional omissions: `/register?token=`, `/reset-password?token=`, and `/s/<token>` need a live token via `--extra`.

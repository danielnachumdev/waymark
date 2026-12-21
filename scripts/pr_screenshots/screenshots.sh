#!/usr/bin/env bash
# Full-page SPA screenshots via agent-browser for UI PR Proof.
#
# Capture only the surfaces the current PR needs — do not dump every route.
#
# Usage:
#   scripts/pr_screenshots/screenshots.sh --list-shots
#   scripts/pr_screenshots/screenshots.sh OUTDIR --shots tasks,task-detail [--themes light dark]
#   scripts/pr_screenshots/screenshots.sh OUTDIR --shots task-detail --click "Edit"
#   WAYMARK_SHOTS=progress,task-detail scripts/pr_screenshots/screenshots.sh OUTDIR
#
# Built-in shot names → paths (see --list-shots for the live table):
#   login             /                      (logged-out; light + dark)
#   tasks             /
#   notifications     /notifications
#   artifacts         /artifacts
#   collaborators     /collaborators
#   people            /collaborators         (alias)
#   invites           /collaborators#invites
#   account           /account
#   account-calendar  /account#calendar
#   storage           /storage               (admin)
#   access            /access                (admin)
#   usage             /usage                 (admin)
#   progress          /progress
#   tokens            /tokens
#   webhooks          /webhooks
#   task-detail       /tasks/<id>            (needs seed state or WAYMARK_DEMO_TASK_ID)
#
# Intentional omissions (use --extra when needed):
#   register          /register?token=...    (needs a live invite token)
#   reset-password    /reset-password?token= (needs a live reset token)
#   share             /s/<token>             (needs a live external-share token)
#
# New pages for a feature PR (extend without editing this script permanently):
#   --extra name:/path   or  WAYMARK_EXTRA_SHOTS=name:/path,other:/other
#
# Env:
#   WAYMARK_WEB_URL          default http://127.0.0.1:5173
#                            Compose UI: http://127.0.0.1:8088
#   WAYMARK_API_URL          default http://127.0.0.1:8000
#   WAYMARK_DEMO_VIEWPORT    default "1440 900"
#   WAYMARK_DEMO_EMAIL       login email (default ops@example.com)
#   WAYMARK_DEMO_PASSWORD    login password (default password1234)
#   WAYMARK_DEMO_STATE       seed state JSON (default /tmp/waymark-pr-demo/state.json)
#   WAYMARK_DEMO_TASK_ID     override task public_id for task-detail
#   WAYMARK_SHOTS            comma-separated shot names (required unless --shots)
#   WAYMARK_EXTRA_SHOTS      comma-separated name:/path extras
#   WAYMARK_THEMES           space/comma themes (default light dark)
#   WAYMARK_DEMO_LOCALE      en or he (default en)
#   WAYMARK_SHOT_LABEL       optional filename prefix, e.g. before or after
#   XDG_RUNTIME_DIR          default /tmp/waymark-ab-runtime (WSL-friendly)
#
# Requires: agent-browser, seeded local API, Vite (or compose) web up.
# Dummy credentials only — never point at prod.
set -euo pipefail

USAGE='usage: screenshots.sh OUTDIR --shots name[,name...] [--themes light dark] [--extra name:/path]
              [--label before|after] [--locale en|he] [--click TEXT] [--fill TEXT]
       screenshots.sh --list-shots'

SHOTS_CSV=${WAYMARK_SHOTS:-}
THEMES_RAW=${WAYMARK_THEMES:-light dark}
EXTRA_CSV=${WAYMARK_EXTRA_SHOTS:-}
LOCALE=${WAYMARK_DEMO_LOCALE:-en}
LABEL=${WAYMARK_SHOT_LABEL:-}
LIST_SHOTS=0
OUT=
STEPS=()

list_shot_catalog() {
  local detail=${1:-}
  local id_path='<id>'
  if [[ -n "$detail" ]]; then
    id_path=$detail
  fi
  cat <<EOF
Built-in --shots catalog (pick only surfaces this PR changes):

  name              path
  ----------------  --------------------------------
  login             /                         (logged-out)
  tasks             /
  notifications     /notifications
  artifacts         /artifacts
  collaborators     /collaborators
  people            /collaborators            (alias)
  invites           /collaborators#invites
  account           /account
  account-calendar  /account#calendar
  storage           /storage                  (admin)
  access            /access                   (admin)
  usage             /usage                    (admin)
  progress          /progress
  tokens            /tokens
  webhooks          /webhooks
  task-detail       /tasks/${id_path}

task-detail needs seed detail_task_id or WAYMARK_DEMO_TASK_ID.
Intentional omissions: register (/register?token=), reset-password, /s/<token>.
New feature routes: add a permanent entry here when merging to main
(or use --extra name:/path until then).
EOF
}

builtin_shot_names() {
  echo "login tasks notifications artifacts collaborators people invites account account-calendar storage access usage progress tokens webhooks task-detail"
}

# Allow --list-shots with or without OUTDIR as first arg.
if [[ "${1:-}" == "--list-shots" ]]; then
  LIST_SHOTS=1
  shift
elif [[ $# -gt 0 && "$1" != --* ]]; then
  OUT=$1
  shift
fi

while [[ $# -gt 0 ]]; do
  case "$1" in
    --list-shots)
      LIST_SHOTS=1
      shift
      ;;
    --shots)
      SHOTS_CSV=${2:?--shots needs a comma-separated list}
      shift 2
      ;;
    --themes)
      shift
      THEMES_RAW=
      while [[ $# -gt 0 && "$1" != --* ]]; do
        if [[ -n "$THEMES_RAW" ]]; then
          THEMES_RAW="${THEMES_RAW} $1"
        else
          THEMES_RAW=$1
        fi
        shift
      done
      [[ -n "$THEMES_RAW" ]] || { echo "--themes needs a value" >&2; exit 1; }
      ;;
    --extra)
      if [[ -n "$EXTRA_CSV" ]]; then
        EXTRA_CSV="${EXTRA_CSV},${2:?--extra needs name:/path}"
      else
        EXTRA_CSV=${2:?--extra needs name:/path}
      fi
      shift 2
      ;;
    --label)
      LABEL=${2:?--label needs a value}
      shift 2
      ;;
    --locale)
      LOCALE=${2:?--locale needs en or he}
      shift 2
      ;;
    --click)
      STEPS+=("click:${2:?--click needs button text}")
      shift 2
      ;;
    --fill)
      STEPS+=("fill:${2:?--fill needs text}")
      shift 2
      ;;
    light|dark|soft-*|lilac|sage|sky|sand|dusk|slate)
      # Back-compat: trailing theme tokens without --themes
      THEMES_RAW="$*"
      break
      ;;
    *)
      echo "unknown arg: $1" >&2
      echo "$USAGE" >&2
      exit 1
      ;;
  esac
done

STATE=${WAYMARK_DEMO_STATE:-/tmp/waymark-pr-demo/state.json}
DETAIL_ID=${WAYMARK_DEMO_TASK_ID:-}
if [[ -z "$DETAIL_ID" && -f "$STATE" ]]; then
  if command -v jq >/dev/null 2>&1; then
    DETAIL_ID=$(jq -r '.detail_task_id // empty' "$STATE")
  else
    DETAIL_ID=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("detail_task_id") or "")' "$STATE")
  fi
fi
if [[ "$LOCALE" != "en" && "$LOCALE" != "he" ]]; then
  echo "--locale must be en or he" >&2
  exit 1
fi

if [[ "$LIST_SHOTS" -eq 1 ]]; then
  list_shot_catalog "$DETAIL_ID"
  exit 0
fi

if [[ -z "$OUT" ]]; then
  echo "$USAGE" >&2
  exit 1
fi

SHOTS_CSV=${SHOTS_CSV// /}
if [[ -z "$SHOTS_CSV" ]]; then
  echo "No shots selected. Pass --shots name,name or set WAYMARK_SHOTS." >&2
  echo "Built-ins: $(builtin_shot_names)" >&2
  echo "Agents: choose only surfaces changed by this PR (e.g. --shots tasks)." >&2
  echo "List catalog: scripts/pr_screenshots/screenshots.sh --list-shots" >&2
  exit 1
fi

THEMES=${THEMES_RAW//,/ }
WEB=${WAYMARK_WEB_URL:-http://127.0.0.1:5173}
API=${WAYMARK_API_URL:-http://127.0.0.1:8000}
EMAIL=${WAYMARK_DEMO_EMAIL:-ops@example.com}
PASSWORD=${WAYMARK_DEMO_PASSWORD:-password1234}
VIEWPORT=${WAYMARK_DEMO_VIEWPORT:-1440 900}

_RUNTIME_FALLBACK=/tmp/waymark-ab-runtime
if [[ -z "${XDG_RUNTIME_DIR:-}" || ! -d "${XDG_RUNTIME_DIR}" || ! -w "${XDG_RUNTIME_DIR}" ]]; then
  export XDG_RUNTIME_DIR=$_RUNTIME_FALLBACK
fi
mkdir -p "$OUT" "$XDG_RUNTIME_DIR"

ensure_agent_browser() {
  if [[ -z "${NVM_DIR:-}" ]]; then
    export NVM_DIR="$HOME/.nvm"
  fi
  if [[ -s "$NVM_DIR/nvm.sh" ]]; then
    # shellcheck disable=SC1091
    . "$NVM_DIR/nvm.sh"
    nvm use 24 >/dev/null 2>&1 || true
  fi
  local current
  current=$(command -v agent-browser 2>/dev/null || true)
  if [[ -n "$current" && "$current" != /mnt/c/* ]] && command -v node >/dev/null 2>&1; then
    return 0
  fi
  local bin
  for bin in "$HOME"/.nvm/versions/node/v*/bin; do
    if [[ -x "$bin/agent-browser" && -x "$bin/node" ]]; then
      export PATH="$bin:$PATH"
      return 0
    fi
  done
  echo "agent-browser not found; install: npm i -g agent-browser && agent-browser install" >&2
  echo "Or: source ~/.nvm/nvm.sh && nvm use 24" >&2
  echo "On WSL, use the Linux nvm binary — Windows npm's agent-browser cannot run without node." >&2
  exit 1
}

ensure_agent_browser

curl -fsS "$API/api/health" >/dev/null || {
  echo "API not reachable at $API — start it with: scripts/pr_screenshots/demo.sh up --root ." >&2
  echo "Or: cd services/api && uv run waymark" >&2
  exit 1
}
curl -fsS "$WEB/" >/dev/null || {
  echo "Web not reachable at $WEB — start it with: scripts/pr_screenshots/demo.sh up --root ." >&2
  echo "Or: cd services/web && npm run dev" >&2
  echo "Compose UI: WAYMARK_WEB_URL=http://127.0.0.1:8088" >&2
  exit 1
}

declare -A BUILTIN_PATHS=(
  [tasks]=/
  [notifications]=/notifications
  [artifacts]=/artifacts
  [collaborators]=/collaborators
  [people]=/collaborators
  [invites]=/collaborators#invites
  [account]=/account
  [account-calendar]=/account#calendar
  [storage]=/storage
  [access]=/access
  [usage]=/usage
  [progress]=/progress
  [tokens]=/tokens
  [webhooks]=/webhooks
)

if [[ -n "$DETAIL_ID" ]]; then
  BUILTIN_PATHS[task-detail]="/tasks/$DETAIL_ID"
fi

declare -A EXTRA_PATHS=()
if [[ -n "$EXTRA_CSV" ]]; then
  IFS=',' read -r -a extra_items <<<"$EXTRA_CSV"
  for item in "${extra_items[@]}"; do
    [[ -z "$item" ]] && continue
    name=${item%%:*}
    path=${item#*:}
    if [[ -z "$name" || "$name" == "$path" || -z "$path" ]]; then
      echo "invalid --extra / WAYMARK_EXTRA_SHOTS entry: $item (want name:/path)" >&2
      exit 1
    fi
    EXTRA_PATHS[$name]=$path
  done
fi

path_for_shot() {
  local name=$1
  if [[ -n "${EXTRA_PATHS[$name]:-}" ]]; then
    echo "${EXTRA_PATHS[$name]}"
    return 0
  fi
  if [[ -n "${BUILTIN_PATHS[$name]:-}" ]]; then
    echo "${BUILTIN_PATHS[$name]}"
    return 0
  fi
  return 1
}

IFS=',' read -r -a SHOT_NAMES <<<"$SHOTS_CSV"
NEED_LOGIN_PAGE=0
NEED_AUTH=0
ROUTES=()
for name in "${SHOT_NAMES[@]}"; do
  [[ -z "$name" ]] && continue
  if [[ "$name" == "login" ]]; then
    NEED_LOGIN_PAGE=1
    continue
  fi
  if [[ "$name" == "task-detail" && -z "$DETAIL_ID" ]]; then
    echo "shot task-detail needs WAYMARK_DEMO_TASK_ID or seed state detail_task_id" >&2
    exit 1
  fi
  path=$(path_for_shot "$name") || {
    echo "unknown shot: $name" >&2
    echo "Built-ins: $(builtin_shot_names)" >&2
    echo "Or pass --extra name:/path (list: screenshots.sh --list-shots)" >&2
    exit 1
  }
  ROUTES+=("$name:$path")
  NEED_AUTH=1
done

if [[ -n "${AGENT_BROWSER_SESSION:-}" ]]; then
  SESSION=$AGENT_BROWSER_SESSION
else
  SESSION=$(agent-browser session id --scope worktree --prefix waymark-pr 2>/dev/null || true)
fi
AB=(agent-browser)
if [[ -n "$SESSION" ]]; then
  AB=(agent-browser --session "$SESSION")
fi

ab() { "${AB[@]}" "$@"; }

# shellcheck disable=SC2086
ab set viewport $VIEWPORT >/dev/null

shot_path() {
  local name=$1
  if [[ -n "$LABEL" ]]; then
    echo "$OUT/${LABEL}-${name}.png"
  else
    echo "$OUT/${name}.png"
  fi
}

page_ready() {
  ab eval "document.readyState !== 'loading' && !!document.body && !document.querySelector('.splash') && ![...document.querySelectorAll('.skeleton')].some((el) => el.getClientRects().length > 0) && document.body.innerText.trim().length > 0" 2>/dev/null \
    | grep -q true
}

wait_page() {
  ab wait --load domcontentloaded >/dev/null 2>&1 || true
  local i
  for i in $(seq 1 24); do
    if page_ready; then
      break
    fi
    ab wait 250 >/dev/null
  done
  ab eval "window.scrollTo(0, 0)" >/dev/null 2>&1 || true
}

apply_guest_prefs() {
  local theme=$1
  ab eval "
    localStorage.setItem('waymark.theme', '$theme');
    localStorage.setItem('waymark.locale', '$LOCALE');
  " >/dev/null 2>&1 || true
}

clear_session() {
  ab eval "document.cookie.split(';').forEach(c=>{const n=c.split('=')[0].trim();document.cookie=n+'=;path=/;max-age=0'})" >/dev/null 2>&1 || true
  ab eval "localStorage.clear();sessionStorage.clear()" >/dev/null 2>&1 || true
}

click_named() {
  local text=$1
  if ab find role button click --name "$text" >/dev/null 2>&1; then
    return 0
  fi
  if ab find text "$text" click >/dev/null 2>&1; then
    return 0
  fi
  echo "Could not click: $text" >&2
  ab snapshot -i >&2 || true
  exit 1
}

fill_visible() {
  local text=$1
  if ab fill '[role=dialog] input, [role=dialog] textarea' "$text" >/dev/null 2>&1; then
    return 0
  fi
  if ab fill 'input[type=text], textarea' "$text" >/dev/null 2>&1; then
    return 0
  fi
  echo "Could not fill a field with the requested text" >&2
  ab snapshot -i >&2 || true
  exit 1
}

run_steps() {
  local step kind value
  for step in "${STEPS[@]+"${STEPS[@]}"}"; do
    kind=${step%%:*}
    value=${step#*:}
    if [[ "$kind" == "click" ]]; then
      click_named "$value"
    else
      fill_visible "$value"
    fi
    ab wait --fn "document.readyState !== 'loading'" >/dev/null 2>&1 || true
  done
}

login_spa() {
  ab open "$WEB/" >/dev/null
  apply_guest_prefs light
  ab open "$WEB/" >/dev/null
  wait_page
  if ab eval "!!document.querySelector('input[type=password]')" 2>/dev/null | grep -q true; then
    ab fill 'input[type=email]' "$EMAIL" >/dev/null
    ab fill 'input[type=password]' "$PASSWORD" >/dev/null
    ab click 'button[type=submit]' >/dev/null
    local i
    for i in $(seq 1 20); do
      if ! ab eval "!!document.querySelector('input[type=password]')" 2>/dev/null | grep -q true; then
        break
      fi
      ab wait 250 >/dev/null
    done
  fi
  if ab eval "!!document.querySelector('input[type=password]')" 2>/dev/null | grep -q true; then
    echo "Login did not leave the password form for $EMAIL" >&2
    ab snapshot -i >&2 || true
    exit 1
  fi
}

capture_logged_out() {
  local theme=$1
  ab open "$WEB/" >/dev/null
  clear_session
  apply_guest_prefs "$theme"
  ab open "$WEB/" >/dev/null
  wait_page
}

capture_named() {
  local name=$1
  local dest
  dest=$(shot_path "$name")
  run_steps
  # A local version check can mark an update mid-capture and change the chrome.
  ab eval "document.querySelectorAll('.app-version.update, .app-version-compact.update').forEach((el) => { el.classList.remove('update'); })" >/dev/null 2>&1 || true
  ab eval "window.scrollTo(0, 0)" >/dev/null 2>&1 || true
  ab screenshot --full "$dest" >/dev/null
  echo "wrote $dest"
}

set_theme() {
  local theme=$1
  ab eval "
    localStorage.setItem('waymark.theme', '$theme');
    localStorage.setItem('waymark.locale', '$LOCALE');
    fetch('/api/me/preferences', {
      method: 'PATCH',
      credentials: 'include',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({theme: '$theme', locale: '$LOCALE'})
    }).catch(() => {});
  " >/dev/null
  ab wait 400 >/dev/null
}

if [[ "$NEED_LOGIN_PAGE" -eq 1 ]]; then
  for theme in $THEMES; do
    capture_logged_out "$theme"
    capture_named "login-$theme"
  done
fi

if [[ "$NEED_AUTH" -eq 1 ]]; then
  login_spa
fi

for theme in $THEMES; do
  [[ "$NEED_AUTH" -eq 1 ]] || continue
  set_theme "$theme"
  for route in "${ROUTES[@]}"; do
    name=${route%%:*}
    path=${route#*:}
    ab open "$WEB$path" >/dev/null
    apply_guest_prefs "$theme"
    wait_page
    capture_named "$name-$theme"
  done
done

if [[ "$NEED_AUTH" -eq 1 ]]; then
  set_theme light
fi

ls -1 "$OUT"

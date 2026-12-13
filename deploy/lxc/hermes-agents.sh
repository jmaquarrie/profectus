#!/usr/bin/env bash
# Create the Hermes agents Profectus uses (one per role) and register every agent's
# key with Profectus, so Settings → AI agents can list them and route each role.
#
#   sudo /opt/profectus/deploy/lxc/hermes-agents.sh [--enable-existing] [--no-restart]
#
# Safe to re-run: existing agents keep their settings and keys. Run it again after
# you create another agent in Hermes, so it appears in Settings.
#
#   --enable-existing  also give your other Hermes agents an API key (loopback only),
#                      so they can be chosen in Settings. Without it, other agents
#                      are registered only if they already have one.
#   --no-restart       don't restart the Hermes gateway afterwards.
#
# Each Profectus agent:
#   - is a separate Hermes agent ("profile"): its own memory, sessions and key, so
#     the Examiner never shares memory with the Author;
#   - inherits your default agent's provider credentials and model (Profectus still
#     names the Claude model per request unless a role is set to the agent's own);
#   - has a SOUL.md saying what it is for, no bundled skills, and only the tools
#     its role needs (web for the Scout and Author; none for the others).
set -euo pipefail

HERMES_USER="${HERMES_USER:-hermes}"
ENV_FILE=/etc/profectus/profectus.env
AGENTS_FILE="${PROFECTUS_HERMES_AGENTS_FILE:-/etc/profectus/hermes-agents.json}"
APP_DIR=/opt/profectus
ENABLE_EXISTING=0
RESTART=1
for arg in "$@"; do
  case "$arg" in
    --enable-existing) ENABLE_EXISTING=1 ;;
    --no-restart) RESTART=0 ;;
    *) echo "Unknown option: $arg" >&2; exit 2 ;;
  esac
done
[[ $EUID -eq 0 ]] || { echo "Run as root." >&2; exit 1; }
id "$HERMES_USER" >/dev/null 2>&1 || { echo "No '$HERMES_USER' user: install Hermes first (README, 'Route AI through Hermes')." >&2; exit 1; }

HERMES_HOME_DIR="$(getent passwd "$HERMES_USER" | cut -d: -f6)/.hermes"
hermes() { sudo -iu "$HERMES_USER" hermes "$@"; }
hermes --version >/dev/null 2>&1 || { echo "'hermes' isn't on $HERMES_USER's PATH." >&2; exit 1; }

echo "==> $(hermes --version 2>/dev/null | head -n1)"
# Check what this Hermes supports instead of assuming a version.
hermes profile --help >/dev/null 2>&1 || {
  echo "This Hermes has no 'hermes profile' command (named agents). Run 'sudo -iu $HERMES_USER hermes update'," >&2
  echo "or leave every role on the default agent: Profectus works without this script." >&2
  exit 1
}
CREATE_HELP="$(hermes profile create --help 2>&1 || true)"
CREATE_FLAGS=()
grep -q -- '--no-skills' <<< "$CREATE_HELP" && CREATE_FLAGS+=(--no-skills)
HAS_DESCRIPTION=0
grep -q -- '--description' <<< "$CREATE_HELP" && HAS_DESCRIPTION=1

# role|description|needs web (1/0)
ROLES=(
  "guide|Profectus kickoff guide: talks a learner through starting a new course and captures their goals, time and preferences.|0"
  "scout|Profectus Scout: researches curricula, syllabi and sources on the web and reports what it found with links.|1"
  "architect|Profectus Architect: plans a milestone of a course (topics, objectives, classes) from a curriculum map and the learner's level.|0"
  "author|Profectus Author: reads cited sources and writes one class's teaching material, worked example and practice.|1"
  "examiner|Profectus Examiner: writes tests from learning objectives only and marks written work against fixed rubrics. Never sees teaching material.|0"
  "tutor|Profectus Tutor: answers a learner's questions about one class Socratically, and plays a curious newcomer in teach-back.|0"
  "coach|Profectus Coach: writes a short, encouraging note for the learner's morning email.|0"
)
# Tools a Profectus agent never needs. Requests are answered from the prompt alone;
# memory is off so each request depends only on what Profectus sends.
NO_TOOLS='terminal,file,browser,code_execution,delegation,cronjob,messaging,computer_use,image_gen,tts,vision,memory,session_search,skills,todo,clarify'

new_key() { head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n'; }
env_get() { # file key
  if [[ -f "$1" ]]; then sed -n "s/^$2=//p" "$1" | tail -n1 | tr -d '"'"'"; fi
}
home_of() { [[ "$1" == default ]] && echo "$HERMES_HOME_DIR" || echo "$HERMES_HOME_DIR/profiles/$1"; }
ensure_key() { # agent → prints its API_SERVER_KEY, creating one if missing
  local agent="$1" envf key
  envf="$(home_of "$agent")/.env"
  key="$(env_get "$envf" API_SERVER_KEY)"
  if [[ -z "$key" ]]; then
    key="$(new_key)"
    hermes -p "$agent" config set API_SERVER_KEY "$key" >/dev/null
  fi
  [[ "$(env_get "$envf" API_SERVER_ENABLED)" == "true" ]] || hermes -p "$agent" config set API_SERVER_ENABLED true >/dev/null
  echo "$key"
}

echo "==> Default agent (its gateway serves every agent at /p/<name>/)"
DEFAULT_KEY="$(env_get "$HERMES_HOME_DIR/.env" API_SERVER_KEY)"
if [[ -z "$DEFAULT_KEY" ]]; then
  DEFAULT_KEY="$(new_key)"
  hermes config set API_SERVER_KEY "$DEFAULT_KEY" >/dev/null
fi
[[ "$(env_get "$HERMES_HOME_DIR/.env" API_SERVER_ENABLED)" == "true" ]] || hermes config set API_SERVER_ENABLED true >/dev/null
hermes config set gateway.multiplex_profiles true >/dev/null
if [[ -f "$ENV_FILE" ]] && [[ -z "$(env_get "$ENV_FILE" PROFECTUS_HERMES_API_KEY)" ]]; then
  sed -i "s#^PROFECTUS_HERMES_API_KEY=.*#PROFECTUS_HERMES_API_KEY=$DEFAULT_KEY#" "$ENV_FILE"
  grep -q '^PROFECTUS_HERMES_API_KEY=' "$ENV_FILE" || echo "PROFECTUS_HERMES_API_KEY=$DEFAULT_KEY" >> "$ENV_FILE"
  echo "    Set PROFECTUS_HERMES_API_KEY in $ENV_FILE"
fi

declare -A KEYS=()
existing="$(hermes profile list 2>/dev/null | sed 's/^[ *]*//; s/[[:space:]].*$//' | grep -E '^[A-Za-z0-9_.-]+$' || true)"

echo "==> Profectus agents"
for entry in "${ROLES[@]}"; do
  IFS='|' read -r role desc web <<< "$entry"
  agent="profectus-$role"
  if grep -qx "$agent" <<< "$existing"; then
    echo "    $agent: exists"
  else
    if [[ $HAS_DESCRIPTION == 1 ]]; then
      hermes profile create "$agent" --description "$desc" "${CREATE_FLAGS[@]}" >/dev/null
    else
      hermes profile create "$agent" "${CREATE_FLAGS[@]}" >/dev/null
    fi
    echo "    $agent: created"
  fi
  home="$(home_of "$agent")"
  if [[ ! -s "$home/SOUL.md" ]]; then
    printf '%s\n\nFollow the instructions in each request exactly and reply in the format it asks for. Each request is self-contained.\n' "$desc" \
      | sudo -u "$HERMES_USER" tee "$home/SOUL.md" >/dev/null
  fi
  disabled="$NO_TOOLS"
  [[ "$web" == 1 ]] || disabled="$disabled,web,search"
  hermes -p "$agent" config set agent.disabled_toolsets "[$disabled]" >/dev/null
  KEYS["$agent"]="$(ensure_key "$agent")"
done

echo "==> Your other Hermes agents"
for agent in $existing; do
  [[ "$agent" == default || "$agent" == profectus-* ]] && continue
  key="$(env_get "$(home_of "$agent")/.env" API_SERVER_KEY)"
  if [[ -z "$key" && $ENABLE_EXISTING == 1 ]]; then key="$(ensure_key "$agent")"; fi
  if [[ -n "$key" ]]; then
    KEYS["$agent"]="$key"
    echo "    $agent: registered"
  else
    echo "    $agent: skipped (no API key; re-run with --enable-existing to offer it in Settings)"
  fi
done

echo "==> Writing $AGENTS_FILE"
install -d -m 0750 -o root -g profectus "$(dirname "$AGENTS_FILE")" 2>/dev/null || install -d -m 0750 "$(dirname "$AGENTS_FILE")"
tmp="$(mktemp)"
{
  echo '{"agents": {'
  first=1
  for agent in "${!KEYS[@]}"; do
    [[ $first == 1 ]] || echo ','
    printf '  "%s": "%s"' "$agent" "${KEYS[$agent]}"
    first=0
  done
  echo; echo '}}'
} > "$tmp"
install -m 0640 -o root -g profectus "$tmp" "$AGENTS_FILE" 2>/dev/null || install -m 0640 "$tmp" "$AGENTS_FILE"
rm -f "$tmp"

if [[ $RESTART == 1 ]]; then
  echo "==> Restarting the Hermes gateway"
  if systemctl list-unit-files hermes-gateway.service >/dev/null 2>&1 && systemctl is-enabled hermes-gateway >/dev/null 2>&1; then
    systemctl restart hermes-gateway
  else
    hermes gateway restart || echo "    Restart Hermes' gateway yourself so it serves the new agents."
  fi
  sleep 5
fi

echo "==> Checking the gateway serves each agent (GET /p/<name>/v1/models)"
BASE="$(env_get "$ENV_FILE" PROFECTUS_HERMES_BASE_URL)"; BASE="${BASE:-http://127.0.0.1:8642/v1}"; ROOT="${BASE%/v1}"
ROUTING_OK=1
for agent in "${!KEYS[@]}"; do
  code="$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer ${KEYS[$agent]}" "$ROOT/p/$agent/v1/models" || true)"
  case "$code" in
    200) echo "    $agent: OK" ;;
    401|403) echo "    $agent: key rejected (HTTP $code)"; ROUTING_OK=0 ;;
    404) echo "    $agent: not served (HTTP 404)"; ROUTING_OK=0 ;;
    000) echo "    $agent: gateway not answering at $ROOT"; ROUTING_OK=0 ;;
    *) echo "    $agent: HTTP $code"; ROUTING_OK=0 ;;
  esac
done
if [[ $ROUTING_OK == 0 ]]; then
  cat <<'MSG'
    Some agents aren't reachable yet. Check, in order:
      - the gateway has had time to pick them up (it rescans every 30 s); re-run in a minute;
      - `sudo -iu hermes hermes gateway status` lists them as served;
      - this Hermes serves named agents at /p/<name>/ (multi-agent routing). If every
        agent is "not served", update Hermes (`sudo -iu hermes hermes update`) or keep
        every role on the default agent in Settings: Profectus works either way.
MSG
fi

echo "==> Checking each role's agent"
if [[ -x "$APP_DIR/backend/.venv/bin/profectus" ]]; then
  sudo -u profectus bash -c "set -a; . $ENV_FILE; cd $APP_DIR/backend && .venv/bin/profectus llm-ping --all" \
    || echo "    Some agents didn't answer yet. Give the gateway a minute, then run: profectus llm-ping --all"
fi
cat <<MSG

Done. Open Profectus → Settings → AI agents to see every agent and choose one per role.
Check an agent's tools with: sudo -iu $HERMES_USER hermes -p profectus-author tools --summary
MSG

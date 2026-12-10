#!/usr/bin/env bash
# Resolve the release Compose project from the same installed service-status
# receipt used by release startup. With no receipt, require the base Compose
# file to name the canonical lagrange-station project.

declare -g RELEASE_COMPOSE_POLICY_MODE=
declare -g RELEASE_COMPOSE_POLICY_PROJECT=
declare -g RELEASE_COMPOSE_PROJECT=
declare -g RELEASE_COMPOSE_POLICY_ERROR=

release_compose_policy_load() {
  local install_root=$1 release_root=$2 commit=$3 binding
  RELEASE_COMPOSE_POLICY_MODE=
  RELEASE_COMPOSE_POLICY_PROJECT=
  RELEASE_COMPOSE_POLICY_ERROR=
  binding=$(/usr/bin/python3 "$release_root/scripts/ops/lib/service-status-policy.py" startup \
    --install-root "$install_root" --release-root "$release_root" --commit "$commit") || {
    RELEASE_COMPOSE_POLICY_ERROR='service_status_policy_invalid'
    return 1
  }
  case "$binding" in
    absent)
      RELEASE_COMPOSE_POLICY_MODE=absent
      ;;
    daily\|[a-z0-9]*|daemon\|[a-z0-9]*)
      RELEASE_COMPOSE_POLICY_MODE=${binding%%|*}
      RELEASE_COMPOSE_POLICY_PROJECT=${binding#*|}
      [[ "$RELEASE_COMPOSE_POLICY_PROJECT" =~ ^[a-z0-9][a-z0-9_-]{0,62}$ ]] || {
        RELEASE_COMPOSE_POLICY_ERROR='service_status_policy_invalid'
        return 1
      }
      ;;
    *)
      RELEASE_COMPOSE_POLICY_ERROR='service_status_policy_invalid'
      return 1
      ;;
  esac
}

release_compose_project_select() {
  local mode=$1 policy_project=$2 compose_file=$3 configured_project=$4 compose_name
  RELEASE_COMPOSE_PROJECT=
  RELEASE_COMPOSE_POLICY_ERROR=
  case "$mode" in
    absent)
      compose_name=$(python3 - "$compose_file" <<'PY'
import re
import sys
from pathlib import Path

try:
    text = Path(sys.argv[1]).read_text(encoding="utf-8")
except (OSError, UnicodeDecodeError):
    raise SystemExit(1)
names = re.findall(r"(?m)^name:[ \t]*([a-z0-9][a-z0-9_-]{0,62})[ \t]*$", text)
if len(names) != 1:
    raise SystemExit(1)
print(names[0])
PY
      ) || {
        RELEASE_COMPOSE_POLICY_ERROR='canonical_compose_project_unproven'
        return 1
      }
      [ "$compose_name" = lagrange-station ] &&
        { [ -z "$configured_project" ] || [ "$configured_project" = "$compose_name" ]; } || {
        RELEASE_COMPOSE_POLICY_ERROR='canonical_compose_project_unproven'
        return 1
      }
      RELEASE_COMPOSE_PROJECT=$compose_name
      ;;
    daily|daemon)
      [[ "$policy_project" =~ ^[a-z0-9][a-z0-9_-]{0,62}$ ]] || {
        RELEASE_COMPOSE_POLICY_ERROR='service_status_policy_invalid'
        return 1
      }
      RELEASE_COMPOSE_PROJECT=$policy_project
      ;;
    *)
      RELEASE_COMPOSE_POLICY_ERROR='service_status_policy_invalid'
      return 1
      ;;
  esac
  if [ -n "$configured_project" ] && [ "$configured_project" != "$RELEASE_COMPOSE_PROJECT" ]; then
    RELEASE_COMPOSE_PROJECT=
    RELEASE_COMPOSE_POLICY_ERROR='configured_compose_project_conflict'
    return 1
  fi
  if [[ -v COMPOSE_PROJECT_NAME ]] && [ -n "${COMPOSE_PROJECT_NAME-}" ] &&
    [ "$COMPOSE_PROJECT_NAME" != "$RELEASE_COMPOSE_PROJECT" ]; then
    RELEASE_COMPOSE_PROJECT=
    RELEASE_COMPOSE_POLICY_ERROR='ambient_compose_project_conflict'
    return 1
  fi
}

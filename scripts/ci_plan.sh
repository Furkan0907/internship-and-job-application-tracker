#!/usr/bin/env bash
# Plans one stack and adds the result to the job summary. Used by pr.yml.
# The plan is never saved as an artifact: a plan file can contain secret values,
# while the text output masks them.
# Usage: bash scripts/ci_plan.sh <aws|azure>
set -euo pipefail

stack="$1"
out="$(mktemp)"

terraform -chdir="infra/$stack" init -backend-config="bucket=${TF_VAR_state_bucket}"

status=0
terraform -chdir="infra/$stack" plan -no-color 2>&1 | tee "$out" || status=$?

{
  echo "### Terraform plan: infra/$stack"
  echo
  grep -E '^(Plan:|No changes|Error:)' "$out" || true
  echo
  echo '<details><summary>Full output</summary>'
  echo
  echo '```'
  # The "Refreshing state" lines are noise, and a job summary is limited to 1 MB.
  grep -vE ': (Refreshing state|Reading|Read complete|Still reading)' "$out" | head -c 900000 || true
  echo '```'
  echo
  echo '</details>'
} >> "${GITHUB_STEP_SUMMARY:-/dev/stdout}"

exit "$status"

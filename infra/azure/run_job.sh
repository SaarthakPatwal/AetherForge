#!/usr/bin/env bash
# Start a Container Apps job and wait until it has finished.
# Usage: run_job.sh <resource group> <job name>
set -euo pipefail
group=$1
job=$2
execution=$(az containerapp job start -g "$group" -n "$job" --query name -o tsv)
echo "Started $execution"
for _ in $(seq 60); do
  status=$(az containerapp job execution show -g "$group" -n "$job" \
    --job-execution-name "$execution" --query properties.status -o tsv)
  case "$status" in
    Succeeded) echo "$job finished."; exit 0 ;;
    Failed | Stopped | Degraded) echo "$job ended as $status." >&2; exit 1 ;;
  esac
  sleep 10
done
echo "$job did not finish within ten minutes." >&2
exit 1

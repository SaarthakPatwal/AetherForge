#!/usr/bin/env bash
# One-time setup of AetherForge on Azure. Run it in Azure Cloud Shell (Bash).
# Usage: bash infra/azure/setup.sh <region> [owner/repository]
# Safe to run again: it updates what exists. Everyone then has to sign in again.
set -euo pipefail

region=${1:?Give a region your subscription allows, for example southeastasia}
repository=${2:-SaarthakPatwal/AetherForge}
group=aetherforge
here=$(cd "$(dirname "$0")" && pwd)

ask() { # ask <variable> <question> <pattern the answer must match>
  local answer
  while true; do
    read -rsp "$2 (hidden while you paste): " answer
    echo
    if [[ $answer =~ $3 ]]; then break; fi
    echo "That does not look right, please try again."
  done
  printf -v "$1" '%s' "$answer"
}

echo "Subscription: $(az account show --query name -o tsv)"
ask DATABASE_URL "Neon connection string, pooling OFF" '^postgres(ql)?://[^[:space:]]+$'
ask GROQ_KEY "Groq API key" '^gsk_[A-Za-z0-9]+$'
ask SIGNUP_CODE "Invite code you choose, 8 or more characters" '^.{8,}$'

# New repositories identify themselves to Azure with their permanent IDs.
subject=$(curl -fsS "https://api.github.com/repos/$repository" | jq -r '
  if .created_at > "2026-07-15T23:59:59Z"
  then "repo:\(.owner.login)@\(.owner.id)/\(.name)@\(.id):ref:refs/heads/main"
  else "repo:\(.full_name):ref:refs/heads/main" end')

echo "Turning on the services (a few minutes the first time)..."
az provider register --namespace Microsoft.App --wait
az provider register --namespace Microsoft.ManagedIdentity --wait
az group create --name "$group" --location "$region" --output none

# Secrets go through a private file, so they never appear in a command.
umask 077
parameters=$(mktemp)
trap 'rm -f "$parameters"' EXIT
export DATABASE_URL GROQ_KEY SIGNUP_CODE
SESSION_SECRET=$(openssl rand -hex 32) IMAGE="ghcr.io/${repository,,}:main" SUBJECT=$subject \
  jq -n '{
    "$schema": "https://schema.management.azure.com/schemas/2019-04-01/deploymentParameters.json#",
    contentVersion: "1.0.0.0",
    parameters: {
      image: {value: env.IMAGE},
      githubSubject: {value: env.SUBJECT},
      databaseUrl: {value: env.DATABASE_URL},
      groqApiKey: {value: env.GROQ_KEY},
      sessionSecret: {value: env.SESSION_SECRET},
      signupCode: {value: env.SIGNUP_CODE}
    }
  }' > "$parameters"

echo "Creating the website and the jobs..."
az deployment group create --resource-group "$group" --name aetherforge \
  --template-file "$here/main.bicep" --parameters "@$parameters" --output none

echo "Preparing the database..."
bash "$here/run_job.sh" "$group" aetherforge-setup

output() { az deployment group show -g "$group" -n aetherforge --query "properties.outputs.$1.value" -o tsv; }
cat <<END

Done. Your website: $(output url)/dashboard/

For automatic deployment, add these in GitHub under
Settings > Secrets and variables > Actions > Variables (they are not secret):

  AZURE_CLIENT_ID        $(output clientId)
  AZURE_TENANT_ID        $(az account show --query tenantId -o tsv)
  AZURE_SUBSCRIPTION_ID  $(az account show --query id -o tsv)
END

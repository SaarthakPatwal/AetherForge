// AetherForge on Azure Container Apps: a website, a worker job and a setup job.
// The website scales to zero, and the jobs run only when started.
// The database is external (Neon), so nothing here stores data.

@description('Region. A student subscription allows only a few.')
param location string = resourceGroup().location

@description('Public container image, built by GitHub Actions.')
param image string

@description('GitHub Actions identity that may deploy, as an OIDC subject.')
param githubSubject string

param modelProvider string = 'groq'
param modelName string = 'openai/gpt-oss-20b'

@description('PostgreSQL connection string.')
@secure()
param databaseUrl string

@secure()
param groqApiKey string

@description('Signs the login cookies. At least 32 characters.')
@minLength(32)
@secure()
param sessionSecret string

@description('Code people need to create an account.')
@minLength(8)
@secure()
param signupCode string

@description('Changes on every deployment, so the website restarts and reads new secrets.')
param deployedAt string = utcNow()

var secrets = [
  { name: 'database-url', value: databaseUrl }
  { name: 'groq-api-key', value: groqApiKey }
  { name: 'session-secret', value: sessionSecret }
  { name: 'signup-code', value: signupCode }
]

var settings = [
  { name: 'DATABASE_URL', secretRef: 'database-url' }
  { name: 'GROQ_API_KEY', secretRef: 'groq-api-key' }
  { name: 'AETHERFORGE_AUTH_MODE', value: 'accounts' }
  { name: 'AETHERFORGE_SESSION_SECRET', secretRef: 'session-secret' }
  { name: 'AETHERFORGE_SIGNUP_CODE', secretRef: 'signup-code' }
  { name: 'AETHERFORGE_DEMO_OWNER_SUBJECT', value: 'hosted-demo' }
  { name: 'AETHERFORGE_MODEL_PROVIDER', value: modelProvider }
  { name: 'AETHERFORGE_MODEL_NAME', value: modelName }
  // Only public repositories can be asked about, so their code may go to the model.
  { name: 'AETHERFORGE_ALLOW_SOURCE_EGRESS', value: 'true' }
  // Repairs need Docker, which a container app does not offer.
  { name: 'AETHERFORGE_REPAIR_ENABLED', value: 'false' }
  // Protects the free Groq quota of 100 requests a day.
  { name: 'AETHERFORGE_DAILY_RUN_LIMIT', value: '5' }
]

resource containerEnvironment 'Microsoft.App/managedEnvironments@2026-07-01' = {
  name: 'aetherforge'
  location: location
  properties: {
    // Stored logs can cost money. No destination turns them off; live logs still work.
    appLogsConfiguration: {}
    // Without these two, Azure may create an Express environment, which cannot run jobs.
    environmentMode: 'WorkloadProfiles'
    workloadProfiles: [
      { name: 'Consumption', workloadProfileType: 'Consumption' }
    ]
  }
}

resource worker 'Microsoft.App/jobs@2025-01-01' = {
  name: 'aetherforge-worker'
  location: location
  properties: {
    environmentId: containerEnvironment.id
    configuration: {
      triggerType: 'Manual'
      manualTriggerConfig: { parallelism: 1, replicaCompletionCount: 1 }
      replicaTimeout: 1800
      replicaRetryLimit: 0
      secrets: secrets
    }
    template: {
      containers: [
        {
          name: 'worker'
          image: image
          command: [ '.venv/bin/python', '-m', 'aetherforge_api.worker', '--drain' ]
          env: settings
          resources: { cpu: json('0.5'), memory: '1Gi' }
        }
      ]
    }
  }
}

resource setup 'Microsoft.App/jobs@2025-01-01' = {
  name: 'aetherforge-setup'
  location: location
  properties: {
    environmentId: containerEnvironment.id
    configuration: {
      triggerType: 'Manual'
      manualTriggerConfig: { parallelism: 1, replicaCompletionCount: 1 }
      replicaTimeout: 600
      replicaRetryLimit: 0
      secrets: secrets
    }
    template: {
      containers: [
        {
          name: 'setup'
          image: image
          command: [ 'sh', 'infra/azure/prepare_database.sh' ]
          env: settings
          resources: { cpu: json('0.25'), memory: '0.5Gi' }
        }
      ]
    }
  }
}

resource website 'Microsoft.App/containerApps@2025-01-01' = {
  name: 'aetherforge'
  location: location
  identity: { type: 'SystemAssigned' }
  properties: {
    environmentId: containerEnvironment.id
    configuration: {
      ingress: { external: true, targetPort: 8000, transport: 'auto', allowInsecure: false }
      secrets: secrets
    }
    template: {
      containers: [
        {
          name: 'website'
          image: image
          command: [
            '.venv/bin/uvicorn'
            'aetherforge_api.hosted:app'
            '--host'
            '0.0.0.0'
            '--port'
            '8000'
            // Only Azure's own proxy can reach the container.
            '--proxy-headers'
            '--forwarded-allow-ips'
            '*'
          ]
          env: concat(settings, [
            { name: 'AETHERFORGE_WORKER_JOB_ID', value: worker.id }
            { name: 'AETHERFORGE_DEPLOYED_AT', value: deployedAt }
          ])
          resources: { cpu: json('0.25'), memory: '0.5Gi' }
        }
      ]
      scale: { minReplicas: 0, maxReplicas: 1 }
    }
  }
}

// The website may start the worker job and nothing else.
resource startJobs 'Microsoft.Authorization/roleDefinitions@2022-04-01' existing = {
  scope: subscription()
  name: 'b9a307c4-5aa3-4b52-ba60-2b17c136cd7b' // Container Apps Jobs Operator
}

resource websiteStartsWorker 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: worker
  name: guid(worker.id, website.id, startJobs.id)
  properties: {
    principalId: website.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: startJobs.id
  }
}

// GitHub Actions signs in as this identity without a stored password.
resource deployer 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: 'aetherforge-github'
  location: location
}

resource trustGithub 'Microsoft.ManagedIdentity/userAssignedIdentities/federatedIdentityCredentials@2023-01-31' = {
  parent: deployer
  name: 'github-main'
  properties: {
    issuer: 'https://token.actions.githubusercontent.com'
    subject: githubSubject
    audiences: [ 'api://AzureADTokenExchange' ]
  }
}

resource contributor 'Microsoft.Authorization/roleDefinitions@2022-04-01' existing = {
  scope: subscription()
  name: 'b24988ac-6180-42a0-ab88-20f7382dd24c' // Contributor, on this resource group only
}

resource githubDeploys 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(resourceGroup().id, deployer.id, contributor.id)
  properties: {
    principalId: deployer.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: contributor.id
  }
}

output url string = 'https://${website.properties.configuration.ingress.fqdn}'
output clientId string = deployer.properties.clientId

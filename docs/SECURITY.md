# Security and Safety Requirements

**Status:** Design requirements. This document is not a security certification.

## Security goals

- Run only tasks on repositories the user is authorized to submit.
- Prevent agents and repository code from accessing the host or unrelated repositories.
- Prevent resource exhaustion and out-of-scope operations.
- Keep secrets out of model prompts, test containers, events, and artifacts.
- Make proposed changes reviewable and preserve an audit history.

## Trust boundaries

Treat user objectives, repository content, test code, model output, tool output, and external provider responses as untrusted input. Repository text may contain instructions; it is evidence for the task, not authority to change AetherForge policy. Tool permissions come from server-side policy, not agent-generated arguments.

## Repository handling

- Register repositories through an explicit authorized workflow.
- For the local MVP demo, seed only administrator-allowlisted public GitHub repositories identified by provider-assigned numeric IDs; public self-registration and private repositories are out of scope until authentication and provider authorization are implemented.
- Store allowlist entries as provider IDs, display names, and default refs in the ignored local `.env`; the trusted seed command does not accept client input or clone repository content.
- Use opaque repository IDs in the API; do not accept arbitrary host filesystem paths in run requests.
- The local inspector resolves only the stored numeric GitHub repository ID, accepts public repositories only, pins inspection to a commit SHA, follows no redirects away from GitHub's HTTPS API, and bounds tree, response, file, and total source sizes.
- Skip symlinks, generated/vendor directories, likely secret files, binary files, and unsupported extensions. Keep selected source text in memory for inspection only; persist only references, concise summaries, hashes, and bounded metadata.
- Repository inspection is read-only and does not execute repository code. The separate restricted test sandbox is still required before running any repository tests.
- Patch proposals are limited to text diffs of at most 100,000 characters and 20 existing, non-secret repository files. They must match the run's inspected commit and an assigned repair task. A proposal is stored for human inspection only; this API does not apply or execute it.
- Only the controlled run owner can record one review decision after a proposal exists. Approving a proposal changes its recorded workflow state only; it does not merge, push, deploy, or apply the diff.
- Work in a temporary isolated copy or worktree, pinned to a recorded base revision.
- Limit accessible files to the registered repository and required metadata.
- Validate paths and patch targets within the workspace boundary.
- Remove temporary workspaces after completion/cancellation according to a documented retention policy.
- Do not persist or expose repository credentials in plain text.

## Tool authorization

- Define typed tools with strict input schemas and bounded outputs.
- Authorize every tool call server-side using the run, repository, agent role, and configured scopes.
- Start with read/search/status/diff and approved test profiles; do not expose unrestricted shell access to agents.
- Apply patches only to the temporary working copy.
- Record tool identity, arguments after redaction, result summary, duration, and outcome.
- Reject unknown tools, over-budget calls, and requests outside the repository scope.

## Test sandbox

Repository tests execute untrusted code. The general test runner must be separate from the API and database services, non-root, time- and resource-limited, and restricted to a disposable workspace. It must not receive host secrets, production credentials, the Docker socket, or unrestricted network access. Capture bounded stdout/stderr and an exit code. The sandbox configuration must be reviewed before enabling uploaded or arbitrary public repositories. The hosted fixed runner currently handles only the bundled pagination fixture; it has no API/database credentials or Docker socket and does not accept arbitrary repository code or commands.

For the hosted MVP, use a controlled repository onboarding policy. A publicly reachable app must not imply unrestricted execution of arbitrary repositories. Stronger isolation and multi-tenant review are required before widening access.

## Models and prompt injection

- Treat retrieved repository content as untrusted data, not policy instructions.
- Give agents only the tools required for their assigned role.
- Validate model output against typed schemas and policy before acting on it.
- Require evidence for success claims; a model's statement that tests passed is not proof.
- Keep the reviewer independent from the coding agent.
- Record model/provider and prompt versions without storing unnecessary sensitive prompt content.

## Human approval and external actions

- A run ends with a proposed patch and review decision.
- The system does not autonomously push, merge, or deploy.
- Any future external write workflow needs explicit authorization, a visible diff, and an auditable human approval.

## Application and operational controls

- Store secrets in deployment secret management; commit only `.env.example` templates with non-secret placeholders.
- Authenticate hosted users and authorize every repository/run lookup.
- Apply request size, run duration, retry, concurrency, and rate limits.
- Redact tokens, credentials, and sensitive environment values from logs and error responses.
- Use TLS at public service boundaries and least-privilege service credentials.
- Back up durable PostgreSQL data and define retention/deletion behavior.
- Track dependency versions and licenses; update vulnerabilities through a reviewed process.

## Security verification gates

Before the hosted MVP accepts external repositories, verify repository isolation, path boundaries, permission checks, cancellation and timeout behavior, resource limits, secret redaction, unauthorized tool rejection, and audit completeness. Record failures and known limitations; do not claim the system is secure based only on passing unit tests.

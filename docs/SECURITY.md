# Security

This page lists the boundaries that the code enforces today and what is missing before a public release. It is not a security certification.

## What is treated as untrusted

Objectives, repository text, evidence statements, model answers, patches, and test output. Text inside them never changes a permission, a limit, or a decision.

## Enforced boundaries

**Repositories.** Only repositories that an administrator enrolled can be selected: the bundled offline cases, and public GitHub repositories listed by numeric ID in the local `.env`. A GitHub inspection resolves one commit, reads a bounded number of small text files over HTTPS, and skips likely secrets, generated folders, symlinks, and binaries. Source text is not stored; references, hashes, and patches are.

**What may be patched.** A patch is attempted only for an approved case in `evaluation/repair_cases.json`. The inspected file must be identical to the approved target. An objective without an approved case is inspected and then handed to a person.

**Patch policy.** Code builds the diff from the proposed file and rejects it if it is not valid Python, changes a public function's name or parameters, imports a module outside a short allowlist, uses a forbidden built-in or a special attribute, or changes more than 60 lines. The diff then passes a second structural check for paths, size, renames, and binary content before it is stored.

**Sandbox.** The patch runs only on a temporary copy, in a Docker container with a pinned image, no network, a read-only file system, a non-root user, no Linux capabilities, and limits on memory, CPU, processes, and time. The original must fail and the patched version must pass the expected number of checks.

**Evidence.** Unapproved records are never shown to an agent. A finding that cites an unknown or unapproved record is rejected.

**Tools and budget.** An agent can call only the tools on its card. Time, retries, recruitment, tasks, and calls are all capped per run.

**Agents that people create.** They are text, not code. Each is visible only to its owner, works only on repository questions, may use one read-only tool, and shares the run's limits. Its instructions go only into its own prompt.

**Workers.** A worker that lost its run cannot write to it: every write checks the worker's token under the run's row lock.

**Models.** Hosted models never receive repository source unless `AETHERFORGE_ALLOW_SOURCE_EGRESS=true`. Ollama, the embedding model, and the fine-tuned router must be on this computer. Provider error text is not stored or shown.

**Accounts (optional).** Passwords are stored as scrypt hashes. A session is an HMAC-signed, expiring, HTTP-only, same-site cookie. Five wrong passwords lock an account for 15 minutes. Sign-up needs an invite code, each account sees only its own runs, and a daily run limit protects the model quota. Signing out clears the cookie but does not revoke a copied one before it expires; suspending the user does.

**Local projects.** Off unless configured, and unavailable in accounts mode. See [Local projects](LOCAL_PROJECTS.md).

**People.** A run cannot approve itself. Approval is a record: no code path applies, merges, pushes, or deploys a patch.

**Dashboard.** Stored text is inserted as text, never as HTML, and the page has a content security policy.

## Remaining risks

- Static checks and a container reduce the risk of running generated code; they do not remove it. A container is not a virtual machine. Do not open patching to repositories from strangers with this design.
- Patched code shares a process with its checks, so hostile code could in principle fake a pass. The reviewed diff and the person's decision are the protection.
- In the default single-owner mode the API has no sign-in of its own. Run it on this computer only, or behind the login gate in the deployment guides.
- Apart from login lockout and the per-account daily run limit, there is no rate limiting, backup drill, or data retention schedule.
- In accounts mode with a hosted model, people's own agents spend the shared model quota like any other run.

## Before a public release

Add password reset and account administration, request rate limits, backups and retention, monitoring, a stronger sandbox such as gVisor or a microVM, and an independent security review.

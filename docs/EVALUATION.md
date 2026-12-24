# Evaluation Plan

**Status:** Proposed model measurement plan. One controlled infrastructure baseline has been collected.

## Controlled fixture baseline

Run `uv run python evaluation/run_baseline.py --output evaluation/baseline_report.json` from the repository root with Docker Desktop running and the pinned Python runner image available. The command replays the parser and pagination fixtures, checks that the original version fails and the repaired version passes, and exits unsuccessfully if either case fails. The saved report includes per-case exit codes, durations, diff hashes, and the runner base image ID.

The current report records **2 of 2 controlled fixtures passing**. It makes **zero model calls** and does **not** measure agent generalization or fine-tuned model quality. Future model evaluations need a separate held-out task set, a fixed budget, and comparisons against this controlled infrastructure baseline.

## Evaluation principles

- Report measured results only; proposed targets are not achievements.
- Preserve failed runs and missing evidence in reports.
- Compare approaches on the same task set and comparable limits.
- Separate model quality, agent selection, sandbox reliability, and end-to-end success.
- Keep held-out tasks out of prompt examples and any future training data.

## Initial MVP task set

Create a small, versioned set of authorized or synthetic Python bug-repair tasks. Each task should include a repository revision, issue/objective, expected behavior, and tests or reviewer rubric. Keep task data and license/source information documented. Begin with tasks small enough to inspect manually.

## Metrics

| Metric | Meaning |
|---|---|
| Task completion rate | Runs meeting predefined acceptance criteria divided by eligible runs. |
| Regression-test pass rate | Patched test outcomes, reported separately from baseline test outcomes. |
| Agent selection accuracy | Correctly selected capability set on predefined objective/capability scenarios. |
| Review defect detection | Known seeded issues or unsupported claims caught by the independent reviewer. |
| Recovery rate | Injected transient failures that recover within configured retry and time limits. |
| Unauthorized operation block rate | Defined unauthorized tool requests rejected by policy tests. |
| Audit completeness | Required run, tool, evidence, and review events present for each evaluation. |
| Latency and cost | Per-run elapsed time and model/tool usage where measurable. |

Do not combine these into one score without explaining weighting and failure cases. A task is not a success merely because generated tests pass; evaluate against held-out acceptance tests and reviewer criteria.

## Baselines and experiments

1. Manual or deterministic baseline for each curated task.
2. Single-agent repair baseline versus the four-role workflow.
3. Capability selection scenarios with expected roles.
4. Failure-injection scenarios for model/provider, worker, tool, and test timeouts.
5. Later: compare static selection with dynamic recruitment and base model with any fine-tuned adapter.

Change one major variable at a time where possible. Record run configuration, model ID, prompt version, repository revision, seed where applicable, and dependency lockfile revision.

## MVP acceptance gates

- A small authorized Python repair task completes through the full workflow.
- The diff is based on the recorded repository revision and remains reviewable.
- Baseline and patched test results are distinguishable and include commands, exit codes, durations, and bounded outputs.
- Reviewer findings cite evidence and identify unresolved concerns.
- Human decision and full run event history are retrievable.
- Configured time/retry limits and cancellation work.
- Security verification requirements in [SECURITY.md](SECURITY.md) pass for the intended demo boundary.

These are proposed acceptance criteria, not completed results. Update this document with actual methods, sample sizes, results, and limitations after evaluation.

## Later research

Fine-tuning, reputation-aware recruitment, semantic discovery, and broader benchmarks belong to later phases. A future adapter must be compared with its base model on held-out repositories using the same task set and resource limits.

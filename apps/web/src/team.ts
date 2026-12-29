// The temporary team: one card per task, with who did it, how it went, and what they found.
import { fold, modeBadge, node } from "./dom.js";
import type { AgentCard, Assignment, Finding, Task } from "./types.js";

const STATES: Record<string, [string, string]> = {
  completed: ["Done", "good"],
  failed: ["Failed", "bad"],
  running: ["Working", "warn"],
  assigned: ["Assigned", ""],
  ready: ["Waiting", ""],
  pending: ["Waiting", ""],
  blocked: ["Blocked", "bad"],
  cancelled: ["Cancelled", ""],
};
/** Tasks that the swarm added to its own plan while it was working. */
export const AGAIN = /^Follow-up work: /;
const AGAIN_TITLES: Record<string, string> = {
  "repo.search": "Look for more code",
  "repo.diagnose": "Explain again",
  "repo.challenge": "Challenge again",
  "python.repair": "Repair again",
  "python.test": "Test again",
  "python.review": "Review again",
  "risk.graph": "Trace the connections",
  "risk.analyze": "Consolidate again",
  "risk.challenge": "Challenge again",
};

export function titleOf(task: Task): string {
  const capability = task.title.replace(AGAIN, "");
  return AGAIN.test(task.title) ? (AGAIN_TITLES[capability] ?? "Extra work: " + capability) : task.title;
}

export function stateOf(task: Task): [string, string] {
  if (task.optional && task.status === "failed") return ["Skipped", "skipped"];
  return STATES[task.status] ?? [task.status, ""];
}

function agentLine(task: Task, assignment: Assignment, agent: AgentCard | undefined): HTMLParagraphElement {
  const replaced = assignment.status === "failed";
  const line = node("p", "", replaced ? "agent replaced" : "agent");
  line.append(node("span", (agent?.name ?? "Retired agent") + " ", "name"));
  if (agent) line.append(modeBadge(agent.execution_mode));
  if (replaced) line.append(node("span", " failed and was replaced or stopped", "bad"));
  if (assignment.status === "cancelled" && task.status !== "cancelled") {
    line.append(node("span", " was interrupted; the task started again", "muted"));
  }
  return line;
}

export function teamCards(
  tasks: Task[],
  findings: Finding[],
  agents: Map<string, AgentCard>,
): HTMLLIElement[] {
  // Tasks appear in the order work started, so added work shows up where it happened.
  const started = (task: Task) => task.assignments[0]?.assigned_at ?? "9";
  const ordered = [...tasks].sort((a, b) => started(a).localeCompare(started(b)));
  return ordered.map((task, index) => {
    const [label, tone] = stateOf(task);
    const card = node("li", "", "card " + (tone === "skipped" ? tone : task.status));
    card.id = "task-" + task.id;
    const head = node("div", "", "card-head");
    head.append(node("span", String(index + 1), "step"), node("strong", titleOf(task)));
    head.append(node("span", label, "pill " + tone));
    card.append(head);
    for (const assignment of task.assignments) {
      card.append(agentLine(task, assignment, agents.get(assignment.agent_id)));
    }
    const finding = findings.filter(item => item.task_id === task.id).at(-1);
    if (finding) card.append(node("p", finding.summary, "found"));
    const reasons = task.assignments
      .filter(assignment => assignment.selection_reason)
      .map(assignment => node("p", "Why: " + assignment.selection_reason, "muted"));
    if (reasons.length) card.append(fold("why-" + task.id, "Why this agent", ...reasons));
    return card;
  });
}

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

function agentLine(assignment: Assignment, agent: AgentCard | undefined): HTMLParagraphElement {
  const replaced = assignment.status === "failed";
  const line = node("p", "", replaced ? "agent replaced" : "agent");
  line.append(node("span", (agent?.name ?? "Retired agent") + " ", "name"));
  if (agent) line.append(modeBadge(agent.execution_mode));
  if (replaced) line.append(node("span", " failed and was replaced or stopped", "bad"));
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
    const [label, tone] = STATES[task.status] ?? [task.status, ""];
    const card = node("li", "", "card " + task.status);
    const head = node("div", "", "card-head");
    head.append(node("span", String(index + 1), "step"), node("strong", task.title));
    head.append(node("span", label, "pill " + tone));
    card.append(head);
    for (const assignment of task.assignments) {
      card.append(agentLine(assignment, agents.get(assignment.agent_id)));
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

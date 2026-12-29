// The screen: start a run, watch the team work, and record a decision.
import { el, fill, modeBadge, node } from "./dom.js";
import { questionOutcome, repairOutcome, riskOutcome } from "./outcome.js";
import { teamCards } from "./team.js";
import type {
  AgentCard,
  AutomatedReview,
  Call,
  Decision,
  Evidence,
  Finding,
  Identity,
  Limits,
  Patch,
  RepairCase,
  Repository,
  RiskCase,
  Run,
  RunEvent,
  Runtime,
  Task,
  TestResult,
  Workflow,
} from "./types.js";

const LIMITS: Limits = { max_duration_seconds: 300, max_retries: 3, max_tool_calls: 30 };
// Reading a repository takes more steps than a bundled case.
const QUESTION_LIMITS: Limits = { max_duration_seconds: 900, max_retries: 3, max_tool_calls: 50 };
const KINDS: Record<Workflow, string> = {
  question: "Question about a repository",
  risk: "Risk investigation, fictional data",
  repair: "Code repair",
};
const SHORT_KINDS: Record<Workflow, string> = { question: "Question", risk: "Risk", repair: "Repair" };
const TITLES: Record<Workflow, string> = {
  question: "Answer",
  risk: "Provisional insight",
  repair: "Patch and verification",
};
const TERMINAL = new Set(["completed", "failed", "cancelled", "needs_investigation"]);
const STATUS: Record<string, [string, string, string]> = {
  queued: ["Queued", "", "Waiting for the worker to pick this up."],
  planning: ["Planning", "warn", "The coordinator is planning and assembling a team."],
  executing: ["Working", "warn", "The swarm is working. This page updates by itself."],
  awaiting_review: ["Needs your decision", "warn", "The swarm has finished. Check the result below, then record your decision."],
  completed: ["Approved", "good", "You approved this result. Nothing was merged or deployed."],
  failed: ["Closed without approval", "bad", "This result was rejected or the run could not continue."],
  cancelled: ["Cancelled", "", "This run was cancelled."],
  needs_investigation: ["Needs investigation", "bad", "The swarm could not finish this alone, or you asked for more work."],
};
const CAPABILITY_GROUPS: Record<string, string> = {
  repo: "Questions about a repository",
  python: "Code repair",
  risk: "Risk investigation",
};

let selected: string | null = null;
let generation = 0;
let live: EventSource | null = null;
let mutating = false;
let polling = false;
let pending: number | null = null;
let shown = "";
let repairCases: RepairCase[] = [];
let riskCases: RiskCase[] = [];
const agents = new Map<string, AgentCard>();

const field = (id: string) => el<HTMLInputElement>(id);
const button = (id: string) => el<HTMLButtonElement>(id);
const message = (text: string) => {
  el("message").textContent = text;
};
const guard = (work: () => Promise<unknown>): Promise<unknown> =>
  work().catch((error: Error) => message(error.message));

async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch("/api/v1" + path, {
    signal: AbortSignal.timeout(15000),
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  let data: unknown;
  try {
    data = await response.json();
  } catch {
    throw new Error("The server returned an unreadable response (" + response.status + "). Try again.");
  }
  if (!response.ok) {
    throw new Error((data as { message?: string }).message ?? "The request failed (" + response.status + ").");
  }
  return data as T;
}

const post = <T>(path: string, body?: unknown) =>
  api<T>(path, { method: "POST", ...(body ? { body: JSON.stringify(body) } : {}) });

function selectRun(id: string | null): void {
  live?.close();
  live = null;
  selected = id;
  generation++;
  shown = "";
  field("comment").value = "";
  // Nothing is preselected, so a decision is always a deliberate choice.
  for (const choice of el<HTMLFormElement>("review").querySelectorAll<HTMLInputElement>("input[name=decision]")) {
    choice.checked = false;
  }
  el("empty").hidden = id !== null;
  el("run").hidden = id === null;
  if (id === null) return;
  el("title").textContent = "Loading…";
  for (const part of ["kind", "status", "usage", "next-step", "tasks", "outcome", "findings", "evidence", "calls", "events", "saved-review"]) {
    el(part).replaceChildren();
  }
  el("result").hidden = el("decision-panel").hidden = true;
  button("cancel").disabled = button("decide").disabled = true;
  if (typeof EventSource === "undefined") return;
  live = new EventSource("/api/v1/runs/" + encodeURIComponent(id) + "/stream");
  live.addEventListener("run-event", () => {
    if (selected === id && !mutating) refreshSoon();
  });
}

function refreshSoon(): void {
  // A burst of events needs one refresh, not one per event.
  if (pending === null) {
    pending = window.setTimeout(() => {
      pending = null;
      void guard(details);
    }, 250);
  }
}

async function runs(): Promise<void> {
  const records = await api<Run[]>("/runs?limit=30");
  const items = records.map(run => {
    const [label, tone] = STATUS[run.status] ?? [run.status, ""];
    const item = node("button", "", "run-item");
    item.type = "button";
    item.setAttribute("aria-current", String(run.id === selected));
    const meta = node("span", "", "meta");
    meta.append(node("span", "", "dot " + tone), SHORT_KINDS[run.workflow] + " · " + label);
    item.append(node("span", run.objective, "objective"), meta);
    item.onclick = () => {
      selectRun(run.id);
      void guard(async () => {
        await details();
        await runs();
      });
    };
    return item;
  });
  fill("runs", items, "No runs yet.");
}

function findingItems(findings: Finding[]): Node[] {
  return findings.map(finding => {
    const item = node("div", "", "item");
    const head = node("div");
    head.append(
      node("strong", finding.agent_name + " "),
      modeBadge(finding.execution_mode),
      node("span", " " + finding.confidence + " confidence", "muted"),
    );
    item.append(head, node("p", finding.summary), node("p", "Cites: " + (finding.citations.join(", ") || "nothing"), "cites"));
    return item;
  });
}

function evidenceItems(evidence: Evidence[]): Node[] {
  return evidence.map(record => {
    const item = node("div", "", "item");
    item.append(node("strong", record.citation_id ?? record.kind), node("p", record.summary), node("p", record.source_ref, "cites"));
    return item;
  });
}

function callRows(calls: Call[]): Node[] {
  return calls.map(call => {
    const row = node("tr");
    const took = call.duration_ms < 1000 ? call.duration_ms + " ms" : (call.duration_ms / 1000).toFixed(1) + " s";
    row.append(
      node("td", call.agent_name),
      node("td", (call.kind === "model" ? "Model: " : "Tool: ") + call.name),
      node("td", (call.succeeded ? "OK" : "Failed") + (call.detail ? ", " + call.detail : ""), call.succeeded ? "" : "bad"),
      node("td", took),
      node("td", call.kind === "model" ? call.input_tokens + " / " + call.output_tokens : "–"),
    );
    return row;
  });
}

async function allEvents(path: string): Promise<RunEvent[]> {
  const events = await api<RunEvent[]>(path + "/events?limit=100");
  while (events.length && events.length % 100 === 0) {
    const last = events[events.length - 1]!.sequence;
    const page = await api<RunEvent[]>(path + "/events?limit=100&after_sequence=" + last);
    if (!page.length) break;
    events.push(...page);
  }
  return events;
}

async function details(): Promise<void> {
  if (!selected) return;
  const ticket = ++generation;
  const path = "/runs/" + selected;
  const [run, tasks, events, evidence, patches, tests, reviews, findings, calls] = await Promise.all([
    api<Run>(path),
    api<Task[]>(path + "/tasks"),
    allEvents(path),
    api<Evidence[]>(path + "/evidence"),
    api<Patch[]>(path + "/patch-proposals"),
    api<TestResult[]>(path + "/tests"),
    api<AutomatedReview[]>(path + "/automated-reviews"),
    api<Finding[]>(path + "/findings"),
    api<Call[]>(path + "/calls"),
  ]);
  const decided = events.some(event => event.event_type.startsWith("review."));
  const review = decided ? await api<Decision>(path + "/review") : null;
  if (ticket !== generation) return;

  button("cancel").disabled = button("decide").disabled = mutating;
  // Redrawing an unchanged run would lose the reader's place in long code.
  const state = JSON.stringify([run, tasks, events.length, calls.length, findings.length, review]);
  if (state === shown) return;
  shown = state;

  const [label, tone, next] = STATUS[run.status] ?? [run.status, "", ""];
  const tokens = calls.reduce((sum, call) => sum + call.input_tokens + call.output_tokens, 0);
  el("kind").textContent = KINDS[run.workflow] + (run.parent_run_id ? " · follow-up run" : "");
  el("title").textContent = run.objective;
  el("status").textContent = label;
  el("status").className = "pill " + tone;
  el("usage").textContent = calls.length + " of " + run.max_tool_calls + " calls used" + (tokens ? " · " + tokens + " tokens" : "");
  const meter = el<HTMLProgressElement>("usage-bar");
  meter.max = run.max_tool_calls;
  meter.value = calls.length;
  el("next-step").textContent = next;
  button("cancel").hidden = TERMINAL.has(run.status);
  fill("tasks", teamCards(tasks, findings, agents), "No tasks yet.");
  const outcome =
    run.workflow === "question" ? questionOutcome(run.report, evidence)
    : run.workflow === "risk" ? riskOutcome(run.report)
    : repairOutcome(run.report, patches, tests, reviews, findings);
  el("result-title").textContent = TITLES[run.workflow];
  fill("outcome", outcome);
  el("result").hidden = !outcome.length;
  fill("findings", findingItems(findings), "No findings yet.");
  fill("evidence", evidenceItems(evidence), "No evidence yet.");
  fill("calls", callRows(calls));
  const trail = events.filter(event => event.event_type !== "task.dependency_added");
  el("event-count").textContent = String(trail.length);
  fill("events", trail.map(event => node("li", event.summary)));
  el("review").hidden = run.status !== "awaiting_review";
  const verbs = { approve: "approve", reject: "reject", investigate: "investigate further" };
  el("saved-review").textContent = review ? "You chose to " + verbs[review.decision] + ": " + review.comment : "";
  button("follow-up").hidden = review?.decision !== "investigate";
  el("decision-panel").hidden = run.status !== "awaiting_review" && !review;
  if (TERMINAL.has(run.status) && live) {
    live.close();
    live = null;
  }
}

async function change(work: () => Promise<unknown>, done: string): Promise<void> {
  if (!selected || mutating) return;
  mutating = true;
  button("cancel").disabled = button("decide").disabled = button("follow-up").disabled = true;
  try {
    await work();
    message(done);
  } catch (error) {
    message((error as Error).message);
  } finally {
    mutating = false;
    button("follow-up").disabled = false;
    await guard(async () => {
      await details();
      await runs();
    });
  }
}

const chosen = (form: string, name: string): string =>
  el<HTMLFormElement>(form).querySelector<HTMLInputElement>(`input[name=${name}]:checked`)?.value ?? "";
const workflow = () => chosen("create", "workflow") as Workflow;

function syncForm(): void {
  const kind = workflow();
  const risk = kind === "risk";
  const question = kind === "question";
  el("question-fields").hidden = !question;
  el("repair-fields").hidden = kind !== "repair";
  el("risk-fields").hidden = !risk;
  field("repo-url").required = field("question").required = question;
  field("objective").required = kind === "repair";
  const limits = question ? QUESTION_LIMITS : LIMITS;
  el("limits").textContent = "Limits: " + limits.max_duration_seconds / 60 + " minutes, " + limits.max_retries + " retries, " + limits.max_tool_calls + " tool and model calls.";
  el("risk-signal").textContent = riskCases.find(item => item.id === field("risk-case").value)?.signal ?? "";
  button("submit").disabled = !question && (risk ? !riskCases.length : !el<HTMLSelectElement>("repository").options.length);
}

function submission(): Promise<Run> {
  const kind = workflow();
  if (kind === "question") {
    return post<Run>("/runs/question", {
      repository_url: field("repo-url").value,
      question: field("question").value,
      limits: QUESTION_LIMITS,
    });
  }
  if (kind === "risk") {
    const failure = field("simulate").value;
    return post<Run>("/runs/risk", {
      case_id: field("risk-case").value,
      limits: LIMITS,
      ...(failure ? { simulate_failure: failure } : {}),
    });
  }
  const approved = field("repair-case").value;
  return post<Run>("/runs", {
    repository_id: field("repository").value,
    objective: field("objective").value,
    limits: LIMITS,
    ...(approved ? { case_id: approved } : {}),
  });
}

function options(id: string, items: [string, string][], first?: string): void {
  const all: [string, string][] = first ? [["", first], ...items] : items;
  el(id).replaceChildren(
    ...all.map(([value, text]) => {
      const option = node("option", text);
      option.value = value;
      return option;
    }),
  );
}

function showRuntime(runtime: Runtime): void {
  const where = runtime.model_is_local ? " (on this computer)" : runtime.source_may_leave_machine ? " (hosted, may receive source)" : " (hosted, never sees source)";
  const model = runtime.model_provider === "none" ? "no AI model, rule-based agents only" : runtime.model_provider + " " + runtime.model_name + where;
  const router = runtime.router_ready ? "fine-tuned adapter" : runtime.router_configured ? "keyword rules (adapter offline)" : "keyword rules";
  el("runtime").textContent = "Model: " + model + " · Risk routing: " + router;
}

function showRegistry(cards: AgentCard[]): void {
  const group = (card: AgentCard) => CAPABILITY_GROUPS[card.capabilities[0]?.split(".")[0] ?? ""] ?? "Other";
  const order = Object.values(CAPABILITY_GROUPS);
  const sorted = [...cards].sort(
    (a, b) => order.indexOf(group(a)) - order.indexOf(group(b)) || (a.capabilities[0] ?? "").localeCompare(b.capabilities[0] ?? ""),
  );
  const rows: Node[] = [];
  let heading = "";
  for (const card of sorted) {
    if (group(card) !== heading) {
      heading = group(card);
      const title = node("tr", "", "group");
      const cell = node("th", heading);
      cell.colSpan = 4;
      title.append(cell);
      rows.push(title);
    }
    const row = node("tr");
    const mode = node("td");
    mode.append(modeBadge(card.execution_mode));
    row.append(node("td", card.name), mode, node("td", card.capabilities.join(", ")), node("td", card.description));
    rows.push(row);
  }
  fill("registry", rows);
}

async function authenticate(path: "login" | "signup"): Promise<void> {
  if (!el<HTMLFormElement>("credentials").reportValidity()) return;
  const body: Record<string, string> = { username: field("username").value, password: field("password").value };
  if (path === "signup") body.invite_code = field("invite").value;
  await guard(async () => {
    await post("/auth/" + path, body);
    location.reload();
  });
}

el("create").onchange = event => {
  const target = event.target as HTMLInputElement;
  if (target.id === "repair-case") {
    const picked = repairCases.find(item => item.id === target.value);
    if (picked) field("objective").value = picked.objective;
  }
  syncForm();
};
el("create").onsubmit = event => {
  event.preventDefault();
  button("submit").disabled = true;
  void guard(async () => {
    const run = await submission();
    selectRun(run.id);
    message("");
    await details();
    await runs();
  }).finally(syncForm);
};
el("review").onsubmit = event => {
  event.preventDefault();
  void change(
    () => post("/runs/" + selected + "/review", { decision: chosen("review", "decision"), comment: field("comment").value }),
    "Decision recorded.",
  );
};
el("cancel").onclick = () => {
  if (confirm("Cancel this run?")) void change(() => post("/runs/" + selected + "/cancel"), "Run cancelled.");
};
el("follow-up").onclick = () =>
  void change(async () => {
    const run = await post<Run>("/runs/" + selected + "/follow-up");
    selectRun(run.id);
  }, "Follow-up swarm queued.");
el("back").onclick = () => {
  selectRun(null);
  void guard(runs);
};
el("refresh").onclick = () =>
  void guard(async () => {
    await runs();
    await details();
    showRuntime(await api<Runtime>("/runtime"));
  });
el("credentials").onsubmit = event => {
  event.preventDefault();
  void authenticate("login");
};
el("signup").onclick = () => void authenticate("signup");
el("logout").onclick = () =>
  void guard(async () => {
    await post("/auth/logout");
    location.reload();
  });

async function start(): Promise<void> {
  const identity = await api<Identity>("/auth/me");
  const signedOut = identity.mode === "accounts" && !identity.username;
  el("sign-in").hidden = !signedOut;
  el("workspace").hidden = signedOut;
  el("account").hidden = !identity.username;
  el("who").textContent = identity.username ?? "";
  if (signedOut) {
    el("runtime").textContent = "";
    return;
  }
  const [repositories, runtime, cards, repair, risk] = await Promise.all([
    api<Repository[]>("/repositories"),
    api<Runtime>("/runtime"),
    api<AgentCard[]>("/agents"),
    api<RepairCase[]>("/repair-cases"),
    api<RiskCase[]>("/risk-cases"),
  ]);
  repairCases = repair;
  riskCases = risk;
  for (const card of cards) agents.set(card.id, card);
  showRuntime(runtime);
  options("repository", repositories.map(item => [item.id, item.display_name]));
  options("repair-case", repair.map(item => [item.id, item.title + (item.is_local_project ? " (your project)" : "")]), "Match from my objective");
  options("risk-case", risk.map(item => [item.id, item.title]));
  showRegistry(cards);
  syncForm();
  if (!repositories.length) message("No repository is enrolled. Run the seed command from the README first.");
  await runs();
}

void guard(start);
window.setInterval(() => {
  if (polling || document.hidden || mutating || !selected || !live) return;
  polling = true;
  void guard(details).finally(() => {
    polling = false;
  });
}, 5000);

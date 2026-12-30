// The screen: start a run, watch the team work, and record a decision.
import { el, facts, fill, modeBadge, node } from "./dom.js";
import { questionOutcome, repairOutcome, riskOutcome } from "./outcome.js";
import { taskGraph } from "./graph.js";
import { chosenAgents, fillForm, formValues, limitChoice, showOwnAgents } from "./own.js";
import { drawSwarm } from "./swarm.js";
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
  OwnAgent,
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
  question: "Repository question",
  risk: "Risk investigation, fictional data",
  repair: "Code repair",
};
const TITLES: Record<Workflow, string> = {
  question: "Answer",
  risk: "Provisional insight",
  repair: "Patch and verification",
};
const ACTIVE = new Set(["planning", "executing"]);
const TERMINAL = new Set(["completed", "failed", "cancelled", "needs_investigation"]);
const STATUS: Record<string, [string, string, string]> = {
  queued: ["Queued", "", "Waiting for the worker to pick this up."],
  planning: ["Planning", "warn", "Choosing the team."],
  executing: ["Working", "warn", "The team is working. This page updates by itself."],
  awaiting_review: ["Needs your decision", "warn", "The team has finished. Check the result, then decide."],
  completed: ["Approved", "good", "You approved this result. Nothing was merged or deployed."],
  failed: ["Closed", "bad", "This run could not continue."],
  cancelled: ["Cancelled", "", "This run was cancelled."],
  needs_investigation: ["Needs investigation", "bad", "The team could not finish this alone."],
};
const CAPABILITY_GROUPS: Record<string, string> = {
  repo: "Questions about a repository",
  python: "Code repair",
  risk: "Risk investigation",
};

type View = "ask" | "agents" | "demos";
const VIEW_TITLES = { ask: "Ask about a repository", demos: "Demos" };
// The trace shows what moved the run forward; the audit trail has everything.
const TRACED = /^(run|team|swarm|coordinator|recruitment|repository|review|routing)\.|^model\.withheld$|^task\.(completed|failed|skipped)$/;
const WORKER_PATIENCE = 20_000;

let view: View = "ask";
let recent: Run[] = [];
let current: Run | null = null;
let selected: string | null = null;
let generation = 0;
let live: EventSource | null = null;
let mutating = false;
let polling = false;
let pending: number | null = null;
let shown = "";
let hasModel = false;
let workerStartsItself = false;
let editing: OwnAgent | null = null;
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
  if (response.status === 204) return undefined as T;
  let data: unknown;
  try {
    data = await response.json();
  } catch {
    throw new Error("The server returned an unreadable response (" + response.status + "). Try again.");
  }
  if (response.status === 401 && !path.startsWith("/auth/")) {
    // The session ended while the page was open, so show the sign-in form.
    location.reload();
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
  current = null;
  layout();
  // Something else is on screen now, so begin at its top.
  window.scrollTo(0, 0);
  if (id === null) return;
  el("title").textContent = "Loading…";
  for (const part of ["kind", "status", "usage", "next-step", "facts", "usage-bar", "trace", "graph", "tasks", "outcome", "findings", "evidence", "calls", "events", "saved-review"]) {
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

/** Show the parts of the page that belong to the chosen tab or run. */
function layout(): void {
  const open = selected !== null;
  el("run").hidden = el("usage-panel").hidden = el("trace-panel").hidden = !open;
  el("start").hidden = open || view === "agents";
  el("agents").hidden = open || view !== "agents";
  for (const tab of el("nav").querySelectorAll<HTMLButtonElement>("button")) {
    if (tab.dataset.view === view && !open) tab.setAttribute("aria-current", "page");
    else tab.removeAttribute("aria-current");
  }
  if (view !== "agents") el("start-title").textContent = VIEW_TITLES[view];
  syncForm();
}

function show(next: View): void {
  view = next;
  message("");
  selectRun(null);
  void guard(runs);
}

function ago(time: string): string {
  const minutes = Math.floor((Date.now() - Date.parse(time)) / 60_000);
  if (minutes < 1) return "now";
  if (minutes < 60) return minutes + " min";
  return minutes < 1440 ? Math.floor(minutes / 60) + " h" : Math.floor(minutes / 1440) + " d";
}

async function runs(): Promise<void> {
  recent = await api<Run[]>("/runs?limit=30");
  const items = recent.filter(run => (run.workflow === "question") === (view !== "demos")).map(run => {
    const [label, tone] = STATUS[run.status] ?? [run.status, ""];
    const item = node("button", "", "run-item");
    item.type = "button";
    const state = node("span", "", "state " + tone);
    state.append(node("span", "", "dot"), label);
    item.append(node("span", run.objective, "objective"), state, node("span", ago(run.created_at), "when"));
    item.onclick = () => {
      selectRun(run.id);
      void guard(async () => {
        await details();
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

function drawUsage(run: Run, calls: Call[]): void {
  // One tick for every call the run may make; lit ticks are used.
  const ticks = Array.from({ length: run.max_tool_calls }, (_, index) => {
    const call = calls[index];
    return node("i", "", call ? (call.succeeded ? call.kind : "failed") : "");
  });
  fill("usage-bar", ticks);
  el("usage-bar").setAttribute("aria-label", calls.length + " of " + run.max_tool_calls + " calls used");
  const tokens = calls.reduce((sum, call) => sum + call.input_tokens + call.output_tokens, 0);
  facts("usage", [
    ["Calls", calls.length + "/" + run.max_tool_calls],
    ["Tokens", tokens < 10_000 ? String(tokens) : Math.round(tokens / 1000) + "k"],
    ["Failed", String(calls.filter(call => !call.succeeded).length)],
  ]);
}

function drawTrace(events: RunEvent[]): void {
  // Newest first, so a running team is followed without scrolling.
  const items = events.filter(event => TRACED.test(event.event_type)).reverse().map(event => {
    const bad = /failed|timed_out|denied|skipped|unavailable|escalated/.test(event.event_type);
    const item = node("li", "", bad ? "bad" : "");
    const at = new Date(event.occurred_at);
    const time = node("time", at.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false }));
    time.dateTime = event.occurred_at;
    item.title = event.summary;
    item.append(time, node("span", event.summary));
    return item;
  });
  fill("trace", items);
}

function elapsed(run: Run, events: RunEvent[]): string {
  const start = events.find(event => event.event_type === "run.planning_started");
  if (!start) return "–";
  // Waiting for a person is not working time.
  const end = events.find(event => /^(run\.(awaiting_review|cancelled|timed_out)|swarm\.dissolved)$/.test(event.event_type));
  const stop = end?.occurred_at ?? run.ended_at;
  const seconds = Math.max(0, Math.round(((stop ? Date.parse(stop) : Date.now()) - Date.parse(start.occurred_at)) / 1000));
  return seconds < 60 ? seconds + "s" : Math.floor(seconds / 60) + "m " + (seconds % 60) + "s";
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
  current = run;
  const waiting = run.status === "queued" && Date.now() - Date.parse(run.created_at) > WORKER_PATIENCE;
  if (waiting) recent = await api<Run[]>("/runs?limit=30");
  if (ticket !== generation) return;
  const busy = recent.some(item => item.id !== run.id && ACTIVE.has(item.status));
  const stuck = !waiting ? "" : busy
    ? "Waiting for another run to finish."
    : workerStartsItself ? "The agents are starting. This can take a minute or two."
    : "Still waiting. Is the worker running? Start it in a second terminal.";
  // Redrawing an unchanged run would lose the reader's place in long code.
  const state = JSON.stringify([run, tasks, events.length, calls.length, findings.length, review, stuck]);
  if (state === shown) return;
  shown = state;

  let [label, tone, next] = STATUS[run.status] ?? [run.status, "", ""];
  if (review?.decision === "reject") [label, next] = ["Rejected", "You rejected this result."];
  if (review?.decision === "investigate") next = "You asked for more work.";
  if (stuck) next = stuck;
  el("kind").textContent = KINDS[run.workflow] + (run.parent_run_id ? " · follow-up run" : "");
  el("title").textContent = run.objective;
  el("status").textContent = label;
  el("status").className = "tag " + tone;
  const done = tasks.filter(task => task.status === "completed").length;
  const members = new Set(tasks.flatMap(task => task.assignments.map(item => item.agent_id)));
  facts("facts", [
    ...(run.report?.confidence ? [["Confidence", run.report.confidence] as [string, string]] : []),
    ["Steps done", done + "/" + tasks.length],
    ["Agents", String(members.size)],
    ["Time", elapsed(run, events)],
  ]);
  drawUsage(run, calls);
  drawTrace(events);
  el("next-step").textContent = next;
  button("cancel").hidden = TERMINAL.has(run.status);
  button("again").hidden = run.workflow !== "question" || !TERMINAL.has(run.status);
  fill("graph", taskGraph(tasks, agents));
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
  // A run has at most one follow-up.
  const followed = recent.some(item => item.parent_run_id === run.id);
  button("follow-up").hidden = review?.decision !== "investigate" || followed;
  el("decision-panel").hidden = run.status !== "awaiting_review" && !review;
  // From here only the person can change the run. Listening on would keep the host awake.
  if (live && run.status !== "queued" && !ACTIVE.has(run.status)) {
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
const workflow = () => (view === "demos" ? chosen("create", "workflow") : "question") as Workflow;

function syncForm(): void {
  const kind = workflow();
  const risk = kind === "risk";
  const question = kind === "question";
  el("question-fields").hidden = !question;
  el("demo-fields").hidden = question;
  el("repair-fields").hidden = kind !== "repair";
  el("risk-fields").hidden = !risk;
  field("repo-url").required = field("question").required = question;
  field("objective").required = kind === "repair";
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
      agent_ids: chosenAgents(),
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
  const none = runtime.model_provider === "none";
  facts("runtime", [
    ["AI model", none ? "None, rule-based agents only" : runtime.model_name],
    ...(none ? [] : [["Runs on", runtime.model_is_local ? "This computer" : runtime.model_provider] as [string, string]]),
    ["Repository code", none || runtime.model_is_local ? "Stays on this computer" : runtime.source_may_leave_machine ? "Sent to " + runtime.model_provider : "Never sent"],
    ["Search", runtime.embedding_model ? "By meaning and words" : "By words"],
    ...(runtime.router_configured
      ? [["Risk routing", runtime.router_ready ? "Fine-tuned adapter" : "Rules (adapter offline)"] as [string, string]]
      : []),
  ]);
  hasModel = runtime.model_provider !== "none";
  workerStartsItself = runtime.worker_starts_itself;
  const repair = el<HTMLInputElement>("workflow-repair");
  repair.closest("label")!.hidden = !runtime.repair_enabled;
  if (!runtime.repair_enabled && repair.checked) field("workflow-risk").checked = true;
}

function showRegistry(cards: AgentCard[]): void {
  const group = (card: AgentCard) => CAPABILITY_GROUPS[card.capabilities[0]?.split(".")[0] ?? ""] ?? "Other";
  const order = Object.values(CAPABILITY_GROUPS);
  // People's own agents have their own list.
  const sorted = cards.filter(card => !card.capabilities[0]?.startsWith("own.")).sort(
    (a, b) => order.indexOf(group(a)) - order.indexOf(group(b)) || (a.capabilities[0] ?? "").localeCompare(b.capabilities[0] ?? ""),
  );
  const rows: Node[] = [];
  let heading = "";
  for (const card of sorted) {
    if (group(card) !== heading) {
      heading = group(card);
      const title = node("tr", "", "group");
      const cell = node("th", heading);
      cell.colSpan = 3;
      title.append(cell);
      rows.push(title);
    }
    const row = node("tr");
    const mode = node("td");
    mode.append(modeBadge(card.execution_mode));
    row.append(node("td", card.name), mode, node("td", card.description));
    rows.push(row);
  }
  fill("registry", rows);
}

async function loadAgents(): Promise<void> {
  const [cards, own] = await Promise.all([api<AgentCard[]>("/agents"), api<OwnAgent[]>("/own-agents")]);
  // Replaced versions stay known, so an open run keeps their names.
  for (const card of cards) agents.set(card.id, card);
  showRegistry(cards);
  showOwnAgents(own, hasModel, startEditing, removeAgent);
}

function startEditing(agent: OwnAgent | null): void {
  editing = agent;
  fillForm(agent);
  if (agent) field("own-name").focus();
}

function removeAgent(agent: OwnAgent): void {
  if (!confirm("Remove " + agent.name + "? Runs it worked on keep their record.")) return;
  void guard(async () => {
    await api("/own-agents/" + agent.id, { method: "DELETE" });
    if (editing?.id === agent.id) startEditing(null);
    await loadAgents();
    message(agent.name + " was removed.");
  });
}

async function saveAgent(): Promise<void> {
  const values = formValues();
  await api<OwnAgent>("/own-agents" + (editing ? "/" + editing.id : ""), {
    method: editing ? "PUT" : "POST",
    body: JSON.stringify(values),
  });
  startEditing(null);
  await loadAgents();
  message(values.name.trim() + " is ready. Tick it when you ask a question.");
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
  limitChoice();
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
el("own-form").onsubmit = event => {
  event.preventDefault();
  button("own-save").disabled = true;
  void guard(saveAgent).finally(() => {
    button("own-save").disabled = false;
  });
};
el("own-cancel").onclick = () => startEditing(null);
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
el("nav").onclick = event => {
  const next = (event.target as HTMLElement).dataset.view;
  if (next) show(next as View);
};
el("graph").onclick = () => {
  el<HTMLDetailsElement>("steps").open = true;
};
el("again").onclick = () => {
  const run = current;
  show("ask");
  if (!run) return;
  field("repo-url").value = run.options.repository_url ?? "";
  field("question").value = run.objective;
  field("question").focus();
};
el("refresh").onclick = () =>
  void guard(async () => {
    message("");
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
    el("workspace").hidden = true;
    return;
  }
  const [repositories, runtime, repair, risk] = await Promise.all([
    api<Repository[]>("/repositories"),
    api<Runtime>("/runtime"),
    api<RepairCase[]>("/repair-cases"),
    api<RiskCase[]>("/risk-cases"),
  ]);
  repairCases = repair;
  riskCases = risk;
  showRuntime(runtime);
  await loadAgents();
  options("repository", repositories.map(item => [item.id, item.display_name]));
  options("repair-case", repair.map(item => [item.id, item.title + (item.is_local_project ? " (your project)" : "")]), "Match from my objective");
  options("risk-case", risk.map(item => [item.id, item.title]));
  syncForm();
  el("repair-hint").hidden = repositories.length > 0;
  drawSwarm(el<HTMLCanvasElement>("swarm"));
  await runs();
}

void guard(start);
window.setInterval(() => {
  if (polling || document.hidden || mutating) return;
  // The open run, or the list while something in it is still moving.
  const active = recent.some(run => run.status === "queued" || ACTIVE.has(run.status));
  const work = selected ? (live ? details : null) : active ? runs : null;
  if (!work) return;
  polling = true;
  void guard(work).finally(() => {
    polling = false;
  });
}, 5000);

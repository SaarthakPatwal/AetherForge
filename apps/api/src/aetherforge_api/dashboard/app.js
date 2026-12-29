"use strict";
const el = id => document.getElementById(id);
const LIMITS = {max_duration_seconds: 300, max_retries: 3, max_tool_calls: 30};
// Reading a repository takes more steps than a bundled case.
const QUESTION_LIMITS = {max_duration_seconds: 900, max_retries: 3, max_tool_calls: 50};
const KINDS = {question: "Question about a repository", risk: "Risk investigation, fictional data", repair: "Code repair"};
const TITLES = {question: "Answer", risk: "Provisional insight", repair: "Patch and verification"};
const TERMINAL = new Set(["completed", "failed", "cancelled", "needs_investigation"]);
const STATUS = {
  queued: ["Queued", "", "Waiting for the worker to pick this up."],
  planning: ["Planning", "warn", "The coordinator is planning and assembling a team."],
  executing: ["Working", "warn", "The swarm is working. This page updates by itself."],
  awaiting_review: ["Needs your decision", "warn", "The swarm has finished. Check the result below, then record your decision."],
  completed: ["Approved", "good", "You approved this result. Nothing was merged or deployed."],
  failed: ["Closed without approval", "bad", "This result was rejected or the run could not continue."],
  cancelled: ["Cancelled", "", "This run was cancelled."],
  needs_investigation: ["Needs investigation", "bad", "The swarm could not finish this alone, or you asked for more work."],
};
const MODES = {model: "AI model", rules: "Rules", tool: "Tool"};
const TASK = {completed: ["Done", "good"], failed: ["Failed", "bad"], running: ["Working", "warn"], assigned: ["Assigned", ""], ready: ["Waiting", ""], pending: ["Waiting", ""], blocked: ["Blocked", "bad"], cancelled: ["Cancelled", ""]};
let selected = null, generation = 0, live = null, mutating = false, polling = false;
let repairCases = [], riskCases = [];
const agents = new Map();

// All text from the API goes through textContent, so stored text is never run as HTML.
function node(tag, text = "", className = "") {
  const item = document.createElement(tag);
  if (text !== "") item.textContent = text;
  if (className) item.className = className;
  return item;
}
function fill(id, items, emptyText) {
  el(id).replaceChildren(...(items.length || !emptyText ? items : [node("p", emptyText, "muted")]));
}
const message = text => { el("message").textContent = text; };
const guard = work => work().catch(error => message(error.message));

async function api(path, options = {}) {
  const response = await fetch("/api/v1" + path, {signal: AbortSignal.timeout(15000), headers: {"Content-Type": "application/json"}, ...options});
  let data;
  try { data = await response.json(); }
  catch { throw new Error("The server returned an unreadable response (" + response.status + "). Try again."); }
  if (!response.ok) throw new Error(data.message || "The request failed (" + response.status + ").");
  return data;
}
const post = (path, body) => api(path, {method: "POST", ...(body ? {body: JSON.stringify(body)} : {})});

function selectRun(id) {
  if (live) live.close();
  live = null; selected = id; generation++;
  el("comment").value = "";
  // Nothing is preselected, so a decision is always a deliberate choice.
  for (const choice of el("review").elements.decision) choice.checked = false;
  el("empty").hidden = id !== null;
  el("run").hidden = id === null;
  if (id === null) return;
  el("title").textContent = "Loading…";
  for (const part of ["kind", "status", "usage", "next-step", "tasks", "outcome", "findings", "evidence", "calls", "events", "saved-review"]) el(part).replaceChildren();
  el("cancel").disabled = el("decide").disabled = true;
  if (typeof EventSource === "undefined") return;
  live = new EventSource("/api/v1/runs/" + encodeURIComponent(id) + "/stream");
  live.addEventListener("run-event", () => { if (selected === id && !mutating) refreshSoon(); });
}
let pending = null;
function refreshSoon() {
  // A burst of events needs one refresh, not one per event.
  if (pending === null) pending = setTimeout(() => { pending = null; guard(details); }, 250);
}

async function runs() {
  const records = await api("/runs?limit=30");
  fill("runs", records.map(run => {
    const button = node("button", run.objective);
    button.type = "button";
    button.setAttribute("aria-current", String(run.id === selected));
    button.append(node("span", ({question: "Question", risk: "Risk"}[run.workflow] || "Repair") + " · " + (STATUS[run.status] || [run.status])[0]));
    button.onclick = () => { selectRun(run.id); guard(async () => { await details(); await runs(); }); };
    return button;
  }), "No runs yet.");
}

function modeBadge(mode) { return node("span", MODES[mode] || mode, "mode " + mode); }

function taskItems(tasks) {
  const started = task => task.assignments[0]?.assigned_at || "9";
  return [...tasks].sort((a, b) => started(a).localeCompare(started(b))).map(task => {
    const item = node("li"), [label, tone] = TASK[task.status] || [task.status, ""];
    const body = node("div");
    body.append(node("strong", task.title));
    for (const assignment of task.assignments) {
      const agent = agents.get(assignment.agent_id), line = node("p");
      line.append(node("span", (agent?.name || "Retired agent") + " "));
      if (agent) line.append(modeBadge(agent.execution_mode));
      if (assignment.status === "failed") line.append(node("span", " failed and was replaced or stopped", "bad"));
      body.append(line);
      if (assignment.selection_reason) body.append(node("p", "Why: " + assignment.selection_reason, "muted"));
    }
    item.append(node("span", label, "status " + tone), body);
    return item;
  });
}

function diffBlock(text) {
  const block = node("pre");
  for (const line of text.split("\n")) {
    const kind = /^(\+\+\+|---)/.test(line) ? "" : line[0] === "+" ? "add" : line[0] === "-" ? "del" : "";
    block.append(node("span", line + "\n", kind));
  }
  return block;
}

function listBlock(title, values) {
  if (!values || !values.length) return [];
  const list = node("ul");
  list.append(...values.map(value => node("li", value)));
  return [node("h3", title), list];
}

function repairOutcome(run, patches, tests, reviews, findings) {
  const output = [];
  const latest = patches.at(-1);
  if (latest) {
    const author = findings.filter(item => item.kind === "patch").at(-1);
    if (author) {
      const line = node("p", "Patch by " + author.agent_name + " ");
      line.append(modeBadge(author.execution_mode));
      if (author.execution_mode !== "model") line.append(" This patch was not written by an AI model.");
      output.push(line);
    }
    output.push(node("p", latest.summary));
    output.push(node("h3", patches.length > 1 ? "Latest proposed patch (attempt " + patches.length + ")" : "Proposed patch"), diffBlock(latest.diff));
  }
  const pair = node("div", "", "pair");
  for (const test of tests.slice(-2)) {
    const box = node("div"), passed = test.exit_code === 0;
    box.append(node("h3", (test.phase === "baseline" ? "Before the patch: " : "After the patch: ") + (passed ? "checks pass" : "checks fail"), passed ? "good" : "bad"));
    box.append(node("pre", test.output));
    pair.append(box);
  }
  if (pair.childElementCount) output.push(pair);
  for (const review of reviews.slice(-1)) {
    output.push(node("h3", "Advisory review: " + (review.verdict === "pass" ? "no objection" : "concern raised")));
    output.push(node("p", review.summary), node("p", review.reviewer_model + ". This review does not count as approval.", "cites"));
  }
  if (run.report) output.push(...listBlock("Problems along the way", run.report.issues));
  return output;
}

function riskOutcome(report) {
  if (!report) return [];
  const output = [];
  if (report.insight) output.push(node("p", report.insight));
  if (report.confidence) output.push(node("p", "Severity: " + report.severity + " · Confidence: " + report.confidence, "status"));
  output.push(...listBlock("Why this confidence", report.confidence_reasons));
  output.push(...listBlock("Contradictions", (report.contradictions || []).map(item => item.statements.join(" But: ") + " (" + item.evidence_ids.join(", ") + ")")));
  output.push(...listBlock("Claims the challenger disputes", report.unsupported_claims));
  output.push(...listBlock("Open questions", report.open_questions));
  output.push(...listBlock("Problems along the way", report.issues));
  if (report.cited_evidence?.length) output.push(node("p", "Cites: " + report.cited_evidence.join(", "), "cites"));
  return output;
}
function questionOutcome(report, evidence) {
  if (!report) return [];
  const output = [];
  if (report.repository) output.push(node("p", report.repository + " at " + report.commit.slice(0, 8), "cites"));
  if (report.cause) output.push(node("p", report.cause));
  if (report.confidence) output.push(node("p", "Confidence: " + report.confidence, "status"));
  output.push(...listBlock("Why this confidence", report.confidence_reasons));
  output.push(...listBlock("Files to change", report.files));
  if (report.suggested_change) output.push(node("h3", "Suggested change (not run or tested)"), node("pre", report.suggested_change));
  if (report.challenge) output.push(node("h3", "Challenger: " + (report.verdict === "pass" ? "no objection" : "concern")), node("p", report.challenge));
  for (const record of evidence.filter(item => (report.cited_evidence || []).includes(item.citation_id))) {
    output.push(node("h3", record.source_ref), node("pre", String(record.details?.text || record.summary)));
  }
  output.push(...listBlock("Problems along the way", report.issues));
  return output;
}

async function details() {
  if (!selected) return;
  const ticket = ++generation, path = "/runs/" + selected;
  const names = ["", "/tasks", "/events?limit=100", "/evidence", "/patch-proposals", "/tests", "/automated-reviews", "/findings", "/calls"];
  const [run, tasks, firstEvents, evidence, patches, tests, reviews, findings, calls] = await Promise.all(names.map(name => api(path + name)));
  const events = [...firstEvents];
  while (events.length && events.length % 100 === 0) {
    const page = await api(path + "/events?limit=100&after_sequence=" + events.at(-1).sequence);
    if (!page.length) break;
    events.push(...page);
  }
  const decided = events.some(event => event.event_type.startsWith("review."));
  const review = decided ? await api(path + "/review") : null;
  if (ticket !== generation) return;

  const [label, tone, next] = STATUS[run.status] || [run.status, "", ""];
  const tokens = calls.reduce((sum, call) => sum + call.input_tokens + call.output_tokens, 0);
  el("kind").textContent = KINDS[run.workflow] + (run.parent_run_id ? " · follow-up run" : "");
  el("title").textContent = run.objective;
  el("status").textContent = label; el("status").className = "status " + tone;
  el("usage").textContent = calls.length + " of " + run.max_tool_calls + " calls used" + (tokens ? " · " + tokens + " tokens" : "");
  el("next-step").textContent = next;
  el("cancel").hidden = TERMINAL.has(run.status);
  el("cancel").disabled = mutating;
  fill("tasks", taskItems(tasks), "No tasks yet.");
  const outcome = run.workflow === "question" ? questionOutcome(run.report, evidence)
    : run.workflow === "risk" ? riskOutcome(run.report) : repairOutcome(run, patches, tests, reviews, findings);
  el("result-title").textContent = TITLES[run.workflow];
  fill("outcome", outcome, "Nothing to show yet.");
  fill("findings", findings.map(finding => {
    const item = node("div", "", "item"), head = node("div");
    head.append(node("strong", finding.agent_name + " "), modeBadge(finding.execution_mode), node("span", " " + finding.confidence + " confidence", "muted"));
    item.append(head, node("p", finding.summary), node("p", "Cites: " + (finding.citations.join(", ") || "nothing"), "cites"));
    return item;
  }), "No findings yet.");
  fill("evidence", evidence.map(record => {
    const item = node("div", "", "item");
    item.append(node("strong", record.citation_id || record.kind), node("p", record.summary), node("p", record.source_ref, "cites"));
    return item;
  }), "No evidence yet.");
  fill("calls", calls.map(call => {
    const row = node("tr");
    row.append(node("td", call.agent_name), node("td", (call.kind === "model" ? "Model: " : "Tool: ") + call.name), node("td", (call.succeeded ? "OK" : "Failed") + (call.detail ? ", " + call.detail : ""), call.succeeded ? "" : "bad"),
      node("td", call.duration_ms < 1000 ? call.duration_ms + " ms" : (call.duration_ms / 1000).toFixed(1) + " s"), node("td", call.kind === "model" ? call.input_tokens + " / " + call.output_tokens : "–"));
    return row;
  }));
  const trail = events.filter(event => event.event_type !== "task.dependency_added");
  el("event-count").textContent = trail.length;
  fill("events", trail.map(event => node("li", event.summary)));
  el("review").hidden = run.status !== "awaiting_review";
  el("decide").disabled = mutating;
  el("saved-review").textContent = review ? "You chose to " + ({approve: "approve", reject: "reject", investigate: "investigate further"})[review.decision] + ": " + review.comment : "";
  el("follow-up").hidden = review?.decision !== "investigate";
  el("decision-panel").hidden = run.status !== "awaiting_review" && !review;
  if (TERMINAL.has(run.status) && live) { live.close(); live = null; }
}

async function change(work, done) {
  if (!selected || mutating) return;
  mutating = true;
  el("cancel").disabled = el("decide").disabled = el("follow-up").disabled = true;
  try { await work(); message(done); }
  catch (error) { message(error.message); }
  finally { mutating = false; el("follow-up").disabled = false; await guard(async () => { await details(); await runs(); }); }
}

const workflow = () => el("create").elements.workflow.value;
function syncForm() {
  const kind = workflow(), risk = kind === "risk", question = kind === "question";
  el("question-fields").hidden = !question;
  el("repair-fields").hidden = kind !== "repair"; el("risk-fields").hidden = !risk;
  el("repo-url").required = el("question").required = question;
  el("objective").required = kind === "repair";
  const limits = question ? QUESTION_LIMITS : LIMITS;
  el("limits").textContent = "Limits: " + limits.max_duration_seconds / 60 + " minutes, " + limits.max_retries + " retries, " + limits.max_tool_calls + " tool and model calls.";
  el("risk-signal").textContent = riskCases.find(item => item.id === el("risk-case").value)?.signal || "";
  el("submit").disabled = !question && (risk ? !riskCases.length : !el("repository").options.length);
}
el("create").onchange = event => {
  if (event.target.id === "repair-case") {
    const chosen = repairCases.find(item => item.id === event.target.value);
    if (chosen) el("objective").value = chosen.objective;
  }
  syncForm();
};
el("create").onsubmit = async event => {
  event.preventDefault(); el("submit").disabled = true;
  await guard(async () => {
    const run = workflow() === "question"
      ? await post("/runs/question", {repository_url: el("repo-url").value, question: el("question").value, limits: QUESTION_LIMITS})
      : workflow() === "risk"
      ? await post("/runs/risk", {case_id: el("risk-case").value, limits: LIMITS, ...(el("simulate").value ? {simulate_failure: el("simulate").value} : {})})
      : await post("/runs", {repository_id: el("repository").value, objective: el("objective").value, limits: LIMITS, ...(el("repair-case").value ? {case_id: el("repair-case").value} : {})});
    selectRun(run.id); message(""); await details(); await runs();
  });
  syncForm();
};
el("review").onsubmit = event => {
  event.preventDefault();
  change(() => post("/runs/" + selected + "/review", {decision: el("review").elements.decision.value, comment: el("comment").value}), "Decision recorded.");
};
el("cancel").onclick = () => { if (confirm("Cancel this run?")) change(() => post("/runs/" + selected + "/cancel"), "Run cancelled."); };
el("follow-up").onclick = () => change(async () => { const run = await post("/runs/" + selected + "/follow-up"); selectRun(run.id); }, "Follow-up swarm queued.");
el("back").onclick = () => { selectRun(null); guard(runs); };
el("refresh").onclick = () => guard(async () => { await runs(); await details(); showRuntime(await api("/runtime")); });

function options(id, items, first) {
  el(id).replaceChildren(...[...(first ? [["", first]] : []), ...items].map(([value, text]) => { const option = node("option", text); option.value = value; return option; }));
}
function showRuntime(runtime) {
  const model = runtime.model_provider === "none" ? "no AI model, rule-based agents only" : runtime.model_provider + " " + runtime.model_name + (runtime.model_is_local ? " (on this computer)" : runtime.source_may_leave_machine ? " (hosted, may receive source)" : " (hosted, never sees source)");
  const router = runtime.router_ready ? "fine-tuned adapter" : runtime.router_configured ? "keyword rules (adapter offline)" : "keyword rules";
  el("runtime").textContent = "Model: " + model + " · Risk routing: " + router;
}

async function authenticate(path) {
  if (!el("credentials").reportValidity()) return;
  const body = {username: el("username").value, password: el("password").value};
  if (path === "signup") body.invite_code = el("invite").value;
  await guard(async () => { await post("/auth/" + path, body); location.reload(); });
}
el("credentials").onsubmit = event => { event.preventDefault(); authenticate("login"); };
el("signup").onclick = () => authenticate("signup");
el("logout").onclick = () => guard(async () => { await post("/auth/logout"); location.reload(); });

async function start() {
  const identity = await api("/auth/me");
  const signedOut = identity.mode === "accounts" && !identity.username;
  el("sign-in").hidden = !signedOut;
  el("workspace").hidden = signedOut;
  el("account").hidden = !identity.username;
  el("who").textContent = identity.username || "";
  if (signedOut) { el("runtime").textContent = ""; return; }
  const [repositories, runtime, cards, repair, risk] = await Promise.all(["/repositories", "/runtime", "/agents", "/repair-cases", "/risk-cases"].map(path => api(path)));
  repairCases = repair; riskCases = risk;
  for (const card of cards) agents.set(card.id, card);
  showRuntime(runtime);
  options("repository", repositories.map(item => [item.id, item.display_name]));
  options("repair-case", repair.map(item => [item.id, item.title + (item.is_local_project ? " (your project)" : "")]), "Match from my objective");
  options("risk-case", risk.map(item => [item.id, item.title]));
  fill("registry", [...cards].sort((a, b) => a.capabilities[0].localeCompare(b.capabilities[0])).map(card => {
    const row = node("tr"), mode = node("td");
    mode.append(modeBadge(card.execution_mode));
    row.append(node("td", card.name), mode, node("td", card.capabilities.join(", ")), node("td", card.description));
    return row;
  }));
  syncForm();
  if (!repositories.length) message("No repository is enrolled. Run the seed command from the README first.");
  await runs();
}
guard(start);
setInterval(async () => {
  if (polling || document.hidden || mutating || !selected || !live) return;
  polling = true; await guard(details); polling = false;
}, 5000);

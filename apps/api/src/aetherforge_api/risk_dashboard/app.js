const element = (id) => document.getElementById(id);

async function readJSON(path) {
  const response = await fetch(path, { headers: { Accept: "application/json" } });
  if (!response.ok) throw new Error(`The demo request failed (${response.status}).`);
  return response.json();
}

function fillList(id, values) {
  const list = element(id);
  list.replaceChildren();
  for (const value of values) {
    const item = document.createElement("li");
    item.textContent = value;
    list.append(item);
  }
}

async function showCase(id) {
  element("message").textContent = "Investigating the selected synthetic case…";
  try {
    const report = await readJSON(`/api/v1/risk-demo/cases/${encodeURIComponent(id)}/report`);
    element("signal").textContent = report.signal;
    element("status").textContent = `Status: ${report.status.replaceAll("_", " ")} · Confidence: ${report.confidence}`;
    fillList("agents", report.recruited_agents);
    fillList("findings", report.findings.map((finding) => `${finding.summary} Cites: ${finding.evidence_ids.join(", ") || "none"}.`));
    fillList("concerns", [...report.contradictions, ...report.unresolved_questions]);
    fillList("audit", report.audit);
    element("boundary").textContent = "The provisional report stops for human review. This page cannot approve, merge, deploy, or store a risk decision.";
    element("message").textContent = "";
  } catch (error) {
    element("message").textContent = error.message;
  }
}

async function start() {
  try {
    const cases = await readJSON("/api/v1/risk-demo/cases");
    const container = element("cases");
    container.replaceChildren();
    for (const item of cases) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = `${item.scenario}: ${item.signal}`;
      button.addEventListener("click", () => showCase(item.id));
      container.append(button);
    }
    if (cases.length) await showCase(cases[0].id);
    else element("message").textContent = "No synthetic cases are available.";
  } catch (error) {
    element("message").textContent = error.message;
  }
}

start();

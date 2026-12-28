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
    const { report, findings, audit } = await readJSON(`/api/v1/risk-demo/cases/${encodeURIComponent(id)}/report`);
    element("signal").textContent = report.signal;
    element("status").textContent = `Status: ${report.status.replaceAll("_", " ")} · Severity: ${report.severity} · Confidence: ${report.confidence}`;
    element("insight").textContent = report.insight || "No insight could be produced.";
    fillList("agents", [...new Set(findings.map((finding) => finding.agent))]);
    fillList("findings", findings.map((finding) => `${finding.agent}: ${finding.summary} Cites: ${finding.citations.join(", ") || "none"}.`));
    fillList("concerns", [...report.contradictions.map((item) => item.statements.join(" But: ")), ...report.open_questions]);
    fillList("audit", audit);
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
      button.textContent = item.title;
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

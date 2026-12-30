// What the swarm concluded, for each of the three workflows.
import { fold, listBlock, modeBadge, node } from "./dom.js";
function diffBlock(text) {
    const block = node("pre");
    for (const line of text.split("\n")) {
        const header = /^(\+\+\+|---)/.test(line);
        const kind = header ? "" : line[0] === "+" ? "add" : line[0] === "-" ? "del" : "";
        block.append(node("span", line + "\n", kind));
    }
    return block;
}
/** A link to the exact file at the exact commit, built only from well-formed parts. */
function fileLink(report, path) {
    const { repository = "", commit = "" } = report;
    if (!/^[\w.-]+\/[\w.-]+$/.test(repository) || !/^[0-9a-f]{40}$/.test(commit)) {
        return node("code", path);
    }
    const link = node("a", path);
    const encoded = path.split("/").map(encodeURIComponent).join("/");
    link.href = `https://github.com/${repository}/blob/${commit}/${encoded}`;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    return link;
}
export function questionOutcome(report, evidence) {
    if (!report)
        return [];
    const output = [];
    if (report.repository && report.commit) {
        output.push(node("p", report.repository + " at " + report.commit.slice(0, 8), "cites"));
    }
    if (report.cause)
        output.push(node("p", report.cause, "answer"));
    output.push(...listBlock("Why this confidence", report.confidence_reasons));
    if (report.files?.length) {
        const list = node("ul", "", "files");
        for (const path of report.files) {
            const item = node("li");
            item.append(fileLink(report, path));
            list.append(item);
        }
        output.push(node("h3", report.suggested_change ? "Files to change" : "Relevant files"), list);
    }
    if (report.suggested_change) {
        output.push(node("h3", "Suggested change (not run or tested)"));
        output.push(node("pre", report.suggested_change));
    }
    if (report.challenge) {
        const passed = report.verdict === "pass";
        const box = node("div", "", "challenge " + (passed ? "good-box" : "warn-box"));
        box.append(node("h3", "Challenger: " + (passed ? "no objection" : "concern")));
        box.append(node("p", report.challenge));
        output.push(box);
    }
    // Lines of code first; the file list and the commits after them.
    const isCode = (item) => /:\d+-\d+$/.test(item.source_ref);
    const cited = evidence
        .filter(item => report.cited_evidence?.includes(item.citation_id ?? ""))
        .sort((a, b) => Number(isCode(b)) - Number(isCode(a)));
    if (cited.length)
        output.push(node("h3", "Code the answer relies on"));
    cited.forEach((record, index) => {
        const box = fold("code-" + record.citation_id, record.source_ref, node("pre", record.details.text ?? record.summary));
        box.open = index === 0;
        output.push(box);
    });
    output.push(...listBlock("Problems along the way", report.issues));
    return output;
}
export function riskOutcome(report) {
    if (!report)
        return [];
    const output = [];
    if (report.insight)
        output.push(node("p", report.insight, "answer"));
    if (report.confidence) {
        const text = "Severity: " + report.severity + " · Confidence: " + report.confidence;
        output.push(node("p", text, "status"));
    }
    output.push(...listBlock("Why this confidence", report.confidence_reasons));
    const contradictions = report.contradictions?.map(item => item.statements.join(" But: ") + " (" + item.evidence_ids.join(", ") + ")");
    output.push(...listBlock("Contradictions", contradictions));
    output.push(...listBlock("Claims the challenger disputes", report.unsupported_claims));
    output.push(...listBlock("Open questions", report.open_questions));
    output.push(...listBlock("Problems along the way", report.issues));
    if (report.cited_evidence?.length) {
        output.push(node("p", "Cites: " + report.cited_evidence.join(", "), "cites"));
    }
    return output;
}
export function repairOutcome(report, patches, tests, reviews, findings) {
    const output = [];
    const latest = patches.at(-1);
    if (latest) {
        const author = findings.filter(item => item.kind === "patch").at(-1);
        if (author) {
            const line = node("p", "Patch by " + author.agent_name + " ");
            line.append(modeBadge(author.execution_mode));
            if (author.execution_mode !== "model") {
                line.append(" This patch was not written by an AI model.");
            }
            output.push(line);
        }
        const attempt = patches.length > 1 ? "Latest proposed patch (attempt " + patches.length + ")" : "Proposed patch";
        output.push(node("p", latest.summary), node("h3", attempt), diffBlock(latest.diff));
    }
    const pair = node("div", "", "pair");
    for (const test of tests.slice(-2)) {
        const box = node("div");
        const passed = test.exit_code === 0;
        const phase = test.phase === "baseline" ? "Before the patch: " : "After the patch: ";
        box.append(node("h3", phase + (passed ? "checks pass" : "checks fail"), passed ? "good" : "bad"));
        box.append(node("pre", test.output));
        pair.append(box);
    }
    if (pair.childElementCount)
        output.push(pair);
    for (const review of reviews.slice(-1)) {
        const verdict = review.verdict === "pass" ? "no objection" : "concern raised";
        output.push(node("h3", "Advisory review: " + verdict), node("p", review.summary));
        output.push(node("p", review.reviewer_model + ". This review does not count as approval.", "cites"));
    }
    output.push(...listBlock("Problems along the way", report?.issues));
    return output;
}

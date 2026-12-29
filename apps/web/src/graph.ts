// The live task graph: which task waits for which, who does it, and how it is going.
import { AGAIN, stateOf, titleOf } from "./team.js";
import type { AgentCard, Task } from "./types.js";

const SVG = "http://www.w3.org/2000/svg";
const WIDTH = 212;
const HEIGHT = 58;
const GAP_X = 20;
const GAP_Y = 38;
const MARGIN = 6;
const SYMBOLS: Record<string, string> = { good: "✓", bad: "✕", warn: "…", skipped: "–", "": "·" };

function shape(tag: string, attributes: Record<string, string | number>, text = ""): SVGElement {
  const item = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes)) item.setAttribute(name, String(value));
  if (text) item.textContent = text;
  return item;
}

const shorten = (text: string, length: number) =>
  text.length > length ? text.slice(0, length - 1).trimEnd() + "…" : text;

/** Everything a task waits for, directly or through other tasks. */
function ancestors(tasks: Map<string, Task>): Map<string, Set<string>> {
  const found = new Map<string, Set<string>>();
  const visit = (id: string): Set<string> => {
    const known = found.get(id);
    if (known) return known;
    const all = new Set<string>();
    found.set(id, all);
    for (const parent of tasks.get(id)?.dependencies ?? []) {
      all.add(parent);
      for (const earlier of visit(parent)) all.add(earlier);
    }
    return all;
  };
  for (const id of tasks.keys()) visit(id);
  return found;
}

/** Rows of tasks; each task is one row below the last task it waits for. */
function rowsOf(tasks: Map<string, Task>): Task[][] {
  const depths = new Map<string, number>();
  const depth = (task: Task): number => {
    const known = depths.get(task.id);
    if (known !== undefined) return known;
    depths.set(task.id, 0);
    const above = task.dependencies.flatMap(id => tasks.get(id) ?? []).map(depth);
    const value = above.length ? Math.max(...above) + 1 : 0;
    depths.set(task.id, value);
    return value;
  };
  const rows: Task[][] = [];
  for (const task of tasks.values()) (rows[depth(task)] ??= []).push(task);
  return rows;
}

export function taskGraph(list: Task[], agents: Map<string, AgentCard>): Node[] {
  if (!list.length) return [];
  const tasks = new Map(list.map(task => [task.id, task]));
  const rows = rowsOf(tasks);
  const widest = Math.max(...rows.map(row => row.length));
  const width = widest * (WIDTH + GAP_X) - GAP_X + 2 * MARGIN;
  const height = rows.length * (HEIGHT + GAP_Y) - GAP_Y + 2 * MARGIN;
  const place = new Map<string, { x: number; y: number }>();
  rows.forEach((row, index) => {
    const used = row.length * (WIDTH + GAP_X) - GAP_X;
    row.forEach((task, column) => {
      place.set(task.id, {
        x: (width - used) / 2 + column * (WIDTH + GAP_X),
        y: MARGIN + index * (HEIGHT + GAP_Y),
      });
    });
  });

  const svg = shape("svg", {
    viewBox: `0 0 ${width} ${height}`,
    class: "graph",
    role: "group",
    "aria-label": "Task graph: arrows run from each task to the tasks that wait for it.",
  }) as SVGSVGElement;
  // Shrinks to fit, but stays readable; a narrow screen scrolls instead.
  svg.style.maxWidth = width + "px";
  svg.style.minWidth = Math.min(width, Math.round(width * 0.72)) + "px";

  const before = ancestors(tasks);
  for (const task of list) {
    const end = place.get(task.id)!;
    for (const id of task.dependencies) {
      const start = place.get(id);
      // An arrow that other arrows already imply would only add clutter.
      const implied = task.dependencies.some(other => other !== id && before.get(other)?.has(id));
      if (!start || implied) continue;
      const [x1, y1, x2, y2] = [start.x + WIDTH / 2, start.y + HEIGHT, end.x + WIDTH / 2, end.y];
      const bend = (y2 - y1) / 2;
      const tone = stateOf(task)[1];
      svg.append(
        shape("path", {
          d: `M${x1} ${y1}C${x1} ${y1 + bend} ${x2} ${y2 - bend} ${x2} ${y2 - 5}`,
          class: "edge " + tone,
        }),
        shape("path", { d: `M${x2 - 5} ${y2 - 8}L${x2} ${y2 - 1}L${x2 + 5} ${y2 - 8}Z`, class: "tip " + tone }),
      );
    }
  }
  for (const task of list) {
    const { x, y } = place.get(task.id)!;
    const [label, tone] = stateOf(task);
    const last = task.assignments.at(-1);
    const agent = last ? (agents.get(last.agent_id)?.name ?? "Earlier agent") : "";
    const replaced = task.assignments.length > 1 && task.assignments[0]?.status === "failed";
    const title = titleOf(task);
    // A person's own agent gives its name to its task; say what it does instead.
    const who = agent === title ? task.description : agent;
    const note = who ? (replaced ? "↻ " : "") + who : label;
    const full = title + ", " + label + (agent ? ", " + agent : "") + (replaced ? " (replacement)" : "");
    const link = shape("a", { href: "#task-" + task.id, "aria-label": full });
    link.append(
      shape("title", {}, full),
      shape("rect", {
        x, y, width: WIDTH, height: HEIGHT, rx: 2,
        class: "task " + tone + (AGAIN.test(task.title) ? " added" : ""),
      }),
      shape("text", { x: x + 18, y: y + 25, class: "symbol " + tone }, SYMBOLS[tone] ?? "·"),
      shape("text", { x: x + 34, y: y + 25, class: "name" }, shorten(title, 25)),
      shape("text", { x: x + 34, y: y + 43, class: "who" }, shorten(note, 28)),
    );
    svg.append(link);
  }
  return [svg];
}

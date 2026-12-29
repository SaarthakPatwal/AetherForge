// Small helpers. All text from the API goes through textContent, so it never runs as HTML.
import type { Mode } from "./types.js";

export function el<T extends HTMLElement = HTMLElement>(id: string): T {
  const found = document.getElementById(id);
  if (!found) throw new Error("The page is missing #" + id + ".");
  return found as T;
}

export function node<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  text = "",
  className = "",
): HTMLElementTagNameMap[K] {
  const item = document.createElement(tag);
  if (text !== "") item.textContent = text;
  if (className) item.className = className;
  return item;
}

/** Replace an element's children, keeping the sections a person had opened. */
export function fill(id: string, items: Node[], emptyText = ""): void {
  const target = el(id);
  const open = new Set(
    Array.from(target.querySelectorAll<HTMLDetailsElement>("details[open]"), item => item.dataset.key),
  );
  target.replaceChildren(...(items.length || !emptyText ? items : [node("p", emptyText, "muted")]));
  for (const item of target.querySelectorAll<HTMLDetailsElement>("details[data-key]")) {
    if (open.has(item.dataset.key)) item.open = true;
  }
}

/** Label and value pairs for a <dl>. */
export function facts(id: string, pairs: [string, string][]): void {
  fill(
    id,
    pairs.map(([label, value]) => {
      const pair = node("div");
      pair.append(node("dt", label), node("dd", value));
      return pair;
    }),
  );
}

export function fold(key: string, title: string, ...children: Node[]): HTMLDetailsElement {
  const box = node("details");
  box.dataset.key = key;
  box.append(node("summary", title), ...children);
  return box;
}

const MODES: Record<Mode, string> = { model: "AI model", rules: "Rules", tool: "Tool" };

export function modeBadge(mode: Mode): HTMLSpanElement {
  return node("span", MODES[mode] ?? mode, "mode " + mode);
}

export function listBlock(title: string, values: string[] | undefined): Node[] {
  if (!values?.length) return [];
  const list = node("ul");
  list.append(...values.map(value => node("li", value)));
  return [node("h3", title), list];
}

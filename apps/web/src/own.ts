// Agents that people create: a name, a job in plain words, and permission to read code.
import { el, fill, node } from "./dom.js";
import type { OwnAgent } from "./types.js";

export const MAX_PER_RUN = 3;

const field = (id: string) => el<HTMLInputElement>(id);
const chosen = () =>
  Array.from(el("own-choice").querySelectorAll<HTMLInputElement>("input:checked"), item => item.value);

export function chosenAgents(): string[] {
  return el("own-fields").hidden ? [] : chosen();
}

/** The list on the start page and the choices in the question form. */
export function showOwnAgents(
  own: OwnAgent[],
  hasModel: boolean,
  edit: (agent: OwnAgent) => void,
  remove: (agent: OwnAgent) => void,
): void {
  const items = own.map(agent => {
    const item = node("div", "", "tile");
    const change = node("button", "Change", "quiet");
    const drop = node("button", "Remove", "quiet");
    change.type = drop.type = "button";
    change.setAttribute("aria-label", "Change " + agent.name);
    drop.setAttribute("aria-label", "Remove " + agent.name);
    change.onclick = () => edit(agent);
    drop.onclick = () => remove(agent);
    const actions = node("div");
    actions.append(change, drop);
    item.append(node("strong", agent.name), node("p", agent.description), actions);
    return item;
  });
  fill("own-list", items, "None yet. Create one, then tick it when you ask a question.");

  const ticked = new Set(chosen());
  el("own-choice").replaceChildren(
    ...own.map(agent => {
      const label = node("label");
      const box = node("input");
      box.type = "checkbox";
      box.value = agent.id;
      box.checked = ticked.has(agent.id);
      label.append(box, agent.name);
      label.title = agent.description;
      return label;
    }),
  );
  el("own-fields").hidden = !own.length;
  el("own-hint").textContent = hasModel
    ? "Up to " + MAX_PER_RUN + " can join each question."
    : "Your agents need an AI model, and none is set up, so they will not take part.";
  limitChoice();
}

export function limitChoice(): void {
  const full = chosen().length >= MAX_PER_RUN;
  for (const box of el("own-choice").querySelectorAll<HTMLInputElement>("input")) {
    box.disabled = full && !box.checked;
  }
}

export function fillForm(agent: OwnAgent | null): void {
  field("own-name").value = agent?.name ?? "";
  field("own-description").value = agent?.description ?? "";
  field("own-instructions").value = agent?.instructions ?? "";
  field("own-search").checked = agent?.may_search ?? true;
  el("own-form-title").textContent = agent ? "Change " + agent.name : "Create an agent";
  el("own-save").textContent = agent ? "Save changes" : "Create agent";
  el("own-cancel").hidden = !agent;
  el<HTMLDetailsElement>("own-box").open = agent !== null;
}

export function formValues(): Omit<OwnAgent, "id" | "version"> {
  return {
    name: field("own-name").value,
    description: field("own-description").value,
    instructions: field("own-instructions").value,
    may_search: field("own-search").checked,
  };
}

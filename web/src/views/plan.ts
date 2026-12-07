// Counter plan (S2): deterministic cards built from the measured patterns, each with
// the evidence it rests on.

import { api, type Card } from "../api";
import { clear, h, loading, nBadge } from "../util";
import type { ViewCtx } from "./types";

const KIND_LABEL: Record<string, string> = { change: "What changed", setup: "Setup", tell: "Early read", operator: "Operator" };

export function cardEl(c: Card): HTMLElement {
  return h("article", { class: `plan-card ${c.kind}` },
    h("div", { class: "card-head" }, h("span", { class: "badge" }, KIND_LABEL[c.kind] ?? c.kind), nBadge(c.n)),
    h("h3", {}, c.title), h("p", {}, c.body), h("p", { class: "muted small" }, `Evidence: ${c.evidence}`));
}

export async function renderPlan(root: HTMLElement, ctx: ViewCtx): Promise<void> {
  root.append(loading("Building counter cards…"));
  const sides = ctx.side ? [ctx.side] : (["attacker", "defender"] as const);
  const res = await Promise.all(sides.map((s) => api.counters(ctx.team, ctx.map, s)));
  if (!ctx.isCurrent()) return;
  clear(root);
  root.append(h("p", { class: "muted pad small" }, "Rule-based prompts from the stats above (no AI text generation). Check each card's evidence before you build a plan on it."));
  const cols = h("div", { class: "setup-cols" });
  sides.forEach((s, i) => {
    const col = h("div", { class: "col" }, h("h2", {}, s === "attacker" ? "When they attack" : "When they defend"));
    if (!res[i].cards.length) col.append(h("p", { class: "muted" }, "Not enough repeated patterns (n ≥ 3) for a card."));
    res[i].cards.forEach((c) => col.append(cardEl(c)));
    cols.append(col);
  });
  root.append(cols);
}

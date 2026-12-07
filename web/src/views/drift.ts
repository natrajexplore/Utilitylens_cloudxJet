// What changed (S1): recent series vs the team's baseline, patch-aware.

import { api, type Drift } from "../api";
import { clear, h, KINDS, loading, nBadge, pct, swatch } from "../util";
import type { ViewCtx } from "./types";

const LABELS: Record<string, string> = { new: "New", abandoned: "Dropped", more: "More often", less: "Less often", stable: "Stable" };

export async function renderDrift(root: HTMLElement, ctx: ViewCtx): Promise<void> {
  let lastN = 3;
  let byPatch = false;
  const body = h("div", {});
  const lastSel = h("select", { "aria-label": "Recent window" },
    ...[2, 3, 4, 5, 6].map((n) => h("option", { value: n, selected: n === lastN }, `Last ${n} series`)),
    h("option", { value: "patch" }, "Latest patch"));
  lastSel.addEventListener("change", () => {
    byPatch = lastSel.value === "patch";
    if (!byPatch) lastN = Number(lastSel.value);
    void load();
  });
  root.append(h("div", { class: "toolbar" }, h("label", {}, "Compare ", lastSel, " with everything before")), body);

  async function load(): Promise<void> {
    clear(body);
    body.append(loading());
    const sides = ctx.side ? [ctx.side] : (["attacker", "defender"] as const);
    const ds = await Promise.all(sides.map((s) => api.drift(ctx.team, ctx.map, s, lastN, byPatch)));
    if (!ctx.isCurrent()) return;
    clear(body);
    const cols = h("div", { class: "setup-cols" });
    sides.forEach((s, i) => cols.append(column(s, ds[i])));
    body.append(cols);
  }
  await load();
}

function column(side: string, d: Drift): HTMLElement {
  const col = h("div", { class: "col" }, h("h2", {}, side === "attacker" ? "Attack" : "Defense"));
  if (!d.recent_rounds) {
    col.append(h("p", { class: "muted" }, `No comparison: ${d.split}.`));
    return col;
  }
  col.append(h("p", { class: "muted small" }, `Recent: ${d.split} (${d.recent_rounds} rounds) vs baseline (${d.baseline_rounds} rounds).`));
  const changed = d.setups.filter((c) => c.label !== "stable");
  col.append(h("h3", {}, "Setups"));
  if (!changed.length) col.append(h("p", { class: "muted small" }, "No setup changed by 20 points or more."));
  for (const c of changed) {
    col.append(h("div", { class: `change ${c.label}` },
      h("span", { class: "badge" }, LABELS[c.label] ?? c.label), h("strong", {}, c.name),
      h("div", { class: "muted small" }, `recent ${c.recent}/${c.recent_n} (${pct(c.recent_share)}) · before ${c.baseline}/${c.baseline_n} (${pct(c.baseline_share)})`)));
  }
  col.append(h("h3", {}, "Early cues"));
  if (!d.tokens.length) col.append(h("p", { class: "muted small" }, "No new or dropped early cue."));
  for (const t of d.tokens) {
    col.append(h("div", { class: `change ${t.label === "new" ? "new" : "abandoned"}` },
      h("span", { class: "badge" }, t.label === "new" ? "New" : "Dropped"), t.text));
  }
  col.append(h("h3", {}, "Utility per round"));
  const table = h("table", { class: "mix" }, h("tr", {}, h("th", {}, "kind"), h("th", {}, "recent"), h("th", {}, "before"), h("th", {}, "")));
  for (const k of KINDS) {
    const m = d.mix[k];
    if (!m) continue;
    const max = Math.max(m.recent, m.baseline, 0.01);
    const bar = (v: number, cls: string) => { const b = h("span", { class: `bar ${cls}` }); b.style.width = `${(v / max) * 60}px`; return b; };
    table.append(h("tr", {}, h("td", {}, swatch(k), k), h("td", {}, m.recent.toFixed(2)), h("td", {}, m.baseline.toFixed(2)),
      h("td", {}, bar(m.recent, "recent"), bar(m.baseline, "base"))));
  }
  col.append(table, nBadge(d.recent_rounds + d.baseline_rounds, "rounds"));
  return col;
}

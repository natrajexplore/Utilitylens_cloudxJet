// Operator profiler (M5): Operator rounds, opening duels, hold spots with kill-angle lines,
// first Operator kill timing and side split. Counts with n only; no ratings or rankings.

import { api, type PlayerOp } from "../api";
import { MapView } from "../mapview";
import { ci, clear, h, loading, nBadge, pct } from "../util";
import type { ViewCtx } from "./types";

const PLAYER_COLORS = ["#4fd6dc", "#f4e06d", "#ff7b47", "#b48cff"];

export async function renderOperator(root: HTMLElement, ctx: ViewCtx): Promise<void> {
  root.append(loading("Profiling Operator players…"));
  const { players } = await api.operator(ctx.team, ctx.map);
  const view = new MapView(560);
  await view.load(ctx.map);
  if (!ctx.isCurrent()) return;
  clear(root);
  if (!players.length) {
    root.append(h("p", { class: "muted pad" }, "Nobody on this team bought an Operator on this map in the cached series."));
    return;
  }
  const shown = new Set(players.slice(0, 2).map((p) => p.player_id));
  const draw = () => {
    view.drawBase();
    players.forEach((p, i) => {
      if (!shown.has(p.player_id)) return;
      const color = PLAYER_COLORS[i % PLAYER_COLORS.length];
      p.holds.forEach((hold, j) => {
        for (const [kx, ky, vx, vy] of hold.lines) view.line(kx, ky, vx, vy, color, 0.5);
        view.disc(hold.x, hold.y, 6 + Math.min(10, hold.n), color, String(j + 1));
      });
    });
  };
  const list = h("div", { class: "col" });
  players.forEach((p, i) => list.append(playerCard(p, PLAYER_COLORS[i % PLAYER_COLORS.length], shown, draw)));
  root.append(h("section", { class: "split two" }, list,
    h("div", { class: "canvas-wrap sticky" }, view.canvas,
      h("p", { class: "muted small" }, "Numbered discs: hold spots (where Operator kills came from, n ≥ 2). Lines: kill angles to the victim."))));
  draw();
}

function playerCard(p: PlayerOp, color: string, shown: Set<string>, redraw: () => void): HTMLElement {
  const box = h("input", { type: "checkbox", checked: shown.has(p.player_id), "aria-label": `Show ${p.name} on the map` });
  box.addEventListener("change", () => { if (box.checked) shown.add(p.player_id); else shown.delete(p.player_id); redraw(); });
  const sides = Object.entries(p.by_side).map(([side, v]) =>
    h("span", {}, `${side === "attacker" ? "Attack" : side === "defender" ? "Defense" : side}: ${v.op_rounds}/${v.rounds} OP rounds`));
  const swatch = h("span", { class: "swatch" });
  swatch.style.background = color;
  return h("div", { class: "card" },
    h("div", { class: "card-head" }, h("label", { class: "check" }, box, swatch, h("strong", {}, p.name)), nBadge(p.rounds, "rounds")),
    h("div", { class: "kv" },
      h("span", {}, `Operator in ${p.op_rounds} rounds (${pct(p.op_share)})`),
      ...sides,
      h("span", {}, `${p.op_kills} Operator kills`, p.first_op_kill ? `, first one around ${p.first_op_kill} (median)` : ""),
      h("span", {}, `Opening duels: won ${p.openings.k} of ${p.openings.n} `, h("span", { class: "muted" }, `(CI ${ci(p.openings.ci)})`)),
      p.op_openings.n ? h("span", {}, `…on Operator rounds: ${p.op_openings.k} of ${p.op_openings.n}`) : null),
    p.holds.length
      ? h("ol", { class: "holds small" }, ...p.holds.slice(0, 4).map((hd) =>
        h("li", {}, `${hd.n} kills`, hd.median_t ? ` · around ${hd.median_t}` : "",
          ` · ${Object.entries(hd.sides).map(([s, n]) => `${s} ${n}`).join(", ")}`)))
      : h("p", { class: "muted small" }, "No repeated hold spot (n ≥ 2) yet."));
}

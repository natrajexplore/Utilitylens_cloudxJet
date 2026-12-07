// Dossier (M6, Phase 4.4): a printable brief, one page per map (browser "Save as PDF").

import { api, type Atlas, type Card, type DossierPage, type Setups } from "../api";
import { haloAlphaFor, MapView } from "../mapview";
import { ci, clear, h, loading, pct } from "../util";
import { cardEl } from "./plan";
import type { ViewCtx } from "./types";

export async function renderDossier(root: HTMLElement, ctx: ViewCtx): Promise<void> {
  root.append(loading("Building the dossier…"));
  const d = await api.dossier(ctx.team, []);
  const atlases = await Promise.all(d.pages.map((p) => api.atlas(ctx.team, p.map, "attacker", "all", "all")));
  const views = await Promise.all(d.pages.map(async (p) => { const v = new MapView(330); await v.load(p.map); return v; }));
  if (!ctx.isCurrent()) return;
  clear(root);

  const dates = d.series.map((s) => s.date).filter(Boolean).sort();
  const lowRate = d.series.filter((s) => s.low_rate).length;
  root.append(h("div", { class: "toolbar no-print" },
    h("button", { class: "primary", onclick: () => window.print() }, "Print / Save as PDF"),
    h("span", { class: "muted small" }, "One page per map. In Chrome: Destination → Save as PDF.")));
  const doc = h("div", { class: "dossier" });
  d.pages.forEach((page, i) => {
    const v = views[i];
    drawTopSetup(v, page, atlases[i]);
    doc.append(pageEl(page, v, d.team_name, i === 0 ? {
      series: d.series.length, from: dates[0] ?? "?", to: dates[dates.length - 1] ?? "?", lowRate,
    } : null, d.note));
  });
  if (!d.pages.length) doc.append(h("p", { class: "muted pad" }, "No maps for this team in the cache."));
  root.append(doc);
}

function drawTopSetup(v: MapView, page: DossierPage, atlas: Atlas): void {
  v.drawBase();
  v.drawSites(atlas.sites);
  const top = page.sides.attacker.setups[0];
  if (!top) return;
  const keys = new Set(top.round_keys);
  const pts = atlas.points.filter((p) => keys.has(p.round) && p.t <= 45);
  const ha = haloAlphaFor(pts.length);
  for (const p of pts) {
    if (p.x !== null && p.y !== null) v.drawEstimate(p.x, p.y, p.kind, p.halo_cm, 1, ha);
    else v.drawUnknown(p.cast_x, p.cast_y, p.kind);
  }
}

/** Up to n cards, one of each kind first (change, setup, tell, operator), then the rest. */
function pickVaried(cards: Card[], n: number): Card[] {
  const out: Card[] = [];
  const seen = new Set<string>();
  for (const c of cards) if (!seen.has(c.kind) && out.length < n) { seen.add(c.kind); out.push(c); }
  for (const c of cards) if (!out.includes(c) && out.length < n) out.push(c);
  return out;
}

function sideBlock(title: string, s: Setups): HTMLElement {
  const el = h("div", { class: "dside" }, h("h3", {}, `${title} · ${s.n_rounds} rounds`));
  if (!s.setups.length) {
    el.append(h("p", { class: "muted small" }, "No recurring setup (n ≥ 3)."));
    return el;
  }
  el.append(h("ol", { class: "small" }, ...s.setups.map((x) =>
    h("li", {}, h("strong", {}, x.name), ` — n=${x.n} (${pct(x.share)}), win ${pct(x.win_rate)} [${ci(x.win_ci)}]`,
      x.timing ? `, utility ${x.timing[0]}–${x.timing[1]}` : ""))));
  if (s.tells.length) {
    el.append(h("p", { class: "small" }, h("strong", {}, "Tells: ")),
      h("ul", { class: "small" }, ...s.tells.map((t) => h("li", {}, t.text))));
  }
  return el;
}

function pageEl(page: DossierPage, v: MapView, team: string,
  cover: { series: number; from: string; to: string; lowRate: number } | null, note: string): HTMLElement {
  const op = page.operator[0];
  const cards = pickVaried([...page.sides.attacker.cards, ...page.sides.defender.cards, ...page.operator_cards], 4);
  return h("section", { class: "dossier-page" },
    h("header", {},
      h("div", {}, h("h2", {}, `${team} — ${page.map}`),
        h("p", { class: "muted small" }, `${page.rounds} rounds`,
          cover ? ` · ${cover.series} series, ${cover.from} to ${cover.to}` : "",
          cover && cover.lowRate ? ` · ${cover.lowRate} low-rate (1 Hz) series` : "")),
      h("span", { class: "brandmark" }, "UtilityLens")),
    h("div", { class: "dgrid" },
      h("figure", {}, v.canvas,
        h("figcaption", { class: "muted small" }, page.sides.attacker.setups[0]
          ? `Top attack setup: ${page.sides.attacker.setups[0].name} (estimated landings).`
          : "Map drawn from player positions.")),
      h("div", {}, sideBlock("Attack", page.sides.attacker), sideBlock("Defense", page.sides.defender),
        op ? h("div", { class: "dside" }, h("h3", {}, "Operator"),
          h("p", { class: "small" }, `${op.name}: Operator in ${op.op_rounds}/${op.rounds} rounds, ${op.op_kills} Operator kills`,
            op.first_op_kill ? `, first around ${op.first_op_kill}` : "",
            `; opening duels won ${op.openings.k}/${op.openings.n}.`)) : null)),
    h("div", { class: "dcards" }, ...cards.map(cardEl)),
    h("p", { class: "muted tiny" }, note, " Every rate shows its sample size; n < 3 is hidden. Tells describe the analysed rounds; they are not tested forecasts. Sites are inferred from plant positions."));
}

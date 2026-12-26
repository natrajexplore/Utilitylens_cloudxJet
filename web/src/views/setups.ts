// Setups & tells (M4): recurring utility setups with n, win % (Wilson CI), timing band
// and inferred site; the early cues that go with them. Click a setup to see its utility.

import { api, type Atlas, type SetupInfo, type Setups, type VideoRound } from "../api";
import { haloAlphaFor, MapView } from "../mapview";
import { ci, clear, h, loading, nBadge, pct, swatch } from "../util";
import type { ViewCtx } from "./types";

const SETUP_HORIZON_S = 45;

export async function renderSetups(root: HTMLElement, ctx: ViewCtx): Promise<void> {
  root.append(loading("Clustering rounds into setups…"));
  const sides = ctx.side ? [ctx.side] : (["attacker", "defender"] as const);
  const results = await Promise.all(sides.map((s) => api.setups(ctx.team, ctx.map, s)));
  const atlas = await api.atlas(ctx.team, ctx.map, null, "all", "all");
  const view = new MapView(520);
  await view.load(ctx.map);
  if (!ctx.isCurrent()) return;
  clear(root);

  const caption = h("p", { class: "muted small" }, "Select a setup to draw its utility (casts up to 0:45).");
  const video = h("div", { class: "video-rounds" });
  const draw = (s: SetupInfo | null) => {
    clear(video);
    view.drawBase();
    view.drawSites(atlas.sites);
    if (!s) return;
    const keys = new Set(s.round_keys);
    drawRounds(view, atlas, keys);
    caption.textContent = `${s.name}: utility from its ${s.n} rounds (estimates; halo = uncertainty).`;
    if (s.rounds?.length) video.append(...videoList(s.rounds));
  };

  const lists = h("div", { class: "setup-cols" });
  sides.forEach((side, i) => lists.append(sideColumn(side, results[i], draw)));
  root.append(h("section", { class: "split two" }, lists, h("div", { class: "canvas-wrap sticky" }, view.canvas, caption, video)));
  draw(results.flatMap((r) => r.setups)[0] ?? null);
}

function drawRounds(view: MapView, atlas: Atlas, keys: Set<string>): void {
  const pts = atlas.points.filter((p) => keys.has(p.round) && p.t <= SETUP_HORIZON_S);
  const ha = haloAlphaFor(pts.length);
  for (const p of pts) {
    if (p.x !== null && p.y !== null) view.drawEstimate(p.x, p.y, p.kind, p.halo_cm, 1, ha);
    else view.drawUnknown(p.cast_x, p.cast_y, p.kind);
  }
}

/** The setup's rounds as a checklist for match video: which match, which round, what to look for. */
function videoList(rounds: VideoRound[]): HTMLElement[] {
  return [
    h("h3", {}, "Rounds to check on video"),
    h("p", { class: "muted small" }, "Newest first. Clock = the countdown on the broadcast (from 1:40). In round 7, the two scores add up to 6."),
    h("ol", { class: "small" }, ...rounds.map((r) => h("li", {},
      h("div", {}, h("strong", {}, `Round ${r.round_no ?? "?"}`), ` vs ${r.opponent ?? "unknown"} · ${r.date || "no date"}`,
        r.won === null ? "" : r.won ? " · won" : " · lost", r.site ? ` · plant ${r.site} (inferred)` : ""),
      h("div", { class: "tokens" }, ...r.utility.map((u) =>
        h("span", { class: "token" }, swatch(u.kind), `${u.clock} ${u.kind} ${u.zone}`)))))),
  ];
}

function sideColumn(side: string, r: Setups, onPick: (s: SetupInfo) => void): HTMLElement {
  const col = h("div", { class: "col" },
    h("h2", {}, side === "attacker" ? "Attack" : "Defense", " ", nBadge(r.n_rounds, "rounds")));
  if (r.n_no_utility) {
    col.append(h("p", { class: "warn small" }, `${r.n_no_utility} rounds have no ability data (no supplement for those series): left out of setups.`));
  }
  if (!r.setups.length) {
    col.append(h("p", { class: "muted" }, r.n_rounds < 3
      ? "Too few rounds on this side to find setups (need n ≥ 3)."
      : "No recurring setup with n ≥ 3: their utility here varies round to round."));
    return col;
  }
  for (const s of r.setups) {
    const site = Object.entries(s.sites)[0];
    const card = h("button", { class: "card setup", onclick: () => onPick(s) },
      h("div", { class: "card-head" }, h("strong", {}, s.name), nBadge(s.n)),
      h("div", { class: "kv" },
        h("span", {}, `${pct(s.share)} of rounds`),
        h("span", {}, `round win ${pct(s.win_rate)} `, h("span", { class: "muted" }, `(${s.wins}/${s.decided}, CI ${ci(s.win_ci)})`)),
        s.timing ? h("span", {}, `utility ${s.timing[0]}–${s.timing[1]}`) : null,
        site ? h("span", {}, `plants ${site[0]} ${site[1]}× (inferred)`) : null),
      h("div", { class: "tokens" }, ...s.signature.slice(0, 6).map((t) => h("span", { class: "token" }, t))));
    col.append(card);
  }
  if (r.n_rare_rounds) col.append(h("p", { class: "muted small" }, `${r.n_rare_rounds} rounds belong to one-off setups (n < 3, hidden).`));
  col.append(h("h3", {}, "Early tells (before 0:20)"));
  col.append(h("p", { class: "muted small" }, "How often rounds with this cue belonged to the setup, in the rounds analysed. The cue is part of the setup, so read it as a description, not a tested forecast."));
  if (!r.tells.length) col.append(h("p", { class: "muted small" }, "No early cue with n ≥ 3 goes with a setup."));
  for (const t of r.tells) {
    col.append(h("div", { class: "tell" },
      h("div", {}, t.text),
      h("div", { class: "muted small" }, `${t.hits} of ${t.support} rounds · 95% CI ${ci(t.ci)} · base rate ${pct(t.base_rate)} · lift ×${t.lift.toFixed(1)}`)));
  }
  return col;
}

// Utility Atlas (M3) + zone editor (Phase 4.3).
// Estimated landing points on the data-drawn map, filtered by kind, round-time window,
// pistol/gun rounds and round result. Halo size = uncertainty. Map-targeted abilities
// show a dashed ring at the caster: their landing is unknown and never faked.

import { api, DEMO, type Atlas, type Zones } from "../api";
import { haloAlphaFor, MapView } from "../mapview";
import { clear, clock, h, KINDS, loading, nBadge, swatch } from "../util";
import type { ViewCtx } from "./types";

const T_MIN = -30;
const T_MAX = 100;

export async function renderAtlas(root: HTMLElement, ctx: ViewCtx): Promise<void> {
  root.append(loading("Loading utility…"));
  const filters = { rounds: "all", result: "all" };
  const view = new MapView(660);
  let data: Atlas = await api.atlas(ctx.team, ctx.map, ctx.side, filters.rounds, filters.result);
  let zones: Zones = await api.zones(ctx.map);
  await view.load(ctx.map);
  if (!ctx.isCurrent()) return;
  clear(root);

  const enabled = new Set(KINDS);
  let t0 = T_MIN;
  let t1 = T_MAX;
  let editing = false;
  let draft: [number, number][] = [];

  const kindList = h("div", { class: "kinds" });
  const stats = h("div", { class: "stats" });
  const zoneList = h("ul", { class: "zones" });
  const zoneName = h("input", { type: "text", placeholder: "Zone name, e.g. B Main", maxlength: 40, "aria-label": "Zone name" });
  const zoneMsg = h("p", { class: "muted small" });
  const from = h("input", { type: "range", min: T_MIN, max: T_MAX, step: 1, value: T_MIN, "aria-label": "Window start" });
  const to = h("input", { type: "range", min: T_MIN, max: T_MAX, step: 1, value: T_MAX, "aria-label": "Window end" });
  const windowLabel = h("span", { class: "mono" });
  const halos = h("input", { type: "checkbox", checked: true });
  halos.addEventListener("change", () => draw());

  function draw(): void {
    view.drawBase();
    view.drawZones(zones);
    view.drawSites(data.sites);
    const visible = data.points.filter((p) => enabled.has(p.kind) && p.t >= t0 && p.t <= t1);
    const shown = visible.length;
    const haloA = halos.checked ? haloAlphaFor(shown) : 0;
    const dotA = shown > 1500 ? 0.55 : 1;
    for (const p of visible) {
      const a = dotA * (p.low_rate ? 0.75 : 1);
      if (p.x !== null && p.y !== null) view.drawEstimate(p.x, p.y, p.kind, p.halo_cm, a, haloA);
      else view.drawUnknown(p.cast_x, p.cast_y, p.kind, a);
    }
    if (editing && draft.length) {
      const c = view.ctx;
      c.strokeStyle = "#ffc850";
      c.lineWidth = 1.5;
      c.beginPath();
      draft.forEach(([x, y], i) => { const [px, py] = view.toCanvas(x, y); if (i) c.lineTo(px, py); else c.moveTo(px, py); });
      c.stroke();
      for (const [x, y] of draft) view.disc(x, y, 3, "#ffc850");
    }
    windowLabel.textContent = `${t0 < 0 ? "-" + clock(-t0) : clock(t0)} → ${clock(t1)}`;
    clear(stats);
    stats.append(h("div", {}, h("strong", {}, String(shown)), " casts shown · ", nBadge(data.n_rounds, "rounds")));
    if (data.n_low_rate_rounds) {
      stats.append(h("div", { class: "warn small" }, `${data.n_low_rate_rounds} rounds come from ~1 Hz series (VCT Americas 2025): drawn fainter, lower confidence.`));
    }
  }

  function fillKinds(): void {
    clear(kindList);
    for (const k of KINDS) {
      const n = data.counts[k] ?? 0;
      if (!n) continue;
      const box = h("input", { type: "checkbox", checked: enabled.has(k) });
      box.addEventListener("change", () => { if (box.checked) enabled.add(k); else enabled.delete(k); draw(); });
      const unk = data.unplaced[k] ? h("span", { class: "muted small" }, ` (${data.unplaced[k]} landing unknown)`) : null;
      kindList.append(h("label", { class: "kind" }, box, swatch(k), `${k} `, h("span", { class: "n" }, String(n)), unk));
    }
  }

  function fillZones(): void {
    clear(zoneList);
    for (const name of Object.keys(zones)) {
      zoneList.append(h("li", {}, name, DEMO ? null : h("button", {
        class: "link", "aria-label": `Delete zone ${name}`,
        onclick: () => { delete zones[name]; fillZones(); draw(); },
      }, "delete")));
    }
    if (!Object.keys(zones).length) zoneList.append(h("li", { class: "muted small" }, "No zones yet: setups use 15 m grid cells."));
  }

  async function refetch(): Promise<void> {
    data = await api.atlas(ctx.team, ctx.map, ctx.side, filters.rounds, filters.result);
    fillKinds();
    draw();
  }

  from.addEventListener("input", () => { t0 = Math.min(Number(from.value), t1); from.value = String(t0); draw(); });
  to.addEventListener("input", () => { t1 = Math.max(Number(to.value), t0); to.value = String(t1); draw(); });

  view.canvas.addEventListener("click", (ev) => {
    if (!editing) return;
    const r = view.canvas.getBoundingClientRect();
    draft.push(view.toWorld(ev.clientX - r.left, ev.clientY - r.top));
    draw();
  });

  const editBtn = h("button", {}, "Draw zones");
  const closeBtn = h("button", { disabled: true }, "Close zone");
  const saveBtn = h("button", { class: "primary" }, "Save zones");
  editBtn.addEventListener("click", () => {
    editing = !editing;
    draft = [];
    editBtn.textContent = editing ? "Stop drawing" : "Draw zones";
    closeBtn.toggleAttribute("disabled", !editing);
    view.canvas.classList.toggle("drawing", editing);
    zoneMsg.textContent = editing ? "Click the map to add corners, name the zone, then Close zone." : "";
    draw();
  });
  closeBtn.addEventListener("click", () => {
    const name = zoneName.value.trim();
    if (draft.length < 3) { zoneMsg.textContent = "A zone needs at least 3 corners."; return; }
    if (!/^[A-Za-z0-9][A-Za-z0-9 _-]{0,39}$/.test(name)) { zoneMsg.textContent = "Name: letters, digits, space, - or _."; return; }
    zones[name] = draft.map(([x, y]) => [Math.round(x), Math.round(y)] as [number, number]);
    draft = [];
    zoneName.value = "";
    zoneMsg.textContent = `Added ${name}. Save to use it in setups.`;
    fillZones();
    draw();
  });
  saveBtn.addEventListener("click", async () => {
    try {
      const r = await api.saveZones(ctx.map, zones);
      zones = await api.zones(ctx.map);
      zoneMsg.textContent = `Saved ${r.zones} zone(s) locally (.cache/zones.json). Setups and sites now use them.`;
      fillZones();
      draw();
    } catch (err) {
      zoneMsg.textContent = `Save failed: ${err instanceof Error ? err.message : String(err)}`;
    }
  });

  const roundsSel = h("select", { "aria-label": "Rounds" },
    h("option", { value: "all" }, "All rounds"), h("option", { value: "pistol" }, "Pistol rounds"), h("option", { value: "gun" }, "Gun rounds"));
  const resultSel = h("select", { "aria-label": "Result" },
    h("option", { value: "all" }, "Won and lost"), h("option", { value: "won" }, "Rounds they won"), h("option", { value: "lost" }, "Rounds they lost"));
  roundsSel.addEventListener("change", () => { filters.rounds = roundsSel.value; void refetch(); });
  resultSel.addEventListener("change", () => { filters.result = resultSel.value; void refetch(); });

  root.append(h("section", { class: "split" },
    h("aside", { class: "panel" },
      h("h3", {}, "Utility"), kindList,
      h("h3", {}, "Round time"),
      h("div", { class: "range" }, from, to), windowLabel,
      h("div", { class: "presets" },
        ...[["Buy", -30, 0], ["0:00–0:20", 0, 20], ["0:20–0:45", 20, 45], ["Late", 45, 100], ["All", T_MIN, T_MAX]].map(([label, a, b]) =>
          h("button", { class: "chip", onclick: () => { t0 = a as number; t1 = b as number; from.value = String(t0); to.value = String(t1); draw(); } }, String(label)))),
      h("h3", {}, "Rounds"), roundsSel, resultSel,
      h("label", { class: "kind" }, halos, "Uncertainty halos"),
      h("h3", {}, "Legend"),
      h("ul", { class: "legend small" },
        h("li", {}, h("span", { class: "dot" }), "Estimated landing point"),
        h("li", {}, h("span", { class: "halo" }), "Halo = uncertainty (bigger = less sure)"),
        h("li", {}, h("span", { class: "ring" }), "Landing unknown (map-targeted): caster position"),
        h("li", {}, "Sites are inferred from plant positions")),
      h("p", { class: "muted small" }, data.note)),
    h("div", { class: "canvas-wrap" }, view.canvas, stats),
    h("aside", { class: "panel" },
      h("h3", {}, "Zones"),
      DEMO ? null : h("p", { class: "muted small" }, "Name the areas you talk about (B Main, Mid Window). Setups and tells then use your names."),
      zoneList,
      ...(DEMO ? [h("p", { class: "muted small" }, "In the local app, coaches draw and name zones (B Main, Mid Window), and setups then use those names. This demo is read-only.")]
        : [editBtn, zoneName, closeBtn, saveBtn, zoneMsg]))));
  fillKinds();
  fillZones();
  draw();
}

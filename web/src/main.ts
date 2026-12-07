// UtilityLens web app shell: picker → tabs (Atlas, Setups, Operator, What changed,
// Counter plan, Dossier). No framework; every number shown carries its n.

import "./styles.css";
import { api, type MapInfo, type Team } from "./api";
import { readHash, VIEWS, writeHash, type State } from "./state";
import { clear, errorBox, h, loading } from "./util";
import { renderAtlas } from "./views/atlas";
import { renderDossier } from "./views/dossier";
import { renderDrift } from "./views/drift";
import { renderOperator } from "./views/operator";
import { renderPlan } from "./views/plan";
import { renderSetups } from "./views/setups";

const DISCLAIMER =
  "UtilityLens isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot " +
  "Games or anyone officially involved in producing or managing Riot Games properties. Riot " +
  "Games, and all associated properties are trademarks or registered trademarks of Riot Games, Inc.";

let state: State = readHash();
let teams: Team[] = [];
let maps: MapInfo[] = [];
let renderToken = 0;

const root = document.getElementById("app")!;
const teamSel = h("select", { id: "team", "aria-label": "Opponent team" });
const teamFilter = h("input", { id: "team-filter", type: "search", placeholder: "Filter teams…", "aria-label": "Filter teams" });
const gcOnly = h("input", { id: "gc", type: "checkbox" });
const mapSel = h("select", { id: "map", "aria-label": "Map" });
const sideSel = h("select", { id: "side", "aria-label": "Side" },
  h("option", { value: "" }, "Both sides"),
  h("option", { value: "attacker" }, "Attack"),
  h("option", { value: "defender" }, "Defense"));
const tabs = h("nav", { class: "tabs", role: "tablist" });
const main = h("main", { id: "view" });

function shell(): void {
  root.append(
    h("header", { class: "top" },
      h("div", { class: "brand" },
        h("span", { class: "logo", "aria-hidden": "true" }),
        h("div", {}, h("h1", {}, "UtilityLens"), h("p", {}, "See the opponent's utility before they throw it."))),
      h("div", { class: "picker" },
        h("label", {}, "Opponent", h("div", { class: "row" }, teamFilter, teamSel)),
        h("label", { class: "check" }, gcOnly, "Game Changers only"),
        h("label", {}, "Map", mapSel),
        h("label", {}, "Side", sideSel))),
    tabs,
    main,
    h("footer", {},
      h("p", {}, "Landing points are estimates from an ability-aware model. Maps are drawn from player-position data; no Riot art is used."),
      h("p", { class: "disclaimer" }, DISCLAIMER)),
  );
  for (const v of VIEWS) {
    tabs.append(h("button", {
      role: "tab", "data-view": v.id, onclick: () => { state = { ...state, view: v.id }; update(); },
    }, v.label));
  }
  teamFilter.addEventListener("input", fillTeams);
  gcOnly.addEventListener("change", fillTeams);
  teamSel.addEventListener("change", async () => {
    state = { ...state, team: teamSel.value || null, map: null };
    await loadMaps();
    update();
  });
  mapSel.addEventListener("change", () => { state = { ...state, map: mapSel.value || null }; update(); });
  sideSel.addEventListener("change", () => {
    const v = sideSel.value;
    state = { ...state, side: v === "attacker" || v === "defender" ? v : null };
    update();
  });
  window.addEventListener("hashchange", () => { state = readHash(); syncControls(); render(); });
}

function fillTeams(): void {
  const q = teamFilter.value.trim().toLowerCase();
  clear(teamSel);
  teamSel.append(h("option", { value: "" }, "— pick an opponent —"));
  for (const t of teams) {
    if (gcOnly.checked && !t.game_changers) continue;
    if (q && !t.name.toLowerCase().includes(q) && !t.team_id.includes(q)) continue;
    teamSel.append(h("option", { value: t.team_id, selected: t.team_id === state.team },
      `${t.name}${t.game_changers ? " · GC" : ""} (${t.series} series, ${t.rounds} rounds)`));
  }
}

async function loadMaps(): Promise<void> {
  maps = state.team ? await api.maps(state.team) : [];
  clear(mapSel);
  mapSel.append(h("option", { value: "" }, "— pick a map —"));
  for (const m of maps) mapSel.append(h("option", { value: m.map, selected: m.map === state.map }, `${m.map} (${m.rounds} rounds)`));
  if (!state.map && maps.length) state = { ...state, map: maps[0].map };
  mapSel.value = state.map ?? "";
}

function syncControls(): void {
  teamSel.value = state.team ?? "";
  mapSel.value = state.map ?? "";
  sideSel.value = state.side ?? "";
}

function update(): void {
  writeHash(state);
  syncControls();
  render();
}

function render(): void {
  const token = ++renderToken;
  for (const b of tabs.querySelectorAll("button")) {
    b.setAttribute("aria-selected", String(b.getAttribute("data-view") === state.view));
  }
  clear(main);
  if (!state.team) {
    main.append(h("section", { class: "empty" },
      h("h2", {}, "Pick an opponent"),
      h("p", {}, "Choose a team and a map. UtilityLens shows where their utility lands, the setups it adds up to, the early tells that predict them, their Operator habits and what changed recently.")));
    return;
  }
  if (!state.map && state.view !== "dossier") {
    main.append(h("p", { class: "muted pad" }, "This team has no maps in the cache."));
    return;
  }
  const isCurrent = () => token === renderToken;
  const ctx = { team: state.team, map: state.map ?? "", side: state.side, isCurrent };
  const views = { atlas: renderAtlas, setups: renderSetups, operator: renderOperator, drift: renderDrift, plan: renderPlan, dossier: renderDossier };
  views[state.view](main, ctx).catch((err) => { if (isCurrent()) { clear(main); main.append(errorBox(err)); } });
}

async function boot(): Promise<void> {
  shell();
  main.append(loading("Loading teams from the local cache…"));
  try {
    teams = await api.teams();
  } catch (err) {
    clear(main);
    main.append(errorBox(err), h("p", { class: "muted pad" }, "Is the API running (make api) and the cache built (make ingest)?"));
    return;
  }
  fillTeams();
  if (state.team) await loadMaps();
  syncControls();
  render();
}

boot();

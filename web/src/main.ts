// UtilityLens web app shell: picker → tabs (Atlas, Setups, Operator, What changed,
// Counter plan, Dossier). No framework; every number shown carries its n.

import "./styles.css";
import { api, DEMO, demoStart, type MapInfo, type Team } from "./api";
import { readHash, VIEWS, writeHash, type State } from "./state";
import { clear, errorBox, h, loading } from "./util";
import { renderAtlas } from "./views/atlas";
import { renderDossier } from "./views/dossier";
import { renderDrift } from "./views/drift";
import { renderOperator } from "./views/operator";
import { cardEl, renderPlan } from "./views/plan";
import { renderSetups } from "./views/setups";

const DISCLAIMER =
  "UtilityLens isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot " +
  "Games or anyone officially involved in producing or managing Riot Games properties. Riot " +
  "Games, and all associated properties are trademarks or registered trademarks of Riot Games, Inc.";

const REPO_URL = "https://github.com/natrajexplore/Utilitylens_cloudxJet";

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
  if (DEMO) {
    root.append(h("div", { class: "demo-banner no-print" },
      h("strong", {}, "Hackathon demo. "), "Past matches, selected teams, computed results only. The full app runs on your own machine: ",
      h("a", { href: REPO_URL, target: "_blank", rel: "noopener noreferrer" }, "code and setup"), "."));
  }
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
      DEMO ? h("p", {}, "Results are computed from official GRID esports data under the hackathon's data licence. Source data: GRID eSports GmbH, Riot Games, Inc. and Cloud9 Esports, Inc.") : null,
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
    if (DEMO) void renderStart(token);
    main.append(h("section", { class: "empty" },
      h("h2", {}, "Pick an opponent"),
      h("p", {}, "Choose a team and a map. UtilityLens shows where their utility lands, the setups it adds up to, the early tells that go with them, their Operator habits and what changed recently.")));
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

/** Demo start page: one evidence-backed card per team, so a judge sees a result at once. */
async function renderStart(token: number): Promise<void> {
  const entries = (await demoStart()).filter((e) => e.card);
  if (token !== renderToken || !entries.length) return;
  main.append(h("section", { class: "demo-start" }, h("h2", {}, "Or start with a finding"),
    h("div", { class: "setup-cols" }, ...entries.map((e) => h("div", { class: "col" },
      h("h3", {}, `${e.name} · ${e.map}, attack`),
      e.met ? h("p", { class: "muted small" }, `Last met ${e.met.team} on ${e.met.date}`) : null,
      cardEl(e.card!),
      h("button", { class: "primary", onclick: () => void openFinding(e.team, e.map) }, "See the evidence"))))));
}

async function openFinding(team: string, map: string): Promise<void> {
  state = { view: "plan", team, map, side: "attacker" };
  fillTeams();
  await loadMaps();
  update();
}

async function boot(): Promise<void> {
  shell();
  main.append(loading(DEMO ? "Loading teams…" : "Loading teams from the local cache…"));
  try {
    teams = await api.teams();
  } catch (err) {
    clear(main);
    main.append(errorBox(err));
    if (!DEMO) main.append(h("p", { class: "muted pad" }, "Is the API running (make api) and the cache built (make ingest)?"));
    return;
  }
  fillTeams();
  if (state.team) await loadMaps();
  syncControls();
  render();
}

boot();

// Typed client for the local UtilityLens API (same origin: Vite proxy or FastAPI static).

export type Side = "attacker" | "defender";

export interface Team { team_id: string; name: string; series: number; rounds: number; game_changers: boolean }
export interface MapInfo { map: string; games: number; rounds: number }
export interface SeriesInfo {
  series_id: string; event: string; stage: string; date: string;
  low_rate: boolean; has_supplement: boolean; opponent: string;
}
export interface SiteInfo { name: string; x: number; y: number; n: number; inferred: boolean }
export interface AtlasPoint {
  kind: string; ability: string; agent: string | null; t: number;
  x: number | null; y: number | null; cast_x: number; cast_y: number;
  estimated: boolean; method: string; halo_cm: number; low_rate: boolean;
  round: string; side: string | null;
}
export interface Atlas {
  n_rounds: number; n_low_rate_rounds: number; points: AtlasPoint[];
  counts: Record<string, number>; unplaced: Record<string, number>; note: string; sites: SiteInfo[];
}
export interface VideoRound {
  date: string; event: string | null; opponent: string | null; game: string; round_no: number | null;
  won: boolean | null; site: string | null; utility: { clock: string; kind: string; zone: string }[];
}
export interface SetupInfo {
  id: string; name: string; n: number; share: number; win_rate: number | null;
  win_ci: [number, number] | null; wins: number; decided: number; timing: [string, string] | null;
  sites: Record<string, number>; signature: string[]; round_keys: string[];
  rounds?: VideoRound[]; // /api/setups only, not the dossier
}
export interface TellInfo {
  setup_id: string; setup: string; cue: string; text: string; p: number; ci: [number, number];
  support: number; hits: number; lift: number; base_rate: number;
}
export interface Setups { n_rounds: number; n_rare_rounds: number; n_no_utility?: number; setups: SetupInfo[]; tells: TellInfo[]; n_low_rate_rounds?: number }
export interface RateInfo { k: number; n: number; rate: number | null; ci: [number, number] | null }
export interface HoldInfo { x: number; y: number; n: number; sides: Record<string, number>; median_t: string | null; lines: number[][] }
export interface PlayerOp {
  player_id: string; name: string; rounds: number; op_rounds: number; op_share: number | null;
  by_side: Record<string, { rounds: number; op_rounds: number }>; openings: RateInfo;
  op_openings: RateInfo; op_kills: number; first_op_kill: string | null; holds: HoldInfo[];
}
export interface SetupChange {
  setup_id: string; name: string; recent: number; recent_n: number; baseline: number;
  baseline_n: number; label: string; recent_share: number; baseline_share: number;
}
export interface TokenChange { token: string; recent: number; recent_n: number; baseline: number; baseline_n: number; label: string; text: string }
export interface Drift {
  split: string; recent_rounds: number; baseline_rounds: number; recent_series: string[];
  setups: SetupChange[]; tokens: TokenChange[]; mix: Record<string, { recent: number; baseline: number }>;
}
export interface Card { kind: string; title: string; body: string; evidence: string; n: number }
export interface SilhouetteMeta {
  width: number; height: number; n_points: number;
  bounds: { min_x: number; min_y: number; max_x: number; max_y: number };
}
export interface DossierPage {
  map: string; rounds: number;
  sides: Record<Side, Setups & { cards: Card[] }>;
  operator: PlayerOp[]; operator_cards: Card[];
}
export interface Dossier { team: string; team_name: string; series: SeriesInfo[]; pages: DossierPage[]; note: string }
export type Zones = Record<string, [number, number][]>;
/** Start page of the hosted demo: one counter card per team. */
export interface DemoStart {
  team: string; name: string; map: string; side: Side; card: Card | null;
  met: { team: string; date: string } | null;
}

export class ApiError extends Error {
  constructor(message: string, readonly status: number) { super(message); }
}

function qs(params: Record<string, string | number | boolean | string[] | null | undefined>): string {
  const u = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === null || v === undefined || v === "") continue;
    if (Array.isArray(v)) v.forEach((x) => u.append(k, x));
    else u.set(k, String(v));
  }
  const s = u.toString();
  return s ? `?${s}` : "";
}

async function get<T>(path: string): Promise<T> {
  const r = await fetch(path, { headers: { Accept: "application/json" } });
  if (!r.ok) {
    let detail = r.statusText;
    try { detail = (await r.json()).detail ?? detail; } catch { /* not JSON */ }
    throw new ApiError(typeof detail === "string" ? detail : JSON.stringify(detail), r.status);
  }
  return (await r.json()) as T;
}

const enc = encodeURIComponent;

const localApi = {
  teams: () => get<Team[]>("/api/teams"),
  maps: (team: string) => get<MapInfo[]>(`/api/teams/${enc(team)}/maps`),
  series: (team: string) => get<SeriesInfo[]>(`/api/teams/${enc(team)}/series`),
  atlas: (team: string, map: string, side: Side | null, rounds: string, result: string) =>
    get<Atlas>(`/api/atlas${qs({ team, map, side, rounds, result })}`),
  setups: (team: string, map: string, side: Side | null) =>
    get<Setups>(`/api/setups${qs({ team, map, side })}`),
  operator: (team: string, map: string) =>
    get<{ players: PlayerOp[] }>(`/api/operator${qs({ team, map })}`),
  drift: (team: string, map: string, side: Side | null, lastN: number, byPatch: boolean) =>
    get<Drift>(`/api/drift${qs({ team, map, side, last_n: lastN, by_patch: byPatch })}`),
  counters: (team: string, map: string, side: Side | null) =>
    get<{ cards: Card[] }>(`/api/counters${qs({ team, map, side })}`),
  dossier: (team: string, maps: string[]) => get<Dossier>(`/api/dossier${qs({ team, maps })}`),
  silhouetteMeta: (map: string) => get<SilhouetteMeta>(`/api/silhouette/${enc(map)}.json`),
  silhouetteUrl: (map: string) => `/api/silhouette/${enc(map)}.png`,
  zones: (map: string) => get<Zones>(`/api/zones/${enc(map)}`),
  saveZones: async (map: string, zones: Zones) => {
    const r = await fetch(`/api/zones/${enc(map)}`, {
      method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(zones),
    });
    if (!r.ok) throw new ApiError((await r.json()).detail ?? r.statusText, r.status);
    return (await r.json()) as { map: string; zones: number };
  },
};

/** Hosted demo (`npm run build:demo`): the same screens on files written by
 *  `python -m utilitylens.demo`. Paths here must match that exporter. */
export const DEMO = import.meta.env.MODE === "demo";

const file = (team: string, map: string, name: string) => `data/${enc(team)}/${enc(map)}/${name}.json`;
const demoApi: typeof localApi = {
  teams: () => get("data/teams.json"),
  maps: (team) => get(`data/${enc(team)}/maps.json`),
  series: () => Promise.reject(new ApiError("not part of the demo", 404)),
  atlas: (team, map, side, rounds, result) => get(file(team, map, `atlas-${side ?? "all"}-${rounds}-${result}`)),
  setups: (team, map, side) => get(file(team, map, `setups-${side}`)),
  operator: (team, map) => get(file(team, map, "operator")),
  drift: (team, map, side, lastN, byPatch) => get(file(team, map, `drift-${side}-${byPatch ? "patch" : lastN}`)),
  counters: (team, map, side) => get(file(team, map, `counters-${side}`)),
  dossier: (team) => get(`data/${enc(team)}/dossier.json`),
  silhouetteMeta: (map) => get(`data/maps/${enc(map)}.json`),
  silhouetteUrl: (map) => `data/maps/${enc(map)}.png`,
  zones: (map) => get(`data/maps/${enc(map)}-zones.json`),
  saveZones: () => Promise.reject(new ApiError("the demo is read-only", 405)),
};

export const api: typeof localApi = DEMO ? demoApi : localApi;
export const demoStart = () => get<DemoStart[]>("data/start.json");

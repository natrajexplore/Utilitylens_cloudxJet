// App state, mirrored in the URL hash so a view can be reloaded or bookmarked locally.

import type { Side } from "./api";

export type View = "atlas" | "setups" | "operator" | "drift" | "plan" | "dossier";
export const VIEWS: { id: View; label: string }[] = [
  { id: "atlas", label: "Utility Atlas" },
  { id: "setups", label: "Setups & tells" },
  { id: "operator", label: "Operator" },
  { id: "drift", label: "What changed" },
  { id: "plan", label: "Counter plan" },
  { id: "dossier", label: "Dossier" },
];

export interface State {
  view: View;
  team: string | null;
  map: string | null;
  side: Side | null;
}

export function readHash(): State {
  const [path, query = ""] = location.hash.replace(/^#\/?/, "").split("?");
  const p = new URLSearchParams(query);
  const view = (VIEWS.find((v) => v.id === path)?.id ?? "atlas") as View;
  const side = p.get("side");
  return {
    view,
    team: p.get("team"),
    map: p.get("map"),
    side: side === "attacker" || side === "defender" ? side : null,
  };
}

export function writeHash(s: State): void {
  const p = new URLSearchParams();
  if (s.team) p.set("team", s.team);
  if (s.map) p.set("map", s.map);
  if (s.side) p.set("side", s.side);
  const next = `#/${s.view}?${p.toString()}`;
  if (location.hash !== next) history.replaceState(null, "", next);
}

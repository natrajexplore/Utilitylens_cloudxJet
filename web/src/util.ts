// DOM helpers, formatting and the UtilityLens palette (our own colours; no Riot art).

export const KIND_COLORS: Record<string, string> = {
  smoke: "#9fb4cc",
  flash: "#f4e06d",
  molly: "#ff7b47",
  recon: "#4fd6dc",
  wall: "#b48cff",
  trap: "#ff5d8f",
  heal: "#6fdc8c",
  other: "#c4c4c4",
};
export const KINDS = Object.keys(KIND_COLORS);

export function kindColor(kind: string): string {
  return KIND_COLORS[kind] ?? KIND_COLORS.other;
}

type Child = Node | string | number | null | undefined | false;

/** Tiny hyperscript: text is always inserted as text nodes (no innerHTML from data). */
export function h<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  attrs: Record<string, string | number | boolean | EventListener | null | undefined> = {},
  ...children: (Child | Child[])[]
): HTMLElementTagNameMap[K] {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2), v as EventListener);
    else if (k === "class") el.className = String(v);
    else if (v === true) el.setAttribute(k, "");
    else el.setAttribute(k, String(v));
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

export function clear(el: Element): void {
  while (el.firstChild) el.removeChild(el.firstChild);
}

export function pct(x: number | null | undefined): string {
  return x === null || x === undefined ? "–" : `${Math.round(x * 100)}%`;
}

export function ci(c: [number, number] | null | undefined): string {
  return c ? `${pct(c[0])}–${pct(c[1])}` : "–";
}

export function clock(s: number): string {
  const v = Math.max(0, Math.round(s));
  return `${Math.floor(v / 60)}:${String(v % 60).padStart(2, "0")}`;
}

export function loading(text = "Loading…"): HTMLElement {
  return h("div", { class: "muted pad" }, text);
}

export function errorBox(err: unknown): HTMLElement {
  const msg = err instanceof Error ? err.message : String(err);
  return h("div", { class: "error" }, h("strong", {}, "Couldn't load: "), msg);
}

export function nBadge(n: number, label = "n"): HTMLElement {
  return h("span", { class: "n" }, `${label}=${n}`);
}

export function swatch(kind: string): HTMLElement {
  const s = h("span", { class: "swatch" });
  s.style.background = kindColor(kind);
  return s;
}

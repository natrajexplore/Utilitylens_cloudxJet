// Canvas map: the data-drawn silhouette plus a world↔canvas transform (world cm, y up).

import { api, type SilhouetteMeta, type SiteInfo, type Zones } from "./api";
import { kindColor } from "./util";

const imageCache = new Map<string, Promise<{ img: HTMLImageElement; meta: SilhouetteMeta }>>();

export function loadSilhouette(map: string): Promise<{ img: HTMLImageElement; meta: SilhouetteMeta }> {
  let p = imageCache.get(map);
  if (!p) {
    p = Promise.all([
      api.silhouetteMeta(map),
      new Promise<HTMLImageElement>((resolve, reject) => {
        const img = new Image();
        img.onload = () => resolve(img);
        img.onerror = () => reject(new Error(`silhouette for ${map} failed to load`));
        img.src = api.silhouetteUrl(map);
      }),
    ]).then(([meta, img]) => ({ img, meta }));
    p.catch(() => imageCache.delete(map));
    imageCache.set(map, p);
  }
  return p;
}

/** Halo opacity for n points: overlapping halos must not fog the map when n is large. */
export function haloAlphaFor(n: number): number {
  return n <= 0 ? 0 : Math.min(0.12, 6 / n);
}

export class MapView {
  readonly canvas: HTMLCanvasElement;
  readonly ctx: CanvasRenderingContext2D;
  meta: SilhouetteMeta | null = null;
  img: HTMLImageElement | null = null;
  private cssW = 0;
  private cssH = 0;

  constructor(readonly size = 640) {
    this.canvas = document.createElement("canvas");
    this.canvas.className = "map";
    const ctx = this.canvas.getContext("2d");
    if (!ctx) throw new Error("canvas 2D not available");
    this.ctx = ctx;
  }

  async load(map: string): Promise<void> {
    const { img, meta } = await loadSilhouette(map);
    this.img = img;
    this.meta = meta;
    const ratio = meta.height / meta.width;
    this.cssW = this.size;
    this.cssH = Math.round(this.size * ratio);
    const dpr = window.devicePixelRatio || 1;
    this.canvas.width = Math.round(this.cssW * dpr);
    this.canvas.height = Math.round(this.cssH * dpr);
    this.canvas.style.width = `${this.cssW}px`;
    this.canvas.style.height = `${this.cssH}px`;
    this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }

  /** World (cm) → canvas CSS pixels. */
  toCanvas(x: number, y: number): [number, number] {
    const b = this.meta!.bounds;
    return [((x - b.min_x) / (b.max_x - b.min_x)) * this.cssW, ((b.max_y - y) / (b.max_y - b.min_y)) * this.cssH];
  }

  /** Canvas CSS pixels → world (cm). */
  toWorld(px: number, py: number): [number, number] {
    const b = this.meta!.bounds;
    return [b.min_x + (px / this.cssW) * (b.max_x - b.min_x), b.max_y - (py / this.cssH) * (b.max_y - b.min_y)];
  }

  /** cm → CSS pixels (for halo radii). */
  scale(cm: number): number {
    const b = this.meta!.bounds;
    return (cm / (b.max_x - b.min_x)) * this.cssW;
  }

  drawBase(): void {
    const { ctx } = this;
    ctx.clearRect(0, 0, this.cssW, this.cssH);
    ctx.fillStyle = "#0b1118";
    ctx.fillRect(0, 0, this.cssW, this.cssH);
    if (this.img) {
      ctx.imageSmoothingEnabled = true;
      ctx.drawImage(this.img, 0, 0, this.cssW, this.cssH);
    }
  }

  drawSites(sites: SiteInfo[]): void {
    const { ctx } = this;
    ctx.font = "600 12px system-ui, sans-serif";
    ctx.textAlign = "center";
    for (const s of sites) {
      const [px, py] = this.toCanvas(s.x, s.y);
      ctx.strokeStyle = "rgba(255,255,255,0.35)";
      ctx.setLineDash([3, 3]);
      ctx.beginPath();
      ctx.arc(px, py, this.scale(1200), 0, Math.PI * 2);
      ctx.stroke();
      ctx.setLineDash([]);
      const label = s.inferred ? `${s.name} (inferred)` : s.name;
      const w = ctx.measureText(label).width + 10;
      const lx = Math.min(Math.max(px, w / 2 + 2), this.cssW - w / 2 - 2);
      let ly = py - this.scale(1200) - 6;
      if (ly < 16) ly = py + this.scale(1200) + 16;  // no room above: put it below
      ctx.fillStyle = "rgba(11,17,24,0.8)";
      ctx.fillRect(lx - w / 2, ly - 12, w, 16);
      ctx.fillStyle = "rgba(230,240,250,0.95)";
      ctx.fillText(label, lx, ly);
    }
  }

  drawZones(zones: Zones, highlight?: string): void {
    const { ctx } = this;
    ctx.font = "600 11px system-ui, sans-serif";
    ctx.textAlign = "center";
    for (const [name, poly] of Object.entries(zones)) {
      if (poly.length < 3) continue;
      ctx.beginPath();
      poly.forEach(([x, y], i) => {
        const [px, py] = this.toCanvas(x, y);
        if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
      });
      ctx.closePath();
      ctx.fillStyle = name === highlight ? "rgba(255,200,80,0.18)" : "rgba(120,200,255,0.08)";
      ctx.fill();
      ctx.strokeStyle = name === highlight ? "#ffc850" : "rgba(120,200,255,0.6)";
      ctx.lineWidth = 1.2;
      ctx.stroke();
      const cx = poly.reduce((a, p) => a + p[0], 0) / poly.length;
      const cy = poly.reduce((a, p) => a + p[1], 0) / poly.length;
      const [px, py] = this.toCanvas(cx, cy);
      ctx.fillStyle = "rgba(200,230,255,0.85)";
      ctx.fillText(name, px, py);
    }
  }

  /** An estimated landing: a translucent uncertainty halo and a solid dot. */
  drawEstimate(x: number, y: number, kind: string, haloCm: number, alpha = 1, haloAlpha = 0.12): void {
    const { ctx } = this;
    const [px, py] = this.toCanvas(x, y);
    const c = kindColor(kind);
    ctx.fillStyle = c;
    if (haloAlpha > 0) {
      ctx.globalAlpha = haloAlpha * alpha;
      ctx.beginPath();
      ctx.arc(px, py, Math.max(3, this.scale(haloCm)), 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.globalAlpha = 0.95 * alpha;
    ctx.beginPath();
    ctx.arc(px, py, 2.6, 0, Math.PI * 2);
    ctx.fill();
    ctx.globalAlpha = 1;
  }

  /** Landing unknown (map-targeted ability): dashed ring at the caster's position. */
  drawUnknown(x: number, y: number, kind: string, alpha = 1): void {
    const { ctx } = this;
    const [px, py] = this.toCanvas(x, y);
    ctx.globalAlpha = 0.8 * alpha;
    ctx.strokeStyle = kindColor(kind);
    ctx.setLineDash([2, 2]);
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    ctx.arc(px, py, 4.5, 0, Math.PI * 2);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.globalAlpha = 1;
  }

  line(x1: number, y1: number, x2: number, y2: number, color: string, alpha = 0.6): void {
    const { ctx } = this;
    const [a, b] = this.toCanvas(x1, y1);
    const [c, d] = this.toCanvas(x2, y2);
    ctx.globalAlpha = alpha;
    ctx.strokeStyle = color;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(a, b);
    ctx.lineTo(c, d);
    ctx.stroke();
    ctx.globalAlpha = 1;
  }

  disc(x: number, y: number, rPx: number, fill: string, label?: string): void {
    const { ctx } = this;
    const [px, py] = this.toCanvas(x, y);
    ctx.fillStyle = fill;
    ctx.beginPath();
    ctx.arc(px, py, rPx, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = "#0b1118";
    ctx.lineWidth = 1.5;
    ctx.stroke();
    if (label) {
      ctx.fillStyle = "#0b1118";
      ctx.font = "700 11px system-ui, sans-serif";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(label, px, py);
      ctx.textBaseline = "alphabetic";
    }
  }
}

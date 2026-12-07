import type { Side } from "../api";

export interface ViewCtx {
  team: string;
  map: string;
  side: Side | null;
  /** False once the user has moved on; async renders must stop touching the DOM. */
  isCurrent: () => boolean;
}

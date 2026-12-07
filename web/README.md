# web/: UtilityLens UI

Vite + TypeScript + HTML Canvas, no UI framework. Talks to the local API only.

- `npm ci && npm run build`: typecheck + build into `dist/`, served by the API at http://127.0.0.1:8000
- `npm run dev`: dev server on http://127.0.0.1:5173, proxying `/api` to port 8000

`src/main.ts` is the shell and picker, `src/mapview.ts` the canvas map, `src/views/` has
one file per screen (Atlas + zone editor, Setups, Operator, What changed, Counter plan, Dossier).

Rules: no Riot art (maps come from `/api/silhouette/{map}.png`), own palette, Riot
disclaimer in the footer, every number shows its n, landing points labelled "estimated".

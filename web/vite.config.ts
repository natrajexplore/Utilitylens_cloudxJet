import { defineConfig } from "vite";

// Dev: the Vite server (127.0.0.1:5173) proxies /api to the local FastAPI (127.0.0.1:8000).
// Build: `npm run build` writes web/dist, which FastAPI then serves at http://127.0.0.1:8000/.
export default defineConfig({
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    proxy: { "/api": "http://127.0.0.1:8000", "/health": "http://127.0.0.1:8000" },
  },
  preview: { host: "127.0.0.1", port: 5173 },
  build: { outDir: "dist", sourcemap: false },
});

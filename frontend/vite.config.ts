import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// During local dev, proxy API + WS to the backend so the SPA can use
// same-origin relative paths (/api, /ws) exactly like in production.
export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    port: 5173,
    proxy: {
      "/api": { target: "http://127.0.0.1:8000", changeOrigin: true },
      "/ws": { target: "ws://127.0.0.1:8000", ws: true },
      "/media": { target: "http://127.0.0.1:8000", changeOrigin: true },
      "/static": { target: "http://127.0.0.1:8000", changeOrigin: true },
    },
  },
});

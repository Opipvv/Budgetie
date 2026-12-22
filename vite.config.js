import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Flask sirve static/ en la raíz: el build se vierte ahí (sin vaciar: sw.js,
// icon.svg, manifest y style.css fuente viven ahí).
export default defineConfig({
  plugins: [react()],
  build: { outDir: "static", emptyOutDir: false },
  server: { proxy: { "/api": "http://localhost:5000" } },
});

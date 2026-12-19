import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// "demo" builds the free version for GitHub Pages: no server, saved results only.
export default defineConfig(({ mode }) => ({
  plugins: [react()],
  base: "./",
  publicDir: mode === "demo" ? "demo" : "public",
  build: { outDir: mode === "demo" ? "../docs" : "../backend/static", emptyOutDir: mode !== "demo" },
  server: { proxy: { "/api": "http://localhost:8000" } },
}));

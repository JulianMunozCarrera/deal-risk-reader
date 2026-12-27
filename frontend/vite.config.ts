import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Demo build for GitHub Pages
export default defineConfig(({ mode }) => ({
  plugins: [react()],
  base: "./",
  publicDir: mode === "demo" ? "demo" : "public",
  build: { outDir: mode === "demo" ? "../docs" : "../backend/static", emptyOutDir: mode !== "demo" },
  server: { proxy: { "/api": "http://localhost:8000" } },
}));

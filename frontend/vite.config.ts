import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

const backend = `http://127.0.0.1:${process.env.CLIPSHIP_PORT ?? "8765"}`;

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    {
      // In dev, inject the token printed by `python -m clipship --dev`.
      name: "clipship-dev-token",
      apply: "serve",
      transformIndexHtml: (html) => html.replace("__CLIPSHIP_TOKEN__", process.env.CLIPSHIP_TOKEN ?? "").replace("__CLIPSHIP_FEATURES__", process.env.CLIPSHIP_PUBLISHING ? "publishing" : ""),
    },
  ],
  server: { port: 5173, strictPort: true, host: "127.0.0.1", proxy: { "/api": backend } },
  build: {
    outDir: "dist", emptyOutDir: true, sourcemap: false,
    // Stable file names (no hashes) so updates overwrite files instead of piling up.
    rollupOptions: { output: { entryFileNames: "assets/app.js", chunkFileNames: "assets/[name].js", assetFileNames: "assets/[name][extname]" } },
  },
});

import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

const dataDir = fileURLToPath(new URL("../../data", import.meta.url));

// Production rules (plan 11.4): no source maps, no inlined data: assets, no
// comments that point at internal names. The shop content is read from /data so
// there is one source of truth.
export default defineConfig({
  plugins: [react()],
  resolve: { alias: { "@data": dataDir } },
  server: { fs: { allow: [".", dataDir] } },
  build: {
    sourcemap: false,
    assetsInlineLimit: 0,
    minify: true,
  },
  esbuild: { legalComments: "none" },
  test: { include: ["src/**/*.test.ts"] },
});

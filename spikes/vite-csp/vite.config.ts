import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// No source maps in production; assets inlined as data: URLs are disabled so
// every asset is a same-origin file.
export default defineConfig({
  plugins: [react()],
  build: { sourcemap: false, assetsInlineLimit: 0 },
});

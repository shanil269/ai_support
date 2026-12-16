import type { NextConfig } from "next";

// Static export only: no server, no server actions. SRI is toggled for the second run.
const config: NextConfig = {
  output: "export",
  trailingSlash: true,
  images: { unoptimized: true },
  productionBrowserSourceMaps: false,
  experimental: process.env.SPIKE_SRI ? { sri: { algorithm: "sha256" } } : {},
};

export default config;

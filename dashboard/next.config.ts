import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  // The dashboard is a self-contained replay client: trace JSON lives in
  // public/traces and is fetched at runtime, so no server data layer is needed.
};

export default nextConfig;

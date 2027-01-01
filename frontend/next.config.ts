import type { NextConfig } from "next";

const backend = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";
const nextConfig: NextConfig = {
  async rewrites() {
    return [
      { source: "/api/:path*", destination: `${backend}/api/:path*` },
      { source: "/legacy", destination: `${backend}/legacy` },
      { source: "/static/:path*", destination: `${backend}/static/:path*` },
      { source: "/respond/:token", destination: `${backend}/respond/:token` },
    ];
  },
};
export default nextConfig;

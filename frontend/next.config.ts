import type { NextConfig } from "next";

const apiBase = (
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000"
).replace(/\/+$/, "");

const nextConfig: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  async rewrites() {
    return [
      {
        source: "/mcp",
        destination: `${apiBase}/mcp/`,
      },
      {
        source: "/mcp/:path*",
        destination: `${apiBase}/mcp/:path*`,
      },
      {
        source: "/api/eval/:path*",
        destination: `${apiBase}/api/eval/:path*`,
      },
      {
        source: "/health/:path*",
        destination: `${apiBase}/health/:path*`,
      },
    ];
  },
};

export default nextConfig;

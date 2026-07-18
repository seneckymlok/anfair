import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Local dev is reached via 127.0.0.1 (Supabase/orchestrator use it too);
  // without this Next 16 rejects dev asset/HMR requests from that origin.
  allowedDevOrigins: ["127.0.0.1"],
};

export default nextConfig;

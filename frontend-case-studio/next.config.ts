import type { NextConfig } from "next"
import { PHASE_DEVELOPMENT_SERVER } from "next/constants"

export default function config(phase: string): NextConfig {
  const shared: NextConfig = { trailingSlash: true, images: { unoptimized: true } }

  if (phase !== PHASE_DEVELOPMENT_SERVER) return { ...shared, output: "export" }

  return {
    ...shared,
    agentRules: false,
    devIndicators: false,
    skipTrailingSlashRedirect: true,
    async rewrites() {
      return [{ source: "/v2/:path*", destination: "https://doubleu.team/v2/:path*" }]
    },
  }
}

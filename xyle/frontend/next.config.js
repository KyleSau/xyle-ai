const path = require("path");

/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Fix wrong monorepo root detection (lockfile in user home dir)
  outputFileTracingRoot: path.join(__dirname),
  // Avoid Windows EPERM on default .next/trace from stale/corrupt builds.
  // Overridable so verification can build into a separate dir (e.g. .next-verify)
  // without corrupting a running `next dev` server's .next cache.
  distDir: process.env.NEXT_DIST_DIR || ".next",
};

module.exports = nextConfig;
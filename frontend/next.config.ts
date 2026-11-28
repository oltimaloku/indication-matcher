import type { NextConfig } from "next";

// STATIC_EXPORT=1 (the Dockerfile's build) writes a static site to out/, which the backend serves on the
// same origin as the API. A static export has no redirects, so there FastAPI sends /chat to /desk and / to
// /passcode (backend/app/main.py). Without the flag, `pnpm dev` and `pnpm build` work as before.
const staticExport = process.env.STATIC_EXPORT === "1";

const nextConfig: NextConfig = {
  ...(staticExport
    ? // Partial prerendering (which cacheComponents and partialPrefetching turn on) cannot run in an
      // export; no page uses "use cache", so the export leaves both off.
      { output: "export" as const, env: { NEXT_PUBLIC_SAME_ORIGIN: "1" } }
    : {
        cacheComponents: true,
        partialPrefetching: true,
        // The chat lives at /desk, as step 2 of the guided flow (N); old /chat links land on it.
        async redirects() {
          return [{ source: "/chat", destination: "/desk", permanent: false }];
        },
      }),
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;

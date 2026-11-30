import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { isAdminPath, isAllowedLocalRequest } from "./local-proxy.ts";

// Credentials exist only in this local Node process, never in the browser bundle.
// The production build uses the same-origin /api routes and user-supplied keys.
export default defineConfig({
  base: process.env.RAG_WEB_BASE || "/",
  plugins: [
    react(),
    {
      name: "local-api-origin-guard",
      configureServer(server) {
        server.middlewares.use((request, response, next) => {
          if (!request.url?.startsWith("/api")) return next();
          if (
            !isAllowedLocalRequest(
              request.headers.origin,
              request.headers["sec-fetch-site"],
            )
          ) {
            response
              .writeHead(403)
              .end("Cross-origin local API access is disabled.");
            return;
          }
          next();
        });
      },
    },
  ],
  server: {
    host: "127.0.0.1",
    port: 8501,
    strictPort: true,
    allowedHosts: ["localhost", "127.0.0.1"],
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        rewrite: (path) => path.replace(/^\/api/, ""),
        configure(proxy) {
          proxy.on("proxyReq", (request, incoming) => {
            const admin = isAdminPath(incoming.url || "");
            const token = admin
              ? process.env.RAG_LOCAL_UI_ADMIN_KEY
              : process.env.RAG_API_KEY;
            if (token && !incoming.headers.authorization)
              request.setHeader("Authorization", `Bearer ${token}`);
          });
        },
      },
    },
  },
});

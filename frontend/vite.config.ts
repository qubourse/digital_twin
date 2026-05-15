import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const proxyTarget = env.VITE_DEV_API_PROXY_TARGET || "http://localhost:8000";
  const useProxy = !env.VITE_API_BASE_URL?.trim();

  return {
    plugins: [react()],
    server: {
      port: 5173,
      host: true,
      proxy: useProxy
        ? {
            "/v1": { target: proxyTarget, changeOrigin: true },
            "/health": { target: proxyTarget, changeOrigin: true },
            "/version": { target: proxyTarget, changeOrigin: true },
          }
        : undefined,
    },
  };
});

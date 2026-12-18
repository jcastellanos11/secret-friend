import { defineConfig, loadEnv } from "vite";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig(({ mode }) => ({
  plugins: [tailwindcss()],
  server: {
    proxy: {
      "/health": loadEnv(mode, ".", "API_").API_TARGET || "http://127.0.0.1:8000",
      "/api": loadEnv(mode, ".", "API_").API_TARGET || "http://127.0.0.1:8000",
    },
  },
}));

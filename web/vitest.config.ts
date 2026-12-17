import { defineConfig } from "vitest/config";
import vue from "@vitejs/plugin-vue";
import { alias } from "./build/utils";

export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias
  },
  test: {
    environment: "happy-dom",
    env: { VITE_ROUTER_HISTORY: "hash", VITE_PUBLIC_PATH: "/" },
    include: ["tests/**/*.test.ts"]
  }
});

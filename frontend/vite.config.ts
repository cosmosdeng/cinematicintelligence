import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// 端口可配置：dev_up.sh 导出 API_PORT / FRONTEND_PORT 覆盖默认值
const apiPort = process.env.API_PORT ?? "8000";
const frontendPort = Number(process.env.FRONTEND_PORT ?? "5173");

export default defineConfig({
  plugins: [react()],
  server: {
    port: frontendPort,
    proxy: {
      "/api": `http://127.0.0.1:${apiPort}`,
    },
  },
});

import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  // During development, forward API calls to FastAPI.
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
});

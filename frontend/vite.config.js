import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  // During development, forward API calls to FastAPI.
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
  test: {
    coverage: {
      provider: "v8",
      include: ["src/**/*.{js,jsx}"],
      exclude: ["src/main.jsx", "src/**/*.test.{js,jsx}"],
      thresholds: { lines: 85, functions: 85, statements: 85 },
    },
  },
});
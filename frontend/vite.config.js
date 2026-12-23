import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// In production /api is the function in api/studio.js. Locally it goes straight to the backend.
const proxy = {
  "/api": {
    target: process.env.BACKEND_URL ?? "http://localhost:7860",
    rewrite: (path) => path.replace(/^\/api/, ""),
  },
};

export default defineConfig({ plugins: [react()], server: { proxy }, preview: { proxy } });

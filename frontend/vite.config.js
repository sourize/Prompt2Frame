import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// In production /api is the function in api/studio.js. Locally it goes straight to the backend.
const proxy = {
  "/api": {
    target: process.env.BACKEND_URL ?? "http://localhost:7860",
    rewrite: (path) => path.replace(/^\/api/, ""),
  },
};

// Link previews need a full address. Vercel names the production domain at build time.
const domain = process.env.VERCEL_PROJECT_PRODUCTION_URL;
const preview = { name: "preview-image", transformIndexHtml: (html) => (domain ? html.replace('"/og.png"', `"https://${domain}/og.png"`) : html) };

export default defineConfig({ plugins: [react(), preview], server: { proxy }, preview: { proxy } });

import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { checkApiUrl } from "./deployCheck.js";

checkApiUrl(process.env);

// Development: the React app runs on http://localhost:5173 and every request to /api/... is
// forwarded (proxied) to FastAPI on http://localhost:5000. To the browser it is all one origin,
// so no CORS setup is needed while developing.
// Deployed: there is no proxy; the app calls VITE_API_URL (the Render backend) directly, and the
// backend's CORS_ORIGINS must include the Vercel URL.
export default defineConfig({
  plugins: [react()],
  // true only in builds made by Vercel. Not import.meta.env.PROD: a local `npm run build` + `npm run preview`
  // is still our own laptop and needs the development login.
  define: { __DEPLOYED__: JSON.stringify(Boolean(process.env.VERCEL)) },
  server: {
    port: 5173,
    proxy: {
      "/api": `http://127.0.0.1:${process.env.API_PORT || 5000}`, // API_PORT: set by scripts/start_demo.ps1
    },
  },
});

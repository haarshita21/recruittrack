import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
// Development: the website runs on http://localhost:5173 and every request to /api/... is forwarded (proxied) to
// FastAPI on port 8000. To the browser it is all one origin, so no CORS setup is needed.
// API_PORT: set by scripts/start_demo.ps1 when the demo backend runs on another port.
// Tests (npm test, Vitest) need nothing extra here: each page test chooses jsdom itself (// @vitest-environment jsdom).
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': `http://127.0.0.1:${process.env.API_PORT || 8000}`,
    },
  },
})

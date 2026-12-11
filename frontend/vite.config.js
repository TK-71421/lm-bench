import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    // During `npm run dev`, any request to /api/... is forwarded to FastAPI, so the
    // browser only ever talks to one origin (no CORS setup needed). The proxy streams
    // responses as they arrive, which is what Server-Sent Events need.
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
});

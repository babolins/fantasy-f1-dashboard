import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  build: {
    // Output directly into the directory FastAPI serves as static assets
    outDir: '../backend/app/static',
    emptyOutDir: true,
  },
  server: {
    proxy: {
      // During development, forward /api requests to FastAPI
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
})

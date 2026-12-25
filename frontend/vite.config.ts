import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
export default defineConfig({
  // The content policy allows files from this site only, so nothing may be inlined as a data: address.
  build: { assetsInlineLimit: 0 }, plugins: [react()], server: { proxy: { '/api': 'http://localhost:8000', '/health': 'http://localhost:8000' } } })

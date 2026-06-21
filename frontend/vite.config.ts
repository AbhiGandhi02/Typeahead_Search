import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 3000,
    proxy: {
      '/suggest':      'http://localhost:8000',
      '/search':       'http://localhost:8000',
      '/trending':     'http://localhost:8000',
      '/cache':        'http://localhost:8000',
      '/metrics':      'http://localhost:8000',
      '/health':       'http://localhost:8000',
    },
  },
})

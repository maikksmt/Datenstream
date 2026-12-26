import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

const target = process.env.API_PROXY_TARGET ?? 'http://127.0.0.1:8000'
// Host bleibt erhalten, damit das Backend eigene Links korrekt bildet.
const proxy = Object.fromEntries(
  ['/api', '/admin', '/static', '/health'].map((path) => [path, { target, changeOrigin: false }]),
)

export default defineConfig({
  plugins: [react()],
  server: { host: '0.0.0.0', port: 8080, strictPort: true, proxy },
  preview: { host: '127.0.0.1', port: 4173, strictPort: true, proxy },
  build: { chunkSizeWarningLimit: 1700 },
  test: {
    environment: 'jsdom',
    include: ['tests/**/*.test.{ts,tsx}'],
    restoreMocks: true,
  },
})

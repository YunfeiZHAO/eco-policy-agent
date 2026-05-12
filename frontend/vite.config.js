import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const backendUrl = env.VITE_BACKEND_URL || 'http://localhost:8000'
  const frontendHost = env.FRONTEND_HOST || '0.0.0.0'
  const frontendPort = Number(env.FRONTEND_PORT || 5173)

  return {
    plugins: [vue()],
    server: {
      host: frontendHost,
      port: frontendPort,
      proxy: {
        '/api': backendUrl,
        '/health': backendUrl,
      },
    },
    build: {
      outDir: 'dist',
    },
  }
})

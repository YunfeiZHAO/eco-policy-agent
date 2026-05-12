import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    proxy: {
      '/api': 'http://100.115.150.120:8025',
      '/health': 'http://100.115.150.120:8025',
    },
  },
  build: {
    outDir: 'dist',
  },
})

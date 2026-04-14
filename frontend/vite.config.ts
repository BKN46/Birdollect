import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import path from 'path'

export default defineConfig({
  plugins: [react()],
  publicDir: 'static',
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  server: {
    host: '0.0.0.0',
    port: 36016,
    strictPort: true,
    allowedHosts: [
      "toogle.club"
    ],
    proxy: {
      '/data': {
        target: 'http://toogle.club:36017',
        changeOrigin: true,
      },
      '/api': {
        target: 'http://toogle.club:36017',
        changeOrigin: true,
      },
      '/ws': {
        target: 'http://toogle.club:36017',
        ws: true,
      },
    },
  },
})

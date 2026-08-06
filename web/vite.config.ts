import { fileURLToPath } from 'node:url'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  server: {
    // ローカルでは Vercel Function の代わりに vercel dev(:3000)へ流す。
    // ブラウザに secret key を置かないので、開発中も読み取りは必ず /api を通る。
    proxy: { '/api': 'http://localhost:3000' },
  },
})

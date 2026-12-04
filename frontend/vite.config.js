import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// 前端默认显式直连 http://localhost:8000（见 frontend/src/api/index.js 的 API_BASE），
// 不依赖 dev proxy：Vite 的 SPA fallback 会把加载过 index.html 的客户端后续 /api 请求
// 回退成 HTML。下面 proxy 仅作为兼容通道保留（例如把 VITE_API_BASE 置空走同源）。
const apiProxy = {
  '/api': {
    target: 'http://127.0.0.1:8000',
    changeOrigin: true,
    ws: false,
  },
}

export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    proxy: apiProxy,
  },
  preview: {
    port: 4173,
    proxy: apiProxy,
  },
})

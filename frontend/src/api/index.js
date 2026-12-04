const TOKEN_KEY = 'rag_eval_token'

// 前端显式直连后端，不依赖 vite dev proxy：
// Vite 的 SPA history fallback 会在同一客户端加载过 index.html 后把 /api 请求
// 回退成 HTML（浏览器正是这个请求顺序），导致页面接口间歇性拿到 HTML 而非 JSON。
// 后端 CORS 已放行本机来源；生产部署把 VITE_API_BASE 指向网关地址即可。
export const API_BASE = (import.meta.env.VITE_API_BASE || 'http://localhost:8000').replace(/\/+$/, '')

export function apiUrl(path) {
  return /^https?:\/\//.test(path) ? path : `${API_BASE}${path}`
}

export function getToken() {
  return localStorage.getItem(TOKEN_KEY)
}

export function setToken(token) {
  localStorage.setItem(TOKEN_KEY, token)
}

export function clearToken() {
  localStorage.removeItem(TOKEN_KEY)
}

export function authHeaders() {
  const token = getToken()
  return token ? { Authorization: `Bearer ${token}` } : {}
}

export async function apiFetch(url, options = {}) {
  const resp = await fetch(apiUrl(url), {
    ...options,
    headers: { 'Content-Type': 'application/json', ...authHeaders(), ...(options.headers || {}) },
  })
  if (resp.status === 401) {
    clearToken()
    window.location.href = '/login'
    throw new Error('登录已过期')
  }
  if (!resp.ok) {
    const body = await resp.json().catch(() => ({}))
    throw new Error(body.msg || `请求失败: ${resp.status}`)
  }
  return resp.json()
}

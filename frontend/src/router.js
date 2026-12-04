import { createRouter, createWebHistory } from 'vue-router'
import { getToken } from './api'
import Login from './views/Login.vue'
import KB from './views/KB.vue'
import Chat from './views/Chat.vue'
import Debug from './views/Debug.vue'
import EvalDatasets from './views/EvalDatasets.vue'
import EvalBoard from './views/EvalBoard.vue'

const routes = [
  { path: '/login', component: Login },
  { path: '/kb', component: KB },
  { path: '/chat', component: Chat },
  { path: '/debug', component: Debug },
  { path: '/eval/datasets', component: EvalDatasets },
  { path: '/eval/board', component: EvalBoard },
  { path: '/', redirect: '/chat' },
]

const router = createRouter({ history: createWebHistory(), routes })

// 未登录只能访问登录页；已登录访问 /login 直接回问答页
router.beforeEach((to) => {
  if (to.path !== '/login' && !getToken()) return '/login'
  if (to.path === '/login' && getToken()) return '/chat'
})

export default router

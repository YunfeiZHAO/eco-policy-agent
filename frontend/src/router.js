import { createRouter, createWebHistory } from 'vue-router'
import Home from './views/Home.vue'
import Database from './views/Database.vue'
import Ask from './views/Ask.vue'
import Settings from './views/Settings.vue'

const routes = [
  { path: '/', name: 'Home', component: Home },
  { path: '/database/:id', name: 'Database', component: Database, props: true },
  { path: '/ask/:id', name: 'Ask', component: Ask, props: true },
  { path: '/settings', name: 'Settings', component: Settings },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

export default router

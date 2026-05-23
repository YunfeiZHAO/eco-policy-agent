import { createRouter, createWebHistory } from 'vue-router'
import Home from './views/Home.vue'
import Database from './views/Database.vue'
import Ask from './views/Ask.vue'
import Workflow from './views/Workflow.vue'
import Workforce from './views/Workforce.vue'
import History from './views/History.vue'
import Settings from './views/Settings.vue'

const routes = [
  { path: '/', name: 'Home', component: Home },
  { path: '/database/:id', name: 'Database', component: Database, props: true },
  { path: '/ask/:id', name: 'Ask', component: Ask, props: true },
  { path: '/workflow/:id', name: 'Workflow', component: Workflow, props: true },
  { path: '/workforce/:id', name: 'Workforce', component: Workforce, props: true },
  { path: '/history/:id', name: 'History', component: History, props: true },
  { path: '/settings', name: 'Settings', component: Settings },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

export default router

<template>
  <div class="app-layout">
    <nav class="sidebar">
      <div class="sidebar-header">
        <h1>📄 S2W</h1>
        <span class="subtitle">Policy RAG</span>
      </div>
      <ul class="nav-links">
        <li>
          <router-link to="/" class="nav-link">
            <span class="icon">🏠</span> Databases
          </router-link>
        </li>
        <li>
          <router-link to="/settings" class="nav-link">
            <span class="icon">⚙️</span> Settings
          </router-link>
        </li>
      </ul>
      <div class="sidebar-footer">
        <div class="health-indicator" :class="{ connected: healthy }">
          {{ healthy ? 'API Connected' : 'Disconnected' }}
        </div>
      </div>
    </nav>
    <main class="main-content">
      <router-view />
    </main>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'

const healthy = ref(false)

async function checkHealth() {
  try {
    const res = await fetch('/health')
    healthy.value = res.ok
  } catch {
    healthy.value = false
  }
}

onMounted(() => {
  checkHealth()
  setInterval(checkHealth, 30000)
})
</script>

<style scoped>
.app-layout {
  display: flex;
  min-height: 100vh;
}

.sidebar {
  width: 220px;
  background: var(--surface);
  border-right: 1px solid var(--border);
  display: flex;
  flex-direction: column;
  padding: 20px 0;
  position: fixed;
  top: 0;
  bottom: 0;
  left: 0;
}

.sidebar-header {
  padding: 0 20px 20px;
  border-bottom: 1px solid var(--border);
}

.sidebar-header h1 {
  font-size: 20px;
  margin-bottom: 2px;
}

.subtitle {
  font-size: 12px;
  color: var(--text-muted);
}

.nav-links {
  list-style: none;
  padding: 12px 10px;
  flex: 1;
}

.nav-link {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 14px;
  border-radius: 8px;
  color: var(--text-muted);
  font-size: 14px;
  transition: all 0.2s;
}

.nav-link:hover,
.nav-link.router-link-active {
  background: var(--surface-alt);
  color: var(--text);
}

.sidebar-footer {
  padding: 12px 20px;
  border-top: 1px solid var(--border);
}

.health-indicator {
  font-size: 12px;
  color: var(--danger);
}

.health-indicator.connected {
  color: var(--success);
}

.main-content {
  flex: 1;
  margin-left: 220px;
  padding: 32px 40px;
  max-width: 1000px;
}
</style>

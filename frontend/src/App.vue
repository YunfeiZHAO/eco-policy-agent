<template>
  <n-config-provider :theme="isDark ? darkTheme : null">
    <n-message-provider>
    <n-dialog-provider>
    <n-layout has-sider style="height: 100vh">
      <n-layout-sider
        bordered
        :width="220"
        :native-scrollbar="false"
        content-style="display: flex; flex-direction: column; height: 100%;"
      >
        <div class="sider-divider-top">
          <n-text strong style="font-size: 20px">📄 Eco Workforce</n-text>
          <br />
          <n-text depth="3" style="font-size: 12px">Policy RAG</n-text>
        </div>

        <n-menu
          :value="activeKey"
          :options="menuOptions"
          :indent="24"
          style="flex: 1"
          @update:value="onMenuSelect"
        />

        <div class="sider-divider-bottom">
          <n-space justify="space-between" align="center">
            <n-text
              :type="healthy ? 'success' : 'error'"
              style="font-size: 12px"
            >
              {{ healthy ? 'API Connected' : 'Disconnected' }}
            </n-text>
            <n-radio-group
              :value="themeMode"
              size="tiny"
              @update:value="onThemeChange"
            >
              <n-radio-button value="light">☀️</n-radio-button>
              <n-radio-button value="system">💻</n-radio-button>
              <n-radio-button value="dark">🌙</n-radio-button>
            </n-radio-group>
          </n-space>
        </div>
      </n-layout-sider>

      <n-layout content-style="padding: 32px 40px;" :native-scrollbar="false">
        <div style="max-width: 1000px">
          <router-view />
        </div>
      </n-layout>
    </n-layout>
    </n-dialog-provider>
    </n-message-provider>
  </n-config-provider>
</template>

<script setup>
import { ref, onMounted, h, computed } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { darkTheme, NIcon, useOsTheme } from 'naive-ui'
import { HomeOutline, SettingsOutline } from '@vicons/ionicons5'

const osTheme = useOsTheme()
const router = useRouter()
const route = useRoute()
const healthy = ref(false)

// Theme management: 'system' | 'dark' | 'light'
const themeMode = ref(localStorage.getItem('theme-mode') || 'system')

const isDark = computed(() => {
  if (themeMode.value === 'dark') return true
  if (themeMode.value === 'light') return false
  return osTheme.value === 'dark'
})

function onThemeChange(mode) {
  themeMode.value = mode
  localStorage.setItem('theme-mode', mode)
}

const activeKey = computed(() => {
  if (route.path === '/') return '/'
  if (route.path.startsWith('/settings')) return '/settings'
  return route.path
})

const menuOptions = [
  {
    label: 'Databases',
    key: '/',
    icon: () => h(NIcon, null, { default: () => h(HomeOutline) }),
  },
  {
    label: 'Settings',
    key: '/settings',
    icon: () => h(NIcon, null, { default: () => h(SettingsOutline) }),
  },
]

function onMenuSelect(key) {
  router.push(key)
}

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
.sider-divider-top {
  padding: 20px 20px 16px;
  border-bottom: 1px solid v-bind("isDark ? 'rgba(255,255,255,0.09)' : 'rgba(0,0,0,0.09)'");
}
.sider-divider-bottom {
  padding: 12px 20px;
  border-top: 1px solid v-bind("isDark ? 'rgba(255,255,255,0.09)' : 'rgba(0,0,0,0.09)'");
}
</style>

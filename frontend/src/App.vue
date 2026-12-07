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
          <n-text depth="3" style="font-size: 12px">Policy RAG · 1207 version</n-text>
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
import { ref, onMounted, h, computed, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { darkTheme, NIcon, useOsTheme } from 'naive-ui'
import { HomeOutline, SettingsOutline, DocumentOutline, GitNetworkOutline, PeopleOutline, TimeOutline, HelpCircleOutline } from '@vicons/ionicons5'
import { getDatabase } from './api.js'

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

const activeKey = computed(() => route.path)

const icon = (comp) => () => h(NIcon, null, { default: () => h(comp) })

const currentDbId = ref(null)
const currentDbName = ref('')

watch(() => route.path, async (path) => {
  const dbPrefixes = ['/database/', '/workflow/', '/workforce/', '/history/']
  const isDbRoute = dbPrefixes.some(prefix => path.startsWith(prefix))
  if (isDbRoute) {
    const id = path.split('/')[2]
    if (id && id !== currentDbId.value) {
      currentDbId.value = id
      currentDbName.value = id
      try {
        const db = await getDatabase(id)
        currentDbName.value = db.name
      } catch {}
    }
  } else {
    currentDbId.value = null
    currentDbName.value = ''
  }
}, { immediate: true })

const menuOptions = computed(() => {
  const items = [
    { label: 'Databases', key: '/', icon: icon(HomeOutline) },
  ]
  if (currentDbId.value) {
    items.push({
      type: 'group',
      label: currentDbName.value || currentDbId.value,
      key: 'db-group',
      children: [
        { label: 'Manage', key: `/database/${currentDbId.value}`, icon: icon(DocumentOutline) },
        { label: 'Workflow', key: `/workflow/${currentDbId.value}`, icon: icon(GitNetworkOutline) },
        { label: 'Workforce', key: `/workforce/${currentDbId.value}`, icon: icon(PeopleOutline) },
        { label: 'History', key: `/history/${currentDbId.value}`, icon: icon(TimeOutline) },
      ],
    })
  }
  items.push({ label: 'How to Use', key: '/how-to-use', icon: icon(HelpCircleOutline) })
  items.push({ label: 'Settings', key: '/settings', icon: icon(SettingsOutline) })
  return items
})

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

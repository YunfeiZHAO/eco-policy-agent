<template>
  <n-config-provider :theme="darkTheme">
    <n-message-provider>
    <n-dialog-provider>
    <n-layout has-sider style="height: 100vh">
      <n-layout-sider
        bordered
        :width="220"
        :native-scrollbar="false"
        content-style="display: flex; flex-direction: column; height: 100%;"
      >
        <div style="padding: 20px 20px 16px; border-bottom: 1px solid rgba(255, 255, 255, 0.09)">
          <n-text strong style="font-size: 20px">📄 S2W</n-text>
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

        <div style="padding: 12px 20px; border-top: 1px solid rgba(255, 255, 255, 0.09)">
          <n-text
            :type="healthy ? 'success' : 'error'"
            style="font-size: 12px"
          >
            {{ healthy ? 'API Connected' : 'Disconnected' }}
          </n-text>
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
import { darkTheme, NIcon } from 'naive-ui'
import { HomeOutline, SettingsOutline } from '@vicons/ionicons5'

const router = useRouter()
const route = useRoute()
const healthy = ref(false)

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

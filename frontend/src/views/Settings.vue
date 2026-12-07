<template>
  <div>
    <n-text tag="h2" style="font-size: 22px; font-weight: 600; display: block; margin-bottom: 24px">Settings</n-text>

    <n-card title="API Keys" style="max-width: 560px">
      <n-text depth="3" style="font-size: 13px; display: block; margin-bottom: 20px">
        Keys are saved to the <n-code code=".env" /> file and persist across server restarts.
      </n-text>

      <n-alert v-if="loadError" type="error" style="margin-bottom: 16px">{{ loadError }}</n-alert>

      <n-form label-placement="left" label-width="140">
        <n-form-item label="Qwen API Key">
          <n-input v-model:value="keys.qwen_api_key" type="password"
            show-password-on="click" placeholder="API key for Qwen3.6 27B" />
          <n-text depth="3" style="font-size: 12px; margin-top: 4px; display: block" :type="current.qwen_api_key ? 'success' : 'warning'">
            {{ current.qwen_api_key ? '✓ ' + current.qwen_api_key : '✗ Not set' }}
          </n-text>
        </n-form-item>
        <n-form-item label="Qwen Base URL">
          <n-input v-model:value="qwenBaseUrl" placeholder="Enter the API provider endpoint URL" />
        </n-form-item>
        <n-form-item label="OpenAI API Key">
          <n-input
            v-model:value="keys.openai_api_key"
            type="password"
            show-password-on="click"
            placeholder="sk-..."
          />
          <n-text depth="3" style="font-size: 12px; margin-top: 4px; display: block" :type="current.openai_api_key ? 'success' : 'warning'">
            {{ current.openai_api_key ? '✓ ' + current.openai_api_key : '✗ Not set' }}
          </n-text>
        </n-form-item>

        <n-form-item label="Anthropic API Key">
          <n-input
            v-model:value="keys.anthropic_api_key"
            type="password"
            show-password-on="click"
            placeholder="sk-ant-..."
          />
          <n-text depth="3" style="font-size: 12px; margin-top: 4px; display: block" :type="current.anthropic_api_key ? 'success' : 'warning'">
            {{ current.anthropic_api_key ? '✓ ' + current.anthropic_api_key : '✗ Not set' }}
          </n-text>
        </n-form-item>

        <n-form-item label="Google (Gemini)">
          <n-input
            v-model:value="keys.google_api_key"
            type="password"
            show-password-on="click"
            placeholder="AI..."
          />
          <n-text depth="3" style="font-size: 12px; margin-top: 4px; display: block" :type="current.google_api_key ? 'success' : 'warning'">
            {{ current.google_api_key ? '✓ ' + current.google_api_key : '✗ Not set' }}
          </n-text>
        </n-form-item>

        <n-form-item label="Zhipu API Key">
          <n-input
            v-model:value="keys.zhipu_api_key"
            type="password"
            show-password-on="click"
            placeholder=""
          />
          <n-text depth="3" style="font-size: 12px; margin-top: 4px; display: block" :type="current.zhipu_api_key ? 'success' : 'warning'">
            {{ current.zhipu_api_key ? '✓ ' + current.zhipu_api_key : '✗ Not set' }}
          </n-text>
        </n-form-item>

        <n-form-item label="MiniMax API Key">
          <n-input
            v-model:value="keys.minimax_api_key"
            type="password"
            show-password-on="click"
            placeholder=""
          />
          <n-text depth="3" style="font-size: 12px; margin-top: 4px; display: block" :type="current.minimax_api_key ? 'success' : 'warning'">
            {{ current.minimax_api_key ? '✓ ' + current.minimax_api_key : '✗ Not set' }}
          </n-text>
        </n-form-item>

        <n-form-item label="DeepSeek API Key">
          <n-input
            v-model:value="keys.deepseek_api_key"
            type="password"
            show-password-on="click"
            placeholder="sk-..."
          />
          <n-text depth="3" style="font-size: 12px; margin-top: 4px; display: block" :type="current.deepseek_api_key ? 'success' : 'warning'">
            {{ current.deepseek_api_key ? '✓ ' + current.deepseek_api_key : '✗ Not set' }}
          </n-text>
        </n-form-item>
      </n-form>

      <n-alert v-if="saveError" type="error" style="margin-bottom: 16px">{{ saveError }}</n-alert>
      <n-alert v-if="saveOk" type="success" style="margin-bottom: 16px">Keys updated.</n-alert>

      <n-space justify="end" style="margin-top: 20px">
        <n-button type="primary" :loading="saving" @click="onSave">Save Keys</n-button>
      </n-space>
    </n-card>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { getApiKeys, setApiKeys } from '../api.js'

const keys = ref({
  qwen_api_key: '',
  openai_api_key: '',
  anthropic_api_key: '',
  google_api_key: '',
  zhipu_api_key: '',
  minimax_api_key: '',
  deepseek_api_key: '',
})

const current = ref({
  qwen_api_key: null,
  openai_api_key: null,
  anthropic_api_key: null,
  google_api_key: null,
  zhipu_api_key: null,
  minimax_api_key: null,
  deepseek_api_key: null,
})

const loadError = ref('')
const saveError = ref('')
const saveOk = ref(false)
const saving = ref(false)
const qwenBaseUrl = ref('https://dashscope-intl.aliyuncs.com/compatible-mode/v1')

async function load() {
  try {
    current.value = await getApiKeys()
    qwenBaseUrl.value = current.value.qwen_base_url || qwenBaseUrl.value
  } catch (e) {
    loadError.value = e.message
  }
}

async function onSave() {
  saving.value = true
  saveError.value = ''
  saveOk.value = false
  try {
    const payload = {}
    for (const [field, value] of Object.entries(keys.value)) {
      const trimmed = value.trim()
      if (trimmed) payload[field] = trimmed
    }
    payload.qwen_base_url = qwenBaseUrl.value.trim()
    await setApiKeys(payload)
    saveOk.value = true
    keys.value = { qwen_api_key: '', openai_api_key: '', anthropic_api_key: '', google_api_key: '', zhipu_api_key: '', minimax_api_key: '', deepseek_api_key: '' }
    await load()
  } catch (e) {
    saveError.value = e.message
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

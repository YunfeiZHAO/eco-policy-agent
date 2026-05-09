<template>
  <div>
    <h2>Settings</h2>

    <div class="card api-keys-card">
      <h3>API Keys</h3>
      <p class="hint">
        Keys are saved to the <code>.env</code> file and persist across server restarts.
      </p>

      <div v-if="loadError" class="error-msg">{{ loadError }}</div>

      <div class="key-field">
        <label>OpenAI API Key</label>
        <div class="key-row">
          <input
            :type="showKeys.openai ? 'text' : 'password'"
            v-model="keys.openai_api_key"
            placeholder="sk-..."
          />
          <button class="btn-ghost btn-sm" @click="showKeys.openai = !showKeys.openai">
            {{ showKeys.openai ? 'Hide' : 'Show' }}
          </button>
        </div>
        <div class="current-val" :class="{ 'key-set': current.openai_api_key }">
          {{ current.openai_api_key ? '✓ ' + current.openai_api_key : '✗ Not set' }}
        </div>
      </div>

      <div class="key-field">
        <label>Google (Gemini) API Key</label>
        <div class="key-row">
          <input
            :type="showKeys.google ? 'text' : 'password'"
            v-model="keys.google_api_key"
            placeholder="AI..."
          />
          <button class="btn-ghost btn-sm" @click="showKeys.google = !showKeys.google">
            {{ showKeys.google ? 'Hide' : 'Show' }}
          </button>
        </div>
        <div class="current-val" :class="{ 'key-set': current.google_api_key }">
          {{ current.google_api_key ? '✓ ' + current.google_api_key : '✗ Not set' }}
        </div>
      </div>

      <div class="key-field">
        <label>Zhipu API Key</label>
        <div class="key-row">
          <input
            :type="showKeys.zhipu ? 'text' : 'password'"
            v-model="keys.zhipu_api_key"
            placeholder=""
          />
          <button class="btn-ghost btn-sm" @click="showKeys.zhipu = !showKeys.zhipu">
            {{ showKeys.zhipu ? 'Hide' : 'Show' }}
          </button>
        </div>
        <div class="current-val" :class="{ 'key-set': current.zhipu_api_key }">
          {{ current.zhipu_api_key ? '✓ ' + current.zhipu_api_key : '✗ Not set' }}
        </div>
      </div>

      <div v-if="saveError" class="error-msg">{{ saveError }}</div>
      <div v-if="saveOk" class="success-msg">Keys updated.</div>

      <div class="form-actions">
        <button class="btn-primary" @click="onSave" :disabled="saving">
          <span v-if="saving" class="spinner"></span>
          {{ saving ? 'Saving…' : 'Save Keys' }}
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { getApiKeys, setApiKeys } from '../api.js'

const keys = ref({
  openai_api_key: '',
  google_api_key: '',
  zhipu_api_key: '',
})

const current = ref({
  openai_api_key: null,
  google_api_key: null,
  zhipu_api_key: null,
})

const showKeys = ref({ openai: false, google: false, zhipu: false })
const loadError = ref('')
const saveError = ref('')
const saveOk = ref(false)
const saving = ref(false)

async function load() {
  try {
    current.value = await getApiKeys()
  } catch (e) {
    loadError.value = e.message
  }
}

async function onSave() {
  saving.value = true
  saveError.value = ''
  saveOk.value = false
  try {
    // Only send non-empty keys
    const payload = {}
    if (keys.value.openai_api_key) payload.openai_api_key = keys.value.openai_api_key
    if (keys.value.google_api_key) payload.google_api_key = keys.value.google_api_key
    if (keys.value.zhipu_api_key) payload.zhipu_api_key = keys.value.zhipu_api_key
    await setApiKeys(payload)
    saveOk.value = true
    keys.value = { openai_api_key: '', google_api_key: '', zhipu_api_key: '' }
    await load()
  } catch (e) {
    saveError.value = e.message
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<style scoped>
h2 {
  margin-bottom: 24px;
}

.api-keys-card {
  max-width: 560px;
}

.api-keys-card h3 {
  margin-bottom: 4px;
}

.hint {
  font-size: 13px;
  color: var(--text-muted);
  margin-bottom: 20px;
}

.key-field {
  margin-bottom: 16px;
}

.key-field label {
  display: block;
  font-size: 13px;
  color: var(--text-muted);
  margin-bottom: 4px;
}

.key-row {
  display: flex;
  gap: 8px;
}

.key-row input {
  flex: 1;
}

.btn-sm {
  padding: 6px 10px;
  font-size: 12px;
}

.current-val {
  font-size: 12px;
  color: var(--text-muted);
  margin-top: 4px;
  font-family: monospace;
}

.current-val.key-set {
  color: var(--success);
}

.form-actions {
  margin-top: 20px;
}

.error-msg {
  background: rgba(239, 68, 68, 0.1);
  border: 1px solid var(--danger);
  color: var(--danger);
  padding: 10px 14px;
  border-radius: 6px;
  margin-bottom: 16px;
  font-size: 14px;
}

.success-msg {
  color: var(--success);
  margin-bottom: 12px;
  font-size: 14px;
}
</style>

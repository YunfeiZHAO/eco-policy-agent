<template>
  <div>
    <n-space align="center" style="margin-bottom: 24px">
      <n-button text @click="router.push('/')">← Databases</n-button>
      <n-text tag="h2" style="font-size: 22px; font-weight: 600">Workforce Big Task Mode</n-text>
      <n-tag type="info" size="small">Flexible Decomposition</n-tag>
    </n-space>

    <n-alert v-if="initError" type="error" style="margin-bottom: 16px">{{ initError }}</n-alert>

    <!-- Objective Input + Config -->
    <n-card size="small" style="margin-bottom: 16px">
      <n-input
        v-model:value="objective"
        type="textarea"
        :rows="2"
        placeholder="Describe a broad policy task for Workforce to decompose…"
        @keydown.ctrl.enter="onRun"
        @keydown.meta.enter="onRun"
      />
      <!-- Config Row -->
      <n-grid :cols="5" :x-gap="12" style="margin-top: 8px">
        <n-gi :span="2">
          <n-form-item label="Global Model" label-placement="left" size="small">
            <n-select
              v-model:value="globalModel"
              :options="modelOptions"
              size="small"
              clearable
              placeholder="Use API default"
              :disabled="running"
              :consistent-menu-width="false"
            />
          </n-form-item>
        </n-gi>
        <n-gi>
          <n-form-item label="Workers" label-placement="left" size="small">
            <n-input-number
              v-model:value="workerCount"
              :min="1"
              :max="3"
              size="small"
              style="width: 70px"
              :disabled="running"
            />
          </n-form-item>
        </n-gi>
        <n-gi>
          <n-form-item label="Method" label-placement="left" size="small">
            <n-select
              v-model:value="searchMethod"
              :options="methodOptions"
              size="small"
              :disabled="running"
            />
          </n-form-item>
        </n-gi>
        <n-gi style="display: flex; align-items: center; justify-content: flex-end; gap: 8px;">
          <n-button size="small" @click="onReset" :disabled="running">Reset</n-button>
          <n-button
            v-if="!running"
            type="primary"
            size="small"
            :disabled="!objective"
            @click="onRun"
          >
            ▶ Run Big Task
          </n-button>
          <n-button v-else type="error" size="small" @click="onCancel">
            ■ Stop
          </n-button>
        </n-gi>
      </n-grid>
    </n-card>

    <!-- Main content: workforce visualization + side panel -->
    <div class="workforce-layout">
      <!-- Left: Workforce Visualization -->
      <div class="workforce-area">
        <!-- Workforce Header -->
        <n-card size="small" class="workforce-header-card">
          <div style="display: flex; align-items: center; gap: 12px;">
            <span style="font-size: 28px;">🏗️</span>
            <div>
              <n-text strong style="font-size: 16px">Workforce Orchestrator</n-text>
              <n-text depth="3" style="display: block; font-size: 12px">
                CamelAI Workforce receives one objective and decomposes work across general-purpose workers
              </n-text>
            </div>
            <n-tag :type="statusTagType(pipelineStatus)" style="margin-left: auto">
              {{ statusLabel(pipelineStatus) }}
            </n-tag>
          </div>
        </n-card>

        <!-- Task Flow Arrow -->
        <div v-if="workers.length > 0" class="task-arrow">
          <div class="arrow-line" />
          <n-text depth="3" style="font-size: 11px">Task Distribution</n-text>
          <div class="arrow-line" />
        </div>

        <!-- Workers Grid -->
        <div class="workers-grid" v-if="workers.length > 0">
          <div
            v-for="worker in workers"
            :key="worker.id"
            :class="['worker-card', `worker-${worker.status}`]"
          >
            <div class="worker-header">
              <span class="worker-icon">{{ getWorkerIcon(worker.type) }}</span>
              <n-text strong style="font-size: 13px">{{ worker.type }}</n-text>
            </div>
            <n-text depth="3" style="font-size: 11px; display: block; margin-top: 4px">
              {{ worker.description }}
            </n-text>
            <div class="worker-footer">
              <n-tag :type="statusTagType(worker.status)" size="tiny" :bordered="false">
                {{ statusLabel(worker.status) }}
              </n-tag>
              <n-text v-if="worker.elapsed" depth="3" style="font-size: 10px">
                {{ worker.elapsed.toFixed(2) }}s
              </n-text>
            </div>
          </div>
        </div>

        <!-- Empty State -->
        <div v-else class="empty-state">
          <n-text depth="3" style="font-size: 14px">
            Run a big task to see Workforce orchestration
          </n-text>
        </div>

        <!-- Result Card -->
        <n-card v-if="result" size="small" style="margin-top: 16px" title="Workforce Result">
          <template #header-extra>
            <n-space :size="8">
              <n-tag v-if="result.success" type="success" size="small">Success</n-tag>
              <n-tag v-else type="error" size="small">Failed</n-tag>
              <n-text depth="3" style="font-size: 12px">{{ result.elapsed_seconds }}s</n-text>
            </n-space>
          </template>

          <n-text style="font-size: 14px; white-space: pre-wrap">
            {{ result.final_report || result.final_answer || 'No answer returned' }}
          </n-text>

          <n-collapse v-if="result.plan?.length || result.artifacts || result.workforce_output" style="margin-top: 12px">
            <n-collapse-item v-if="result.plan?.length" title="Plan">
              <ol class="plan-list">
                <li v-for="(step, i) in result.plan" :key="i">{{ step }}</li>
              </ol>
            </n-collapse-item>
            <n-collapse-item v-if="result.artifacts" title="Artifacts">
              <pre style="font-size: 11px; white-space: pre-wrap; overflow-x: auto">{{ JSON.stringify(result.artifacts, null, 2) }}</pre>
            </n-collapse-item>
            <n-collapse-item v-if="result.workforce_output" title="Raw Workforce Output">
              <pre style="font-size: 11px; white-space: pre-wrap; overflow-x: auto">{{ JSON.stringify(result.workforce_output, null, 2) }}</pre>
            </n-collapse-item>
          </n-collapse>
        </n-card>

        <!-- Error Display -->
        <n-alert v-if="result?.error" type="error" style="margin-top: 16px">
          {{ result.error }}
        </n-alert>
      </div>

      <!-- Right: Side Panel -->
      <div class="side-panel">
        <!-- Architecture Info -->
        <n-card title="Architecture" size="small">
          <n-space vertical :size="8">
            <div style="display: flex; align-items: center; gap: 8px;">
              <n-tag type="info" size="tiny">NEW</n-tag>
              <n-text style="font-size: 12px">Workforce Big Task Mode</n-text>
            </div>
            <n-text depth="3" style="font-size: 11px; display: block">
              Sends one broad objective plus retrieved context to CamelAI Workforce, then lets it decide task decomposition.
              Compare with the fixed ChatAgent Workflow page.
            </n-text>
          </n-space>
        </n-card>

        <!-- Execution Log -->
        <n-card title="Execution Log" size="small" style="margin-top: 12px">
          <div v-if="logs.length === 0" style="text-align: center; padding: 12px 0">
            <n-text depth="3" style="font-size: 12px">No activity yet</n-text>
          </div>
          <div v-else class="log-list">
            <div v-for="(log, i) in logs" :key="i" class="log-entry">
              <n-text depth="3" style="font-size: 11px; font-family: monospace; white-space: nowrap">
                {{ log.time }}
              </n-text>
              <n-text :type="log.type === 'error' ? 'error' : log.type === 'success' ? 'success' : undefined"
                style="font-size: 12px">
                {{ log.text }}
              </n-text>
            </div>
          </div>
        </n-card>

        <!-- Stats -->
        <n-card title="Stats" size="small" style="margin-top: 12px">
          <n-descriptions :column="1" label-placement="left" bordered size="small">
            <n-descriptions-item label="Status">
              <n-tag v-if="!hasRun" size="small" :bordered="false">Idle</n-tag>
              <n-tag v-else-if="running" type="info" size="small" :bordered="false">Running</n-tag>
              <n-tag v-else-if="result?.error" type="error" size="small" :bordered="false">Error</n-tag>
              <n-tag v-else type="success" size="small" :bordered="false">Complete</n-tag>
            </n-descriptions-item>
            <n-descriptions-item label="Workers">
              {{ workers.length }}
            </n-descriptions-item>
            <n-descriptions-item label="Total Time">
              {{ result?.elapsed_seconds ? `${result.elapsed_seconds}s` : '--' }}
            </n-descriptions-item>
          </n-descriptions>
        </n-card>

        <!-- Comparison Link -->
        <n-card size="small" style="margin-top: 12px">
          <n-space vertical :size="8">
            <n-text strong style="font-size: 12px">Compare Architectures</n-text>
            <n-button size="small" block @click="router.push(`/workflow/${props.id}`)">
              → View ChatAgent Workflow
            </n-button>
          </n-space>
        </n-card>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, computed, watch } from 'vue'
import { useRouter } from 'vue-router'
import { getFeatures, getModels, runWorkforce, getDatabase, updateDatabase } from '../api.js'

const router = useRouter()
const props = defineProps({ id: String })

// Objective
const objective = ref('')
const running = ref(false)
const hasRun = ref(false)
const result = ref(null)

// Init
const initError = ref('')

// Config
const searchMethod = ref('hybrid')
const globalModel = ref('')
const workerCount = ref(3)

const availableModels = ref([])
const modelOptions = ref([])

const methodOptions = [
  { label: 'Hybrid', value: 'hybrid' },
  { label: 'Vector', value: 'vector' },
  { label: 'Keyword', value: 'bm25' },
]

// Workers from result
const workers = ref([])

// Computed
const pipelineStatus = computed(() => {
  if (!hasRun.value) return 'pending'
  if (running.value) return 'running'
  if (result.value?.error) return 'error'
  if (result.value?.success) return 'done'
  return 'pending'
})

// Execution log
const logs = ref([])
const initLoading = ref(true)

// Init
onMounted(async () => {
  try {
    // Load models and database config in parallel
    const [m, dbInfo] = await Promise.all([
      getModels(),
      props.id ? getDatabase(props.id).catch(() => null) : Promise.resolve(null)
    ])
    const models = []
    for (const [provider, opts] of Object.entries(m.models || {})) {
      for (const [key, label] of Object.entries(opts)) {
        models.push({ key, label: `${label} (${provider})`, provider })
      }
    }
    availableModels.value = models
    modelOptions.value = models.map((m) => ({ label: m.label, value: m.key }))
    // Set default: per-db saved model > MiniMax > first model
    if (!globalModel.value) {
      const savedModel = dbInfo?.default_model
      const savedExists = savedModel && models.find(m => m.key === savedModel)
      if (savedExists) {
        globalModel.value = savedModel
      } else {
        const minimaxModel = models.find(m => m.key === 'MINIMAX_M2_7')
        globalModel.value = minimaxModel ? minimaxModel.key : (models.length > 0 ? models[0].key : '')
      }
    }
  } catch (e) {
    initError.value = `Failed to load models: ${e.message}`
  } finally {
    initLoading.value = false
  }
})

// Save model to database when changed
watch(globalModel, async (newModel) => {
  if (props.id && newModel) {
    try {
      await updateDatabase(props.id, { default_model: newModel })
    } catch (e) {
      console.warn('Failed to save default model:', e.message)
    }
  }
})

// Helpers
function statusTagType(status) {
  const map = { pending: 'default', running: 'info', done: 'success', error: 'error', skipped: 'warning' }
  return map[status] || 'default'
}

function statusLabel(status) {
  const map = { pending: 'Pending', running: 'Running', done: 'Done', error: 'Error', skipped: 'Skipped' }
  return map[status] || status
}

function getWorkerIcon(type) {
  const map = {
    relevance: '🎯',
    resolver: '🔗',
    judge: '⚖️',
    result: '📊',
    validation: '✅',
    analyst: '🧭',
    reviewer: '🔎',
    writer: '📝',
  }
  return map[type] || '🤖'
}

function addLog(text, type = 'info') {
  const now = new Date()
  const time = now.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
  logs.value.push({ time, text, type })
}

// Actions
function onReset() {
  result.value = null
  workers.value = []
  logs.value = []
  hasRun.value = false
}

function onCancel() {
  // Note: No real cancellation for workforce yet
  addLog('Cancellation not supported for Workforce', 'error')
}

async function onRun() {
  if (!objective.value || running.value) return
  running.value = true
  hasRun.value = true
  result.value = null
  workers.value = []
  logs.value = []
  addLog('Workforce started')

  try {
    const data = {
      objective: objective.value,
      query: objective.value,
      method: searchMethod.value,
      top_k: 5,
      hybrid_alpha: 0.5,
      score_threshold: 0.0,
      bypass_cache: false,
      use_reranking: null,
      use_query_expansion: null,
      global_model: globalModel.value || null,
      stage_models: {},
      num_judges: workerCount.value,
      judge_models: [],
    }

    addLog('Submitting task to Workforce...')
    const res = await runWorkforce(props.id, data)
    result.value = res

    // Update workers from result
    if (res.workers) {
      workers.value = res.workers
    }

    addLog(`Workforce complete (${res.elapsed_seconds}s)`, res.success ? 'success' : 'error')

  } catch (e) {
    addLog(`Workforce failed: ${e.message}`, 'error')
    result.value = { success: false, error: e.message }
  } finally {
    running.value = false
  }
}
</script>

<style scoped>
.workforce-layout {
  display: flex;
  gap: 16px;
  align-items: flex-start;
}

.workforce-area {
  flex: 1;
  min-width: 0;
}

.side-panel {
  width: 280px;
  flex-shrink: 0;
  position: sticky;
  top: 0;
}

/* Workforce header */
.workforce-header-card {
  margin-bottom: 16px;
}

/* Task arrow */
.task-arrow {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 0;
  color: var(--n-text-color-3);
}

.arrow-line {
  flex: 1;
  height: 2px;
  background: linear-gradient(90deg, transparent, var(--n-text-color-3), transparent);
}

/* Workers grid */
.workers-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 12px;
}

.worker-card {
  padding: 12px;
  border: 1px solid var(--n-border-color);
  border-radius: 8px;
  transition: all 0.3s;
}

.worker-pending {
  opacity: 0.6;
  border-style: dashed;
}

.worker-running {
  border-color: var(--n-color-primary) !important;
  box-shadow: 0 0 0 1px var(--n-color-primary);
}

.worker-done {
  border-color: var(--n-color-success) !important;
}

.worker-error {
  border-color: var(--n-color-error) !important;
}

.worker-header {
  display: flex;
  align-items: center;
  gap: 8px;
}

.worker-icon {
  font-size: 18px;
}

.worker-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-top: 8px;
}

/* Empty state */
.empty-state {
  padding: 48px;
  text-align: center;
  border: 2px dashed var(--n-border-color);
  border-radius: 8px;
  margin-top: 16px;
}

/* Execution log */
.log-list {
  max-height: 200px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.log-entry {
  display: flex;
  gap: 8px;
  align-items: baseline;
}
</style>

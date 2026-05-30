<template>
  <div>
    <n-text tag="h2" style="font-size: 22px; font-weight: 600; margin-bottom: 24px; display: block">History</n-text>

    <n-alert v-if="loadError" type="error" style="margin-bottom: 16px">{{ loadError }}</n-alert>

    <!-- Filters + Export/Import toolbar -->
    <n-card size="small" style="margin-bottom: 16px">
      <n-space align="center" size="small" wrap>
        <n-checkbox v-model:checked="allSelected" :indeterminate="someSelected" @update:checked="toggleSelectAll" />
        <n-input
          v-model:value="search"
          placeholder="Search queries…"
          clearable
          style="width: 220px"
          size="small"
        />
        <n-select
          v-model:value="filterSource"
          :options="sourceOptions"
          clearable
          placeholder="Source"
          size="small"
          style="width: 130px"
        />
        <n-select
          v-model:value="filterRating"
          :options="ratingOptions"
          clearable
          placeholder="Rating"
          size="small"
          style="width: 120px"
        />
        <n-text depth="3" style="font-size: 12px">{{ filtered.length }} records</n-text>

        <div style="margin-left: auto; display: flex; gap: 8px; align-items: center">
          <n-text v-if="selectedIds.size > 0" depth="3" style="font-size: 12px">
            {{ selectedIds.size }} selected
          </n-text>
          <n-button
            size="small"
            :disabled="selectedIds.size === 0"
            @click="onExport"
          >
            ↓ Export JSON
          </n-button>
          <n-button size="small" @click="triggerImport">
            ↑ Import JSON
          </n-button>
          <input ref="importFileInput" type="file" accept=".json" style="display: none" @change="onImportFile" />
        </div>
      </n-space>
    </n-card>

    <n-alert v-if="importResult" :type="importResult.type" closable style="margin-bottom: 16px" @close="importResult = null">
      {{ importResult.message }}
    </n-alert>

    <!-- Loading -->
    <div v-if="loading" style="display: flex; justify-content: center; padding: 40px">
      <n-spin size="medium" />
    </div>

    <!-- Empty -->
    <n-empty
      v-else-if="filtered.length === 0"
      description="No history yet. Run a workflow or ask a question to get started."
      style="margin-top: 40px"
    />

    <!-- Record list -->
    <n-space v-else vertical :size="8">
      <n-card
        v-for="record in filtered"
        :key="record.query_id"
        size="small"
        hoverable
        class="history-card"
      >
        <!-- Card header row -->
        <n-space justify="space-between" align="flex-start">
          <n-space align="center" size="small" style="flex: 1; min-width: 0">
            <n-checkbox
              :checked="selectedIds.has(record.query_id)"
              @update:checked="(v) => toggleSelect(record.query_id, v)"
              @click.stop
            />
            <div style="flex: 1; min-width: 0" @click="toggleExpand(record.query_id)">
              <n-space align="center" size="small" style="margin-bottom: 4px">
                <n-tag :type="sourceType(record.source)" size="small">
                  {{ record.source || 'unknown' }}
                </n-tag>
                <n-text depth="3" style="font-size: 11px">{{ formatTime(record.timestamp) }}</n-text>
                <span v-if="record.feedback_rating" class="star-display">
                  <span v-for="s in 5" :key="s" class="star" :class="{ active: s <= record.feedback_rating }">★</span>
                </span>
                <n-tag v-else size="small" type="default" style="font-size: 10px">unrated</n-tag>
                <n-tag v-if="record.workflow_name" size="small" type="info" :bordered="false" style="font-size: 10px">
                  {{ record.workflow_name }}
                </n-tag>
              </n-space>
              <n-text style="font-size: 13px; font-weight: 500">{{ record.query }}</n-text>
              <n-text
                v-if="record.llm_response && expanded !== record.query_id"
                depth="3"
                style="display: block; font-size: 12px; margin-top: 2px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis"
              >
                {{ record.llm_response }}
              </n-text>
            </div>
          </n-space>
          <n-button text size="small" style="flex-shrink: 0" @click="toggleExpand(record.query_id)">
            {{ expanded === record.query_id ? '▲' : '▼' }}
          </n-button>
        </n-space>

        <!-- Expanded detail -->
        <div v-if="expanded === record.query_id" class="expanded-section" @click.stop>
          <n-divider style="margin: 10px 0" />

          <!-- Workflow pipeline stages (only for workflow records with workflow_output) -->
          <template v-if="record.source === 'workflow' && record.workflow_output">
            <n-text depth="3" style="font-size: 11px; display: block; margin-bottom: 10px; font-weight: 600; letter-spacing: 0.5px; text-transform: uppercase">
              Pipeline Stages
            </n-text>

            <div class="pipeline-replay">
              <!-- Decompose stage -->
              <template v-if="record.workflow_output.stages?.decompose || record.workflow_output.decompose">
                <div class="replay-stage">
                  <div class="replay-stage-header">
                    <span class="stage-icon">🧩</span>
                    <n-text strong style="font-size: 13px">Decompose Agent</n-text>
                    <n-tag type="success" size="small" :bordered="false" style="margin-left: auto">Done</n-tag>
                  </div>
                  <div v-if="getDecomposeOutput(record.workflow_output)" class="replay-stage-body">
                    <n-descriptions :column="1" size="small" label-placement="left" style="margin-bottom: 6px">
                      <n-descriptions-item v-if="getDecomposeOutput(record.workflow_output).question" label="Question">{{ getDecomposeOutput(record.workflow_output).question }}</n-descriptions-item>
                      <n-descriptions-item v-if="getDecomposeOutput(record.workflow_output).explanation" label="Explanation">{{ getDecomposeOutput(record.workflow_output).explanation }}</n-descriptions-item>
                    </n-descriptions>
                    <div v-if="getDecomposeOutput(record.workflow_output).coding_scheme?.length" style="display: flex; flex-wrap: wrap; gap: 4px">
                      <n-tag v-for="(opt, i) in getDecomposeOutput(record.workflow_output).coding_scheme" :key="i" size="tiny" :bordered="false">
                        {{ opt.code }}: {{ opt.label }}
                      </n-tag>
                    </div>
                  </div>
                </div>
                <div class="stage-connector" />
              </template>

              <!-- Retriever stage -->
              <template v-if="record.workflow_output.stages?.retriever">
                <div class="replay-stage">
                  <div class="replay-stage-header">
                    <span class="stage-icon">🔍</span>
                    <n-text strong style="font-size: 13px">Retriever</n-text>
                    <n-text v-if="record.workflow_output.stages.retriever.output?.num_results != null" depth="3" style="font-size: 12px; margin-left: 8px">
                      {{ record.workflow_output.stages.retriever.output.num_results }} results
                    </n-text>
                    <n-tag v-if="record.workflow_output.stages.retriever.output?.method" size="tiny" :bordered="false" style="margin-left: 6px">
                      {{ record.workflow_output.stages.retriever.output.method }}
                    </n-tag>
                    <n-tag type="success" size="small" :bordered="false" style="margin-left: auto">Done</n-tag>
                  </div>
                  <div v-if="record.workflow_output.stages.retriever.output?.results?.length" class="replay-stage-body">
                    <n-space vertical :size="6">
                      <n-card
                        v-for="(r, j) in record.workflow_output.stages.retriever.output.results"
                        :key="j"
                        size="small"
                        embedded
                      >
                        <div style="display: flex; align-items: center; gap: 6px; margin-bottom: 4px; font-size: 12px">
                          <n-text strong type="primary">#{{ j + 1 }}</n-text>
                          <n-text depth="3" style="flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap">
                            {{ r.source || r.metadata?.source || 'Unknown' }}
                          </n-text>
                          <n-text v-if="r.combined_score != null" depth="3" style="flex-shrink: 0">{{ r.combined_score.toFixed(3) }}</n-text>
                          <n-text v-else-if="r.score != null" depth="3" style="flex-shrink: 0">{{ r.score.toFixed(3) }}</n-text>
                        </div>
                        <n-text style="font-size: 12px; line-height: 1.5; white-space: pre-wrap">{{ r.content }}</n-text>
                      </n-card>
                    </n-space>
                  </div>
                </div>
                <div class="stage-connector" />
              </template>

              <!-- Relevance stage -->
              <template v-if="record.workflow_output.stages?.relevance">
                <div class="replay-stage">
                  <div class="replay-stage-header">
                    <span class="stage-icon">🎯</span>
                    <n-text strong style="font-size: 13px">Relevance Agent</n-text>
                    <template v-if="record.workflow_output.stages.relevance.output">
                      <n-tag
                        :type="record.workflow_output.stages.relevance.output.overall_sufficient ? 'success' : 'warning'"
                        size="small" :bordered="false" style="margin-left: 8px"
                      >
                        {{ record.workflow_output.stages.relevance.output.overall_sufficient ? 'Evidence Found' : 'No Evidence' }}
                      </n-tag>
                      <n-text depth="3" style="font-size: 11px; margin-left: 6px">
                        {{ record.workflow_output.stages.relevance.output.passed_chunks_count ?? 0 }}
                        /
                        {{ record.workflow_output.stages.relevance.output.total_chunks_count ?? record.workflow_output.stages.relevance.output.chunks?.length ?? 0 }}
                        passed
                      </n-text>
                    </template>
                    <n-tag type="success" size="small" :bordered="false" style="margin-left: auto">Done</n-tag>
                  </div>
                  <!-- Per-chunk score summary -->
                  <div v-if="record.workflow_output.stages.relevance.output?.chunks?.length" class="replay-stage-body">
                    <n-space :size="4" style="flex-wrap: wrap">
                      <n-tag
                        v-for="c in record.workflow_output.stages.relevance.output.chunks"
                        :key="c.index"
                        size="small"
                        :type="c.score >= 4 ? 'success' : c.score >= 3 ? 'warning' : 'error'"
                        :bordered="false"
                      >
                        #{{ c.index }} · {{ c.score }}/5
                      </n-tag>
                    </n-space>
                  </div>
                </div>
                <div class="stage-connector" />
              </template>

              <!-- Resolver stage -->
              <template v-if="record.workflow_output.stages?.resolver">
                <div class="replay-stage">
                  <div class="replay-stage-header">
                    <span class="stage-icon">🔗</span>
                    <n-text strong style="font-size: 13px">Scope & Context Resolver</n-text>
                    <n-tag type="success" size="small" :bordered="false" style="margin-left: auto">Done</n-tag>
                  </div>
                </div>
                <div class="stage-connector" />
              </template>

              <!-- Judges stage -->
              <template v-if="record.workflow_output.stages?.judges">
                <div class="replay-stage">
                  <div class="replay-stage-header">
                    <span class="stage-icon">⚖️</span>
                    <n-text strong style="font-size: 13px">Judge Agents</n-text>
                    <n-text v-if="record.workflow_output.stages.judges.output?.judges?.length" depth="3" style="font-size: 12px; margin-left: 8px">
                      ×{{ record.workflow_output.stages.judges.output.judges.length }}
                    </n-text>
                    <n-tag type="success" size="small" :bordered="false" style="margin-left: auto">Done</n-tag>
                  </div>
                  <div v-if="record.workflow_output.stages.judges.output?.judges?.length" class="replay-stage-body">
                    <n-space vertical :size="6">
                      <n-card
                        v-for="(j, ji) in record.workflow_output.stages.judges.output.judges"
                        :key="ji"
                        size="small"
                        embedded
                      >
                        <div style="display: flex; align-items: center; gap: 6px; margin-bottom: 4px; flex-wrap: wrap">
                          <n-tag size="small" :bordered="false">Judge Agent {{ ji + 1 }}</n-tag>
                          <n-text v-if="j.score != null" strong>{{ (j.score * 100).toFixed(0) }}%</n-text>
                          <n-tag v-if="j.assigned_code != null" size="small" type="info" :bordered="false">
                            Code: {{ j.assigned_code }}
                          </n-tag>
                        </div>
                        <n-text v-if="getJudgeBody(j)" style="font-size: 12px; line-height: 1.4; white-space: pre-wrap">{{ getJudgeBody(j) }}</n-text>
                      </n-card>
                    </n-space>
                  </div>
                </div>
                <div class="stage-connector" />
              </template>

              <!-- Result stage -->
              <template v-if="record.workflow_output.stages?.result">
                <div class="replay-stage">
                  <div class="replay-stage-header">
                    <span class="stage-icon">📊</span>
                    <n-text strong style="font-size: 13px">Result Agent</n-text>
                    <n-tag v-if="record.workflow_output.assigned_code != null" size="small" type="info" style="margin-left: 8px">
                      {{ record.workflow_output.assigned_code }}
                    </n-tag>
                    <n-tag type="success" size="small" :bordered="false" style="margin-left: auto">Done</n-tag>
                  </div>
                  <div v-if="record.workflow_output.stages.result.output" class="replay-stage-body">
                    <!-- Coding decision -->
                    <div v-if="getDecomposeOutput(record.workflow_output)?.coding_scheme?.length" style="margin-bottom: 10px">
                      <div style="display: flex; flex-direction: column; gap: 3px">
                        <div
                          v-for="opt in getDecomposeOutput(record.workflow_output).coding_scheme"
                          :key="opt.code"
                          style="display: flex; align-items: center; gap: 8px; padding: 4px 8px; border-radius: 5px"
                          :style="opt.code === record.workflow_output.stages.result.output.assigned_code
                            ? { background: 'rgba(24,160,88,0.08)', border: '1px solid rgba(24,160,88,0.35)' }
                            : { border: '1px solid transparent' }"
                        >
                          <span style="font-size: 16px; width: 18px; text-align: center; flex-shrink: 0"
                            :style="opt.code === record.workflow_output.stages.result.output.assigned_code ? { color: '#18a058' } : { color: '#bbb' }">
                            {{ opt.code === record.workflow_output.stages.result.output.assigned_code ? '☑' : '☐' }}
                          </span>
                          <n-text
                            :strong="opt.code === record.workflow_output.stages.result.output.assigned_code"
                            :depth="opt.code === record.workflow_output.stages.result.output.assigned_code ? 1 : 3"
                            style="font-size: 13px"
                          >
                            <span style="font-family: monospace; margin-right: 4px">{{ opt.code }}</span>{{ opt.label }}
                          </n-text>
                        </div>
                      </div>
                    </div>
                    <div v-if="record.workflow_output.stages.result.output.code_explanation" style="margin-bottom: 8px">
                      <n-text depth="3" style="font-size: 11px; display: block; margin-bottom: 3px">Explanation</n-text>
                      <n-text style="font-size: 12px; line-height: 1.5; white-space: pre-wrap">{{ record.workflow_output.stages.result.output.code_explanation }}</n-text>
                    </div>
                    <div v-if="record.workflow_output.stages.result.output.answer">
                      <n-text depth="3" style="font-size: 11px; display: block; margin-bottom: 3px">Analysis</n-text>
                      <n-text style="font-size: 13px; white-space: pre-wrap; line-height: 1.5">{{ record.workflow_output.stages.result.output.answer }}</n-text>
                    </div>
                  </div>
                </div>
                <div class="stage-connector" />
              </template>

              <!-- Validation stage -->
              <div class="replay-stage">
                <div class="replay-stage-header">
                  <span class="stage-icon">✅</span>
                  <n-text strong style="font-size: 13px">Validation</n-text>
                  <template v-if="record.validation_rating">
                    <n-text style="font-size: 15px; color: #f0a020; margin-left: 8px">
                      {{ '★'.repeat(record.validation_rating) }}{{ '☆'.repeat(5 - record.validation_rating) }}
                    </n-text>
                    <n-tag type="success" size="small" :bordered="false" style="margin-left: auto">Reviewed</n-tag>
                  </template>
                  <n-tag v-else size="small" :bordered="false" style="margin-left: auto">Pending</n-tag>
                </div>
                <div v-if="record.validation_comment" class="replay-stage-body">
                  <n-text style="font-size: 12px; font-style: italic">{{ record.validation_comment }}</n-text>
                </div>
              </div>
            </div>

            <n-divider style="margin: 14px 0 10px" />
          </template>

          <!-- Final answer (all record types) -->
          <div v-if="record.llm_response" style="margin-bottom: 12px">
            <n-text depth="3" style="font-size: 11px; display: block; margin-bottom: 4px">Answer</n-text>
            <!-- eslint-disable-next-line vue/no-v-html -->
            <div v-html="renderMarkdown(record.llm_response)" class="answer-text" />
          </div>

          <!-- Feedback comment -->
          <div v-if="record.feedback_comment" style="margin-bottom: 12px">
            <n-text depth="3" style="font-size: 11px; display: block; margin-bottom: 4px">Your comment</n-text>
            <n-text style="font-size: 13px; font-style: italic">{{ record.feedback_comment }}</n-text>
          </div>

          <!-- Re-rate -->
          <div>
            <n-text depth="3" style="font-size: 11px; display: block; margin-bottom: 4px">
              {{ record.feedback_rating ? 'Update rating' : 'Rate this answer' }}
            </n-text>
            <FeedbackWidget
              :key="record.query_id"
              :db-id="id"
              :query-id="record.query_id"
              :existing-rating="record.feedback_rating || 0"
              @rated="onRated(record, $event)"
            />
          </div>
        </div>
      </n-card>
    </n-space>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { marked } from 'marked'
import { getHistory, importHistory } from '../api.js'
import FeedbackWidget from '../components/FeedbackWidget.vue'

const props = defineProps({ id: String })

const records = ref([])
const loading = ref(true)
const loadError = ref('')
const expanded = ref(null)
const search = ref('')
const filterSource = ref(null)
const filterRating = ref(null)
const selectedIds = ref(new Set())
const importFileInput = ref(null)
const importResult = ref(null)

const sourceOptions = [
  { label: 'Workflow', value: 'workflow' },
  { label: 'Ask', value: 'ask' },
  { label: 'Workforce', value: 'workforce' },
]

const ratingOptions = [
  { label: 'Unrated', value: 'unrated' },
  { label: '⭐ 1', value: 1 },
  { label: '⭐⭐ 2', value: 2 },
  { label: '⭐⭐⭐ 3', value: 3 },
  { label: '⭐⭐⭐⭐ 4', value: 4 },
  { label: '⭐⭐⭐⭐⭐ 5', value: 5 },
]

const filtered = computed(() => {
  let list = [...records.value].reverse()

  if (search.value) {
    const q = search.value.toLowerCase()
    list = list.filter(
      (r) =>
        r.query.toLowerCase().includes(q) ||
        (r.llm_response || '').toLowerCase().includes(q),
    )
  }

  if (filterSource.value) {
    list = list.filter((r) => r.source === filterSource.value)
  }

  if (filterRating.value !== null) {
    if (filterRating.value === 'unrated') {
      list = list.filter((r) => !r.feedback_rating)
    } else {
      list = list.filter((r) => r.feedback_rating === filterRating.value)
    }
  }

  return list
})

const allSelected = computed(() =>
  filtered.value.length > 0 && filtered.value.every((r) => selectedIds.value.has(r.query_id)),
)

const someSelected = computed(
  () => !allSelected.value && filtered.value.some((r) => selectedIds.value.has(r.query_id)),
)

onMounted(async () => {
  try {
    records.value = await getHistory(props.id)
  } catch (e) {
    loadError.value = e.message
  } finally {
    loading.value = false
  }
})

function toggleExpand(id) {
  expanded.value = expanded.value === id ? null : id
}

function toggleSelect(id, checked) {
  const next = new Set(selectedIds.value)
  if (checked) {
    next.add(id)
  } else {
    next.delete(id)
  }
  selectedIds.value = next
}

function toggleSelectAll(checked) {
  const next = new Set(selectedIds.value)
  for (const r of filtered.value) {
    if (checked) {
      next.add(r.query_id)
    } else {
      next.delete(r.query_id)
    }
  }
  selectedIds.value = next
}

function onExport() {
  const toExport = records.value.filter((r) => selectedIds.value.has(r.query_id))
  const blob = new Blob([JSON.stringify(toExport, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `pipeline_export_${new Date().toISOString().slice(0, 10)}.json`
  a.click()
  URL.revokeObjectURL(url)
}

function triggerImport() {
  importFileInput.value?.click()
}

async function onImportFile(event) {
  const file = event.target.files?.[0]
  if (!file) return
  event.target.value = ''
  try {
    const text = await file.text()
    const parsed = JSON.parse(text)
    const items = Array.isArray(parsed) ? parsed : [parsed]
    const result = await importHistory(props.id, items)
    importResult.value = {
      type: 'success',
      message: `Import complete: ${result.added} added, ${result.skipped} skipped (duplicates).`,
    }
    // Refresh
    records.value = await getHistory(props.id)
  } catch (e) {
    importResult.value = { type: 'error', message: `Import failed: ${e.message}` }
  }
}

function renderMarkdown(text) {
  return marked.parse(text || '')
}

function formatTime(ts) {
  if (!ts) return ''
  try {
    return new Date(ts).toLocaleString()
  } catch {
    return ts
  }
}

function sourceType(source) {
  if (source === 'workflow') return 'info'
  if (source === 'ask') return 'success'
  if (source === 'workforce') return 'warning'
  return 'default'
}

function onRated(record, rating) {
  record.feedback_rating = rating
}

function getDecomposeOutput(workflowOutput) {
  return (
    workflowOutput?.stages?.decompose?.output ||
    workflowOutput?.decompose ||
    null
  )
}

const JUDGE_META_KEYS = new Set(['judge_type', 'model', 'index', 'score'])

function getJudgeBody(result) {
  if (!result || typeof result !== 'object') return ''
  const textKeys = ['feedback', 'evaluation', 'analysis', 'summary', 'detailed_feedback', 'review', 'rationale', 'reasoning', 'legal_interpretation', 'concerns', 'synthesis_reasoning']
  for (const key of textKeys) {
    const val = result[key]
    if (typeof val === 'string' && val.trim()) return val.trim()
  }
  const parts = []
  for (const [key, val] of Object.entries(result)) {
    if (JUDGE_META_KEYS.has(key) || key === 'issues') continue
    if (typeof val === 'string' && val.trim()) {
      parts.push(val.trim())
    } else if (val != null && typeof val !== 'object') {
      parts.push(`${key}: ${val}`)
    }
  }
  return parts.slice(0, 3).join('\n\n')
}
</script>

<style scoped>
.history-card {
  transition: box-shadow 0.15s;
}

.expanded-section {
  cursor: default;
}

.answer-text {
  font-size: 13px;
  line-height: 1.6;
  white-space: pre-wrap;
}

.star-display {
  display: inline-flex;
  gap: 1px;
}

.star {
  font-size: 14px;
  color: #d9d9d9;
  line-height: 1;
}

.star.active {
  color: #f0a020;
}

/* Pipeline replay */
.pipeline-replay {
  display: flex;
  flex-direction: column;
}

.replay-stage {
  border: 1px solid var(--n-border-color);
  border-radius: 8px;
  overflow: hidden;
}

.replay-stage-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  background: var(--n-color-embedded);
  flex-wrap: wrap;
}

.stage-icon {
  font-size: 16px;
  flex-shrink: 0;
}

.replay-stage-body {
  padding: 10px 12px;
  border-top: 1px solid var(--n-border-color);
}

.stage-connector {
  width: 2px;
  height: 14px;
  background: var(--n-border-color);
  margin: 0 auto;
}
</style>

<template>
  <div>
    <n-space align="center" style="margin-bottom: 24px">
      <n-button text @click="router.push('/')">← Databases</n-button>
      <n-text tag="h2" style="font-size: 22px; font-weight: 600">Workflow</n-text>
    </n-space>

    <n-alert v-if="initError" type="error" style="margin-bottom: 16px">{{ initError }}</n-alert>

    <!-- Query Input + Global Model Config -->
    <n-card size="small" style="margin-bottom: 16px">
      <!-- Lead Agent Toggle -->
      <n-checkbox v-model:checked="leadEnabled" style="margin-bottom: 8px" :disabled="running">
        Enable Lead Agent (decompose policy text into Question, Explanation, Output Format)
      </n-checkbox>
      <!-- Policy Text Input (shown when Lead Agent is enabled) -->
      <n-input
        v-if="leadEnabled"
        v-model:value="policyText"
        type="textarea"
        :rows="4"
        placeholder="Paste the full policy question text here (e.g., '1.1.3. [ec_tech_neutrality] Does the agreement include a principle of technological neutrality...')"
        style="margin-bottom: 8px"
        @keydown.ctrl.enter="onRun"
        @keydown.meta.enter="onRun"
      />
      <!-- Simple Query Input (shown when Lead Agent is disabled) -->
      <n-input
        v-else
        v-model:value="query"
        type="textarea"
        :rows="2"
        placeholder="Enter your policy question…"
        @keydown.ctrl.enter="onRun"
        @keydown.meta.enter="onRun"
      />
      <!-- Global Model Selector -->
      <n-grid :cols="3" :x-gap="12" style="margin-top: 8px">
        <n-gi>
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
          <n-form-item label="Judges" label-placement="left" size="small">
            <n-input-number
              v-model:value="numJudges"
              :min="1"
              :max="5"
              size="small"
              style="width: 100%"
              :disabled="running"
            />
          </n-form-item>
        </n-gi>
        <n-gi style="display: flex; align-items: center; justify-content: flex-end; gap: 8px;">
          <n-text depth="3" style="font-size: 12px; white-space: nowrap">Refresh</n-text>
          <n-input-number
            v-model:value="pollInterval"
            :min="1"
            :max="5"
            :step="0.5"
            size="small"
            style="width: 80px"
            :show-button="false"
            :disabled="running"
          >
            <template #suffix>s</template>
          </n-input-number>
          <n-button size="small" @click="onReset" :disabled="running">Reset</n-button>
          <n-button
            v-if="!running"
            type="primary"
            size="small"
            :disabled="leadEnabled ? !policyText : !query"
            @click="onRun"
          >
            ▶ Run Pipeline
          </n-button>
          <n-button v-else type="error" size="small" @click="onCancel">
            ■ Stop
          </n-button>
        </n-gi>
      </n-grid>
    </n-card>

    <!-- Main content: pipeline + side panel -->
    <div class="workflow-layout">
      <!-- Left: Pipeline Steps -->
      <div class="pipeline-area">
        <div v-for="(step, i) in steps" :key="step.id" class="pipeline-step">
          <!-- Connector line (between steps) -->
          <div v-if="i > 0" class="pipeline-connector">
            <div class="connector-line" />
          </div>

          <!-- Agent Card -->
          <n-card
            size="small"
            :class="['agent-card', `agent-${step.status}`]"
          >
            <!-- Header row -->
            <div class="agent-header" @click="step.expanded = !step.expanded">
              <div class="agent-header-left">
                <span class="agent-icon">{{ step.icon }}</span>
                <div>
                  <n-text strong style="font-size: 14px">{{ step.name }}</n-text>
                  <n-text depth="3" style="display: block; font-size: 12px; margin-top: 2px">
                    {{ step.description }}
                  </n-text>
                </div>
              </div>
              <div class="agent-header-right">
                <!-- Progress for running -->
                <template v-if="step.status === 'running'">
                  <n-spin v-if="!step.progress" size="small" />
                  <n-progress
                    v-else
                    type="circle"
                    :percentage="step.progress"
                    :show-indicator="false"
                    :stroke-width="3"
                    :width="24"
                    style="margin-right: 4px"
                  />
                </template>
                <!-- Status badge -->
                <n-tag
                  :type="statusTagType(step.status)"
                  size="small"
                  :bordered="false"
                >
                  {{ statusLabel(step.status) }}
                </n-tag>
                <!-- Timing -->
                <n-text depth="3" style="font-size: 11px; min-width: 40px; text-align: right">
                  {{ step.elapsed != null ? `${step.elapsed}s` : '--' }}
                </n-text>
                <!-- Expand toggle -->
                <n-text depth="3" style="font-size: 14px; width: 16px; text-align: center">
                  {{ step.expanded ? '▾' : '▸' }}
                </n-text>
              </div>
            </div>

            <!-- Expanded content -->
            <div v-if="step.expanded" class="agent-body">
              <!-- Config section (Retriever) -->
              <template v-if="step.id === 'retriever'">
                <n-divider title-placement="left" style="margin: 12px 0 8px; font-size: 12px">
                  Configuration
                </n-divider>
                <n-grid :cols="3" :x-gap="12" :y-gap="8">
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
                  <n-gi>
                    <n-form-item label="Top K" label-placement="left" size="small">
                      <n-input-number
                        v-model:value="topK"
                        :min="1"
                        :max="20"
                        size="small"
                        style="width: 100%"
                        :disabled="running"
                      />
                    </n-form-item>
                  </n-gi>
                  <n-gi>
                    <n-form-item label="Model Override" label-placement="left" size="small">
                      <n-select
                        v-model:value="stageModels.retriever"
                        :options="modelOptions"
                        size="small"
                        clearable
                        placeholder="Use global"
                        :disabled="running"
                      />
                    </n-form-item>
                  </n-gi>
                </n-grid>
                <n-collapse style="margin-top: 4px">
                  <n-collapse-item title="Advanced Options">
                    <n-grid :cols="2" :x-gap="12" :y-gap="8">
                      <n-gi v-if="searchMethod === 'hybrid'">
                        <n-text depth="3" style="font-size: 12px; display: block; margin-bottom: 4px; white-space: nowrap">
                          Alpha: Vector {{ (hybridAlpha * 100).toFixed(0) }}% / BM25 {{ ((1 - hybridAlpha) * 100).toFixed(0) }}%
                        </n-text>
                        <n-slider v-model:value="hybridAlpha" :min="0" :max="1" :step="0.1" />
                      </n-gi>
                      <n-gi>
                        <n-text depth="3" style="font-size: 12px; display: block; margin-bottom: 4px; white-space: nowrap">
                          Score Threshold: {{ scoreThreshold.toFixed(2) }}
                        </n-text>
                        <n-slider v-model:value="scoreThreshold" :min="0" :max="1" :step="0.05" />
                      </n-gi>
                      <n-gi>
                        <n-space vertical size="small">
                          <n-checkbox v-model:checked="bypassCache" :disabled="running">Bypass cache</n-checkbox>
                          <template v-if="features.enhanced">
                            <n-checkbox v-model:checked="useReranking" :disabled="running">Reranking</n-checkbox>
                            <n-checkbox v-model:checked="useExpansion" :disabled="running">Query Expansion</n-checkbox>
                          </template>
                        </n-space>
                      </n-gi>
                    </n-grid>
                  </n-collapse-item>
                </n-collapse>
              </template>

              <!-- Config section (non-retriever stages) -->
              <template v-if="step.id !== 'retriever' && step.id !== 'judges'">
                <n-divider title-placement="left" style="margin: 12px 0 8px; font-size: 12px">
                  Configuration
                </n-divider>
                <n-form-item label="Model Override" label-placement="left" size="small">
                  <n-select
                    v-model:value="stageModels[step.id]"
                    :options="modelOptions"
                    size="small"
                    clearable
                    placeholder="Use global"
                    :disabled="running"
                    style="max-width: 300px"
                  />
                </n-form-item>
              </template>

              <!-- Config section (Judge Agents) -->
              <template v-if="step.id === 'judges'">
                <n-divider title-placement="left" style="margin: 12px 0 8px; font-size: 12px">
                  Judge Configuration
                </n-divider>
                <n-text depth="3" style="font-size: 12px; display: block; margin-bottom: 8px">
                  Configure individual judge models (or leave empty to use global)
                </n-text>
                <n-space vertical :size="8">
                  <div v-for="i in numJudges" :key="i" style="display: flex; align-items: center; gap: 8px;">
                    <n-tag size="small" :bordered="false" style="min-width: 60px">Judge #{{ i }}</n-tag>
                    <n-select
                      v-model:value="judgeModels[i-1]"
                      :options="modelOptions"
                      size="small"
                      clearable
                      :placeholder="'Judge ' + i + ': use global'"
                      :disabled="running"
                      style="flex: 1; max-width: 280px"
                    />
                  </div>
                </n-space>
              </template>

              <!-- Output section -->
              <template v-if="step.output">
                <n-divider title-placement="left" style="margin: 12px 0 8px; font-size: 12px">
                  Output
                </n-divider>
                <!-- Retriever output: search results -->
                <template v-if="step.id === 'retriever' && step.output.results">
                  <n-text depth="3" style="font-size: 12px; display: block; margin-bottom: 8px">
                    {{ step.output.num_results }} results in {{ step.output.elapsed_seconds }}s
                    <n-tag v-if="step.output.method" size="tiny" style="margin-left: 6px">{{ step.output.method }}</n-tag>
                  </n-text>
                  <n-space vertical :size="8">
                    <n-card
                      v-for="(r, j) in step.output.results"
                      :key="j"
                      size="small"
                      embedded
                    >
                      <div style="display: flex; align-items: center; gap: 6px; margin-bottom: 4px; font-size: 12px">
                        <n-text strong type="primary">#{{ j + 1 }}</n-text>
                        <n-text depth="3" style="flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap">
                          {{ r.source || r.metadata?.source || 'Unknown' }}
                        </n-text>
                        <n-text depth="3" style="flex-shrink: 0" v-if="r.combined_score != null">
                          {{ r.combined_score.toFixed(3) }}
                        </n-text>
                        <n-text depth="3" style="flex-shrink: 0" v-else-if="r.score != null">
                          {{ r.score.toFixed(3) }}
                        </n-text>
                      </div>
                      <div class="retriever-chunk-body">
                        <n-text style="font-size: 13px; line-height: 1.5; white-space: pre-wrap">
                          {{ r.content }}
                        </n-text>
                      </div>
                    </n-card>
                  </n-space>
                </template>
                <!-- Lead Agent output: show decomposition -->
                <template v-if="step.id === 'lead' && step.output">
                  <n-grid :cols="1" :y-gap="12">
                    <n-gi>
                      <n-text depth="3" style="font-size: 12px; display: block; margin-bottom: 4px">Question</n-text>
                      <n-input
                        :value="step.output.question || ''"
                        type="textarea"
                        :rows="2"
                        readonly
                        size="small"
                      />
                    </n-gi>
                    <n-gi>
                      <n-text depth="3" style="font-size: 12px; display: block; margin-bottom: 4px">Explanation</n-text>
                      <n-input
                        :value="step.output.explanation || ''"
                        type="textarea"
                        :rows="4"
                        readonly
                        size="small"
                      />
                    </n-gi>
                    <n-gi>
                      <n-text depth="3" style="font-size: 12px; display: block; margin-bottom: 4px">Output Format</n-text>
                      <n-input
                        :value="step.output.output_format || ''"
                        type="textarea"
                        :rows="2"
                        readonly
                        size="small"
                      />
                    </n-gi>
                  </n-grid>
                </template>
                <!-- Judges output: show each judge's metrics -->
                <template v-else-if="step.id === 'judges' && step.output">
                  <n-text depth="3" style="font-size: 12px; display: block; margin-bottom: 8px">
                    {{ step.output.num_judges || step.output.judges?.length || 3 }} judges evaluated
                  </n-text>
                  <n-space vertical :size="8">
                    <n-card
                      v-for="(judgeResult, i) in step.output.judges"
                      :key="i"
                      size="small"
                      embedded
                    >
                      <div style="display: flex; align-items: center; gap: 6px; margin-bottom: 4px; flex-wrap: wrap">
                        <n-tag :type="getJudgeTagType(judgeResult.judge_type)" size="small">
                          {{ formatJudgeLabel(judgeResult.judge_type, i) }}
                        </n-tag>
                        <n-tag v-if="step.output.models?.[i]" size="tiny" :bordered="false">
                          {{ step.output.models[i] }}
                        </n-tag>
                        <n-text v-if="judgeResult.score != null" strong>
                          {{ (judgeResult.score * 100).toFixed(0) }}%
                        </n-text>
                      </div>
                      <div v-if="getJudgeBody(judgeResult)" class="judge-body">
                        <n-text style="font-size: 12px; line-height: 1.4; white-space: pre-wrap">
                          {{ getJudgeBody(judgeResult) }}
                        </n-text>
                      </div>
                      <n-space v-if="judgeResult.issues?.length" vertical :size="4" style="margin-top: 8px" class="judge-issues">
                        <n-text depth="3" style="font-size: 11px">
                          Issues ({{ Math.min(judgeResult.issues.length, maxJudgeIssues) }}{{ judgeResult.issues.length > maxJudgeIssues ? ` of ${judgeResult.issues.length}` : '' }})
                        </n-text>
                        <n-tag
                          v-for="(issue, j) in judgeResult.issues.slice(0, maxJudgeIssues)"
                          :key="j"
                          size="small"
                          type="warning"
                        >
                          {{ formatIssue(issue) }}
                        </n-tag>
                        <n-text v-if="judgeResult.issues.length > maxJudgeIssues" depth="3" style="font-size: 11px">
                          +{{ judgeResult.issues.length - maxJudgeIssues }} more issues
                        </n-text>
                      </n-space>
                    </n-card>
                  </n-space>
                </template>
                <!-- Generic output (other agents) -->
                <template v-else>
                  <n-text style="font-size: 13px; white-space: pre-wrap">{{ step.output }}</n-text>
                </template>
              </template>

              <!-- Error section -->
              <template v-if="step.error">
                <n-divider title-placement="left" style="margin: 12px 0 8px; font-size: 12px">
                  Error
                </n-divider>
                <n-alert type="error" size="small">{{ step.error }}</n-alert>
              </template>
            </div>
          </n-card>
        </div>
      </div>

      <!-- Right: Side Panel -->
      <div class="side-panel">
        <!-- Final Result -->
        <n-card v-if="workflowRun?.final_result?.final_answer" title="Final Answer" size="small">
          <div class="final-answer-content">
            <n-text style="font-size: 13px; line-height: 1.6; white-space: pre-wrap">
              {{ workflowRun.final_result.final_answer }}
            </n-text>

            <!-- Confidence Score -->
            <div v-if="workflowRun.final_result.confidence != null" style="margin-top: 12px">
              <n-space align="center" :size="8">
                <n-text depth="3" style="font-size: 12px">Confidence:</n-text>
                <n-progress
                  type="line"
                  :percentage="Math.round(workflowRun.final_result.confidence * 100)"
                  :border-radius="4"
                  :height="6"
                  :show-indicator="false"
                  style="width: 80px"
                  :status="workflowRun.final_result.confidence >= 0.7 ? 'success' : workflowRun.final_result.confidence >= 0.4 ? 'warning' : 'error'"
                />
                <n-text style="font-size: 12px; font-weight: 600">
                  {{ Math.round(workflowRun.final_result.confidence * 100) }}%
                </n-text>
              </n-space>
            </div>

            <!-- Metadata (model info) -->
            <div v-if="workflowRun.final_result.metadata" style="margin-top: 12px">
              <n-divider style="margin: 8px 0" />
              <n-space vertical :size="4">
                <n-text depth="3" style="font-size: 11px">
                  Model: {{ workflowRun.final_result.metadata.global_model || 'Unknown' }}
                </n-text>
                <n-text v-if="workflowRun.final_result.metadata.stage_models && Object.keys(workflowRun.final_result.metadata.stage_models).length > 0"
                  depth="3" style="font-size: 11px">
                  Stage overrides: {{ Object.keys(workflowRun.final_result.metadata.stage_models).length }}
                </n-text>
              </n-space>
            </div>

            <!-- Evidence/Citations -->
            <div v-if="workflowRun.final_result.evidence && workflowRun.final_result.evidence.length > 0" style="margin-top: 12px">
              <n-divider style="margin: 8px 0" />
              <n-text depth="3" style="font-size: 11px; display: block; margin-bottom: 6px">
                Evidence Sources ({{ workflowRun.final_result.evidence.length }})
              </n-text>
              <n-space vertical :size="4">
                <div v-for="(ev, i) in workflowRun.final_result.evidence" :key="i" class="evidence-item">
                  <n-text style="font-size: 11px; line-height: 1.4; white-space: pre-wrap">
                    {{ typeof ev === 'string' ? ev : (ev.content || ev.text || JSON.stringify(ev)) }}
                  </n-text>
                </div>
              </n-space>
            </div>
          </div>
        </n-card>

        <!-- Execution Log -->
        <n-card title="Execution Log" size="small" :style="workflowRun?.final_result?.final_answer ? 'margin-top: 12px' : ''">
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

        <!-- Pipeline Stats -->
        <n-card title="Stats" size="small" style="margin-top: 12px">
          <n-descriptions :column="1" label-placement="left" bordered size="small">
            <n-descriptions-item label="Status">
              <n-tag v-if="!hasRun" size="small" :bordered="false">Idle</n-tag>
              <n-tag v-else-if="running" type="info" size="small" :bordered="false">Running</n-tag>
              <n-tag v-else-if="hasError" type="error" size="small" :bordered="false">Error</n-tag>
              <n-tag v-else type="success" size="small" :bordered="false">Complete</n-tag>
            </n-descriptions-item>
            <n-descriptions-item label="Steps">
              {{ completedCount }} / {{ steps.length }}
            </n-descriptions-item>
            <n-descriptions-item label="Total Time">
              {{ totalTime != null ? `${totalTime}s` : '--' }}
            </n-descriptions-item>
          </n-descriptions>
        </n-card>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, computed, watch, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { getFeatures, getModels, runWorkflow, startWorkflow, getWorkflowRunStatus, getDatabase, updateDatabase } from '../api.js'

const router = useRouter()
const props = defineProps({ id: String })

// Query
const query = ref('')
const policyText = ref('')
const leadEnabled = ref(false)
const running = ref(false)
const hasRun = ref(false)
const cancelled = ref(false)
const workflowRun = ref(null)
const currentRunId = ref(null)
const pollInterval = ref(2) // seconds between polls (1-5)
let pollTimer = null

// Init
const initError = ref('')
const initLoading = ref(true)
const features = ref({ enhanced: false })

// Retriever config
const searchMethod = ref('hybrid')
const topK = ref(5)
const hybridAlpha = ref(0.5)
const scoreThreshold = ref(0.0)
const bypassCache = ref(false)
const useReranking = ref(true)
const useExpansion = ref(true)

// Model config
const globalModel = ref('')
const numJudges = ref(3)
const stageModels = ref({
  lead: null,
  retriever: null,
  relevance: null,
  resolver: null,
  judges: null,
  result: null,
  validation: null,
})
const judgeModels = ref([null, null, null])

// Watch numJudges to adjust judgeModels array and update step display
watch(numJudges, (newVal) => {
  while (judgeModels.value.length < newVal) {
    judgeModels.value.push(null)
  }
  if (judgeModels.value.length > newVal) {
    judgeModels.value = judgeModels.value.slice(0, newVal)
  }
  // Update judges step name and description
  const judgesStep = steps.value.find(s => s.id === 'judges')
  if (judgesStep) {
    judgesStep.name = `Judge Agents (×${newVal})`
    judgesStep.description = `${newVal} parallel judge agents produce independent metrics`
  }
})

const availableModels = ref([])
const modelOptions = ref([])

const methodOptions = [
  { label: 'Hybrid', value: 'hybrid' },
  { label: 'Vector', value: 'vector' },
  { label: 'Keyword', value: 'bm25' },
]

// Pipeline steps (matching @Inoki's workflow diagram)
const steps = ref([
  {
    id: 'lead',
    icon: '🎯',
    name: 'Lead Agent',
    description: 'Decompose policy text into Question, Explanation, and Output Format',
    status: 'pending',
    elapsed: null,
    progress: null,
    expanded: true,
    output: null,
    error: null,
    // Hide this step when lead is disabled
    skipWhenDisabled: true,
  },
  {
    id: 'retriever',
    icon: '🔍',
    name: 'Retriever',
    description: 'Hybrid Retrieval (Vector + BM25) with Query Expansion loop',
    status: 'pending',
    elapsed: null,
    progress: null,
    expanded: true,
    output: null,
    error: null,
  },
  {
    id: 'relevance',
    icon: '🎯',
    name: 'Relevance Agent',
    description: 'Evaluate if retrieved evidence is sufficient; loops back if not',
    status: 'pending',
    elapsed: null,
    progress: null,
    expanded: false,
    output: null,
    error: null,
    skipWhenDisabled: true,
  },
  {
    id: 'resolver',
    icon: '🔗',
    name: 'Scope & Context Resolver',
    description: 'Resolve scope/exception context and merge with validated chunks',
    status: 'pending',
    elapsed: null,
    progress: null,
    expanded: false,
    output: null,
    error: null,
    skipWhenDisabled: true,
  },
  {
    id: 'judges',
    icon: '⚖️',
    name: 'Judge Agents (×3)',
    description: 'Three parallel judge agents produce independent metrics',
    status: 'pending',
    elapsed: null,
    progress: null,
    expanded: false,
    output: null,
    error: null,
  },
  {
    id: 'result',
    icon: '📊',
    name: 'Result Agent',
    description: 'Aggregate metrics into results with supporting evidence',
    status: 'pending',
    elapsed: null,
    progress: null,
    expanded: false,
    output: null,
    error: null,
  },
  {
    id: 'validation',
    icon: '✅',
    name: 'Validation Agent',
    description: 'Peer review validation and confidence assessment',
    status: 'pending',
    elapsed: null,
    progress: null,
    expanded: false,
    output: null,
    error: null,
  },
])

// Execution log
const logs = ref([])

// Computed
const hasError = computed(() => steps.value.some(s => s.status === 'error'))
const completedCount = computed(() => steps.value.filter(s => s.status === 'done').length)
const totalTime = computed(() => {
  const total = steps.value.reduce((sum, s) => sum + (s.elapsed || 0), 0)
  return total > 0 ? total.toFixed(1) : null
})

// Init
onMounted(async () => {
  try {
    const f = await getFeatures(props.id)
    features.value = f
    if (f.enhanced) {
      useReranking.value = f.use_reranking
      useExpansion.value = f.use_query_expansion
    }
  } catch (e) {
    initError.value = `Failed to load pipeline features: ${e.message}`
  }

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
    initError.value = (initError.value ? initError.value + '; ' : '') + `Failed to load models: ${e.message}`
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

// Cleanup on unmount
onUnmounted(() => {
  if (pollTimer) {
    clearInterval(pollTimer)
    pollTimer = null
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

function addLog(text, type = 'info') {
  const now = new Date()
  const h = String(now.getHours()).padStart(2, '0')
  const m = String(now.getMinutes()).padStart(2, '0')
  const s = String(now.getSeconds()).padStart(2, '0')
  const ms = String(now.getMilliseconds()).padStart(3, '0')
  const time = `${h}:${m}:${s}.${ms}`
  logs.value.push({ time, text, type })
}

// Judge helpers (keep in sync with utils/llm_response.py)
const maxJudgeIssues = 5
const maxIssueLength = 240

function formatIssue(issue) {
  const text = typeof issue === 'string' ? issue : JSON.stringify(issue)
  return text.length > maxIssueLength ? text.slice(0, maxIssueLength - 1) + '…' : text
}

function formatJudgeLabel(judgeType, index) {
  const name = (judgeType || 'unknown').charAt(0).toUpperCase() + (judgeType || 'unknown').slice(1)
  return `Judge #${index + 1} ${name}`
}

function getJudgeTagType(judgeType) {
  const type = (judgeType || '').split('_')[0]
  const map = {
    accuracy: 'success',
    compliance: 'warning',
    completeness: 'info',
    consistency: 'default',
    relevance: 'primary',
  }
  return map[type] || 'default'
}

const JUDGE_META_KEYS = new Set(['judge_type', 'model', 'index', 'score'])

function getJudgeBody(result) {
  if (!result || typeof result !== 'object') return ''
  const textKeys = ['feedback', 'evaluation', 'analysis', 'summary', 'detailed_feedback', 'review', 'rationale']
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
    } else if (Array.isArray(val) && val.length) {
      parts.push(`${key}:\n${val.map(v => (typeof v === 'string' ? v : JSON.stringify(v, null, 2))).join('\n')}`)
    } else if (val && typeof val === 'object') {
      parts.push(`${key}:\n${JSON.stringify(val, null, 2)}`)
    }
  }
  return parts.join('\n\n')
}

// Actions
function onReset() {
  if (pollTimer) {
    clearInterval(pollTimer)
    pollTimer = null
  }
  steps.value.forEach(s => {
    s.status = 'pending'
    s.elapsed = null
    s.progress = null
    s.output = null
    s.error = null
  })
  logs.value = []
  hasRun.value = false
  cancelled.value = false
  workflowRun.value = null
  currentRunId.value = null
}

function onCancel() {
  cancelled.value = true
  if (pollTimer) {
    clearInterval(pollTimer)
    pollTimer = null
  }
  addLog('Cancellation requested…', 'error')
}

async function onRun() {
  if (running.value) return
  if (leadEnabled.value && !policyText.value) {
    addLog('Policy text is required when Lead Agent is enabled', 'error')
    return
  }
  if (!leadEnabled.value && !query.value) {
    addLog('Query is required', 'error')
    return
  }
  running.value = true
  hasRun.value = true
  cancelled.value = false
  workflowRun.value = null
  logs.value = []
  addLog('Pipeline started')

  // Reset all steps
  steps.value.forEach(s => {
    s.status = 'pending'
    s.elapsed = null
    s.output = null
    s.error = null
  })

  // Step ID to step number mapping (backend uses 1-indexed)
  // When lead is enabled: lead=1, retriever=2, relevance=3, resolver=4, judges=5, result=6, validation=7
  // When lead is disabled: retriever=1, relevance=2, resolver=3, judges=4, result=5, validation=6
  const stepIdToNum = leadEnabled.value
    ? { lead: 1, retriever: 2, relevance: 3, resolver: 4, judges: 5, result: 6, validation: 7 }
    : { retriever: 1, relevance: 2, resolver: 3, judges: 4, result: 5, validation: 6 }

  // Update steps from backend status
  function updateStepsFromStatus(status) {
    if (!status) return
    // Re-compute step mapping in case leadEnabled changed
    const mapping = leadEnabled.value
      ? { lead: 1, retriever: 2, relevance: 3, resolver: 4, judges: 5, result: 6, validation: 7 }
      : { retriever: 1, relevance: 2, resolver: 3, judges: 4, result: 5, validation: 6 }
    for (const step of steps.value) {
      const stepInfo = status.steps?.[mapping[step.id]]
      if (stepInfo) {
        const prevStatus = step.status
        step.status = stepInfo.status
        step.elapsed = stepInfo.elapsed_seconds
        if (stepInfo.output) {
          step.output = formatStageOutput(step.id, { status: stepInfo.status, output: stepInfo.output, elapsed_seconds: stepInfo.elapsed_seconds })
        }
        if (stepInfo.error) {
          step.error = stepInfo.error
        }
        // Log status changes
        if (prevStatus !== stepInfo.status) {
          if (stepInfo.status === 'running') {
            step.expanded = true
            addLog(`${step.name}: started`)
          } else if (stepInfo.status === 'done') {
            addLog(`${step.name}: done (${stepInfo.elapsed_seconds}s)`, 'success')
          } else if (stepInfo.status === 'error') {
            addLog(`${step.name}: error`, 'error')
          } else if (stepInfo.status === 'skipped') {
            addLog(`${step.name}: skipped`, 'warning')
          }
        }
      }
    }
  }

  // Polling function to refresh step statuses from backend
  function pollSteps() {
    if (!currentRunId.value || cancelled.value) return
    getWorkflowRunStatus(props.id, currentRunId.value)
      .then(status => {
        if (!status || cancelled.value) return
        updateStepsFromStatus(status)
        // Check if all steps are done/error/skipped
        const allDone = steps.value.every(s => ['done', 'error', 'skipped'].includes(s.status))
        if (allDone && pollTimer) {
          clearInterval(pollTimer)
          pollTimer = null
        }
      })
      .catch(() => { /* ignore polling errors */ })
  }

  try {
    const data = {
      query: query.value,
      method: searchMethod.value,
      top_k: topK.value,
      hybrid_alpha: hybridAlpha.value,
      score_threshold: scoreThreshold.value,
      bypass_cache: bypassCache.value,
      use_reranking: features.value.enhanced ? useReranking.value : null,
      use_query_expansion: features.value.enhanced ? useExpansion.value : null,
      // Model configuration
      global_model: globalModel.value || null,
      stage_models: Object.fromEntries(
        Object.entries(stageModels.value).filter(([_, v]) => v !== null)
      ),
      num_judges: numJudges.value,
      judge_models: judgeModels.value.filter(m => m !== null),
      // Lead agent - only include when enabled
      ...(leadEnabled.value ? { policy_text: policyText.value } : {}),
    }

    // Start workflow in background - returns run_id immediately
    const startResult = await startWorkflow(props.id, data)
    currentRunId.value = startResult.run_id
    addLog(`Pipeline started (run: ${startResult.run_id})`)

    // Start polling for real-time step updates
    pollSteps()
    pollTimer = setInterval(pollSteps, pollInterval.value * 1000)

    // Wait for workflow to complete by polling
    let waitCount = 0
    const maxWait = 180 // 6 minutes max
    while (waitCount < maxWait && !cancelled.value) {
      await new Promise(r => setTimeout(r, 1000))
      waitCount++

      // Check if workflow is done
      const status = await getWorkflowRunStatus(props.id, currentRunId.value)
      if (status.status === 'completed' || status.status === 'error') {
        // Update final step states
        updateStepsFromStatus(status)
        workflowRun.value = status

        if (status.status === 'error') {
          const errorStep = Object.values(status.steps || {}).find(s => s.error)
          addLog(`Pipeline error: ${errorStep?.error || 'Unknown error'}`, 'error')
        } else {
          addLog(`Pipeline complete (${status.completed_at - status.started_at}s)`, 'success')
        }
        break
      }
    }

    // Stop polling
    if (pollTimer) {
      clearInterval(pollTimer)
      pollTimer = null
    }

    if (cancelled.value) {
      addLog('Pipeline stopped', 'error')
      steps.value.forEach(s => {
        if (s.status === 'pending' || s.status === 'running') {
          s.status = 'skipped'
        }
      })
    }

  } catch (e) {
    if (pollTimer) {
      clearInterval(pollTimer)
      pollTimer = null
    }
    addLog(`Pipeline failed: ${e.message}`, 'error')
    // Mark current running step as error
    const runningStep = steps.value.find(s => s.status === 'running')
    if (runningStep) {
      runningStep.status = 'error'
      runningStep.error = e.message
    }
    // Mark remaining as skipped
    steps.value.forEach(s => {
      if (s.status === 'pending') {
        s.status = 'skipped'
      }
    })
  } finally {
    running.value = false
  }
}

function formatStageOutput(stepId, stage) {
  if (!stage) return null
  const rawData = stage.output
  if (!rawData) return null

  // If output is a string (JSON), parse it
  const data = typeof rawData === 'string' ? JSON.parse(rawData) : rawData

  if (stepId === 'lead') {
    // Lead agent output: {question, explanation, output_format}
    return {
      question: data.question || '',
      explanation: data.explanation || '',
      output_format: data.output_format || '',
    }
  }
  if (stepId === 'retriever') {
    return {
      ...data,
      method: searchMethod.value,
    }
  }
  if (stepId === 'judges') {
    if (Array.isArray(data)) {
      return { judges: data, models: stage.model || [], num_judges: data.length }
    }
    if (data.output && Array.isArray(data.output)) {
      return { judges: data.output, models: data.models || [], num_judges: data.num_judges || data.output.length }
    }
    const judges = Object.entries(data)
      .filter(([key]) => !key.startsWith('_') && key !== 'overall_score' && key !== 'output' && key !== 'models' && key !== 'num_judges')
      .map(([key, result], i) => {
        const parts = key.split('_')
        const base = typeof result === 'object' && result !== null ? result : { feedback: String(result ?? '') }
        return { ...base, judge_type: base.judge_type || parts[0], index: parts.length > 1 ? parseInt(parts[1], 10) : i }
      })
    const models = Array.isArray(data.models) ? data.models : (data._model ? [data._model] : judges.map(j => j.model).filter(Boolean))
    return { judges, models, num_judges: data.num_judges || data._num_judges || judges.length }
  }
  return JSON.stringify(data, null, 2)
}

</script>

<style scoped>
.workflow-layout {
  display: flex;
  gap: 16px;
  align-items: flex-start;
}

.pipeline-area {
  flex: 1;
  min-width: 0;
}

.side-panel {
  width: 280px;
  flex-shrink: 0;
  position: sticky;
  top: 0;
}

.final-answer-content {
  max-height: 400px;
  overflow-y: auto;
}

/* Pipeline flow */
.pipeline-step {
  display: flex;
  flex-direction: column;
}

.pipeline-connector {
  display: flex;
  justify-content: center;
  padding: 4px 0;
}

.connector-line {
  width: 2px;
  height: 20px;
  background: rgba(128, 128, 128, 0.3);
  border-radius: 1px;
}

/* Agent card states */
.agent-card {
  transition: border-color 0.3s, box-shadow 0.3s;
}

.agent-pending {
  opacity: 0.6;
  border-style: dashed;
}

.agent-running {
  border-color: var(--n-color-primary) !important;
  box-shadow: 0 0 0 1px var(--n-color-primary);
}

.agent-done {
  border-color: var(--n-color-success) !important;
}

.agent-error {
  border-color: var(--n-color-error) !important;
}

.agent-skipped {
  opacity: 0.4;
  border-style: dashed;
}

/* Agent header */
.agent-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  cursor: pointer;
  user-select: none;
}

.agent-header-left {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
  flex: 1;
}

.agent-icon {
  font-size: 20px;
  flex-shrink: 0;
}

.agent-header-right {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
}

.agent-body {
  margin-top: 8px;
}

/* Execution log */
.log-list {
  max-height: 300px;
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

.judge-body {
  max-height: 320px;
  overflow-y: auto;
  margin-top: 4px;
}

.judge-issues {
  max-height: 120px;
  overflow-y: auto;
}

.retriever-chunk-body {
  max-height: 320px;
  overflow-y: auto;
}

.evidence-item {
  padding: 4px 8px;
  background: var(--n-color-embedded);
  border-radius: 4px;
  max-height: 200px;
  overflow-y: auto;
}
</style>

<template>
  <div>
    <n-space justify="space-between" align="flex-end" style="margin-bottom: 24px">
      <n-space align="center">
        <n-button text @click="router.push('/')">← Databases</n-button>
        <n-text tag="h2" style="font-size: 22px; font-weight: 600">Ask</n-text>
      </n-space>
      <n-radio-group v-model:value="mode" size="small">
        <n-radio-button value="rag">RAG Search</n-radio-button>
        <n-radio-button value="agent">Agent Chat</n-radio-button>
      </n-radio-group>
    </n-space>

    <n-alert v-if="initError" type="error" style="margin-bottom: 16px">{{ initError }}</n-alert>

    <!-- RAG Search mode -->
    <template v-if="mode === 'rag'">
      <!-- Query input -->
      <n-card size="small" style="margin-bottom: 16px">
        <n-input
          v-model:value="ragQuery"
          type="textarea"
          :rows="3"
          placeholder="Search policy documents…"
          @keydown.ctrl.enter="onSearch"
          @keydown.meta.enter="onSearch"
        />
        <n-text depth="3" style="font-size: 11px; margin-top: 4px; display: block">
          Ctrl+Enter to search
        </n-text>
      </n-card>

      <!-- Parameters -->
      <n-card size="small" title="Parameters" style="margin-bottom: 16px">
        <n-grid :cols="3" :x-gap="16">
          <n-gi>
            <n-form-item label="Method">
              <n-select v-model:value="searchMethod" :options="methodOptions" />
            </n-form-item>
          </n-gi>
          <n-gi>
            <n-form-item label="Top K">
              <n-input-number v-model:value="topK" :min="1" :max="20" style="width: 100%" />
            </n-form-item>
          </n-gi>
          <n-gi>
            <n-form-item label=" "><!-- empty label for alignment -->
              <n-button type="primary" block :loading="searching" :disabled="!ragQuery" @click="onSearch">
                Search
              </n-button>
            </n-form-item>
          </n-gi>
        </n-grid>

        <!-- Advanced controls -->
        <n-collapse style="margin-top: 8px">
          <n-collapse-item title="Advanced Options">
            <n-grid :cols="2" :x-gap="16" :y-gap="12">
              <n-gi v-if="searchMethod === 'hybrid'">
                <n-text depth="3" style="font-size: 12px; display: block; margin-bottom: 4px">
                  Alpha: Vector {{ (hybridAlpha * 100).toFixed(0) }}% / BM25 {{ ((1 - hybridAlpha) * 100).toFixed(0) }}%
                </n-text>
                <n-slider v-model:value="hybridAlpha" :min="0" :max="1" :step="0.1" />
              </n-gi>
              <n-gi>
                <n-text depth="3" style="font-size: 12px; display: block; margin-bottom: 4px">
                  Score Threshold: {{ scoreThreshold.toFixed(2) }}
                </n-text>
                <n-slider v-model:value="scoreThreshold" :min="0" :max="1" :step="0.05" />
              </n-gi>
              <n-gi>
                <n-space vertical size="small">
                  <n-checkbox v-model:checked="bypassCache">Bypass cache</n-checkbox>
                  <template v-if="features.enhanced">
                    <n-checkbox v-model:checked="useReranking" @update:checked="onFeatureChange">Reranking</n-checkbox>
                    <n-checkbox v-model:checked="useExpansion" @update:checked="onFeatureChange">Query Expansion</n-checkbox>
                  </template>
                </n-space>
              </n-gi>
            </n-grid>
          </n-collapse-item>
        </n-collapse>
      </n-card>

      <n-alert v-if="searchError" type="error" style="margin-bottom: 16px">{{ searchError }}</n-alert>

      <n-text v-if="searchResults" depth="3" style="font-size: 13px; display: block; margin-bottom: 12px">
        {{ searchResults.num_results }} results in {{ searchResults.elapsed_seconds }}s
        <n-tag v-if="searchResults.hybrid_alpha != null" size="small" style="margin-left: 8px">
          Alpha: {{ searchResults.hybrid_alpha }}
        </n-tag>
      </n-text>

      <n-space vertical :size="12">
        <n-card v-for="(r, i) in searchResults?.results" :key="i" size="small">
          <n-space align="center" style="margin-bottom: 8px; font-size: 13px">
            <n-text strong type="primary">#{{ i + 1 }}</n-text>
            <n-text depth="3">{{ r.source || r.metadata?.source || 'Unknown' }}</n-text>
            <n-space v-if="r.combined_score != null" size="small" style="margin-left: auto">
              <n-tag type="primary" size="small">Combined: {{ r.combined_score.toFixed(4) }}</n-tag>
              <n-tag v-if="r.vector_score != null" size="small">Vector: {{ r.vector_score.toFixed(4) }}</n-tag>
              <n-tag v-if="r.bm25_score != null" size="small">BM25: {{ r.bm25_score.toFixed(4) }}</n-tag>
              <n-tag v-if="r.rerank_score != null" size="small">Rerank: {{ r.rerank_score.toFixed(4) }}</n-tag>
            </n-space>
            <n-text v-else-if="r.score != null" depth="3" style="margin-left: auto">
              Score: {{ r.score.toFixed(4) }}
            </n-text>
          </n-space>
          <n-text style="font-size: 14px; line-height: 1.7; white-space: pre-wrap">{{ r.content }}</n-text>
          <n-collapse v-if="r.metadata && Object.keys(r.metadata).length > 0" style="margin-top: 12px">
            <n-collapse-item title="Metadata">
              <n-descriptions :column="1" label-placement="left" bordered size="small">
                <n-descriptions-item v-for="(val, key) in r.metadata" :key="key" :label="key">
                  {{ val }}
                </n-descriptions-item>
              </n-descriptions>
            </n-collapse-item>
          </n-collapse>
        </n-card>
      </n-space>
    </template>

    <!-- Agent Chat mode -->
    <template v-if="mode === 'agent'">
      <n-card style="height: calc(100vh - 200px); display: flex; flex-direction: column">
        <div ref="chatContainer" style="flex: 1; overflow-y: auto; padding: 8px 0">
          <n-empty v-if="chatMessages.length === 0" description="Ask the policy agent any question. It uses RAG to ground its answers in your documents." />
          <n-space vertical :size="12">
            <div
              v-for="(msg, i) in chatMessages"
              :key="i"
              :style="{
                maxWidth: '85%',
                marginLeft: msg.role === 'user' ? 'auto' : '0',
              }"
            >
              <n-card
                :style="{
                  background: msg.role === 'user' ? 'var(--primary-color)' : undefined,
                }"
                size="small"
              >
                <n-text depth="3" style="font-size: 11px; font-weight: 600; text-transform: uppercase; display: block; margin-bottom: 4px">
                  {{ msg.role === 'user' ? 'You' : 'Agent' }}
                </n-text>
                <!-- eslint-disable-next-line vue/no-v-html -->
                <div v-html="renderMarkdown(msg.text)" style="font-size: 14px; line-height: 1.6" />
                <n-text v-if="msg.elapsed" depth="3" style="font-size: 11px; display: block; margin-top: 4px">
                  {{ msg.elapsed }}s
                </n-text>
              </n-card>
            </div>
            <div v-if="agentThinking" style="max-width: 85%">
              <n-card size="small">
                <n-text depth="3" style="font-size: 11px; font-weight: 600; text-transform: uppercase">Agent</n-text>
                <n-spin size="small" style="margin-left: 8px" />
                <n-text depth="3" style="margin-left: 8px">Thinking…</n-text>
              </n-card>
            </div>
          </n-space>
        </div>

        <n-divider style="margin: 12px 0" />

        <!-- Chat input: textarea on top, controls below -->
        <n-input
          v-model:value="chatInput"
          type="textarea"
          :rows="3"
          placeholder="Ask the agent… (Ctrl+Enter to send)"
          @keydown.ctrl.enter="onChat"
          @keydown.meta.enter="onChat"
        />
        <n-space align="center" justify="space-between" style="margin-top: 8px">
          <n-space align="center" size="small">
            <n-checkbox v-model:checked="useContext">Use RAG context</n-checkbox>
            <n-select
              v-if="availableModels.length > 0"
              v-model:value="agentModel"
              :options="modelOptions"
              style="width: 180px"
              clearable
              placeholder="Default model"
            />
          </n-space>
          <n-button type="primary" :disabled="!chatInput || agentThinking" @click="onChat">
            Send
          </n-button>
        </n-space>
      </n-card>
    </template>
  </div>
</template>

<script setup>
import { ref, onMounted, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import { queryDocuments, agentChat, agentQuery, getFeatures, setFeatures, getModels } from '../api.js'
import { marked } from 'marked'

const router = useRouter()
const props = defineProps({ id: String })

const mode = ref('rag')

// RAG
const ragQuery = ref('')
const searchMethod = ref('hybrid')
const topK = ref(5)
const hybridAlpha = ref(0.5)
const scoreThreshold = ref(0.0)
const bypassCache = ref(false)
const useReranking = ref(true)
const useExpansion = ref(true)
const searching = ref(false)
const searchResults = ref(null)
const searchError = ref('')
const features = ref({ enhanced: false })

// Agent
const chatMessages = ref([])
const chatInput = ref('')
const agentThinking = ref(false)
const useContext = ref(true)
const agentModel = ref('')
const availableModels = ref([])
const chatContainer = ref(null)

const initError = ref('')

const methodOptions = [
  { label: 'Hybrid', value: 'hybrid' },
  { label: 'Vector', value: 'vector' },
  { label: 'Keyword', value: 'bm25' },
]

const modelOptions = ref([])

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
    const m = await getModels()
    const models = []
    for (const [provider, opts] of Object.entries(m.models || {})) {
      for (const [key, label] of Object.entries(opts)) {
        models.push({ key, label: `${label} (${provider})` })
      }
    }
    availableModels.value = models
    modelOptions.value = models.map((m) => ({ label: m.label, value: m.key }))
  } catch (e) {
    initError.value = (initError.value ? initError.value + '; ' : '') + `Failed to load models: ${e.message}`
  }
})

function renderMarkdown(text) {
  return marked.parse(text || '')
}

async function onFeatureChange() {
  try {
    const updated = await setFeatures(props.id, {
      use_reranking: useReranking.value,
      use_query_expansion: useExpansion.value,
    })
    features.value = updated
  } catch (e) {
    useReranking.value = features.value.use_reranking
    useExpansion.value = features.value.use_query_expansion
    searchError.value = `Failed to update features: ${e.message}`
  }
}

async function onSearch() {
  if (!ragQuery.value) return
  searching.value = true
  searchError.value = ''
  searchResults.value = null
  try {
    searchResults.value = await queryDocuments(props.id, {
      query: ragQuery.value,
      method: searchMethod.value,
      top_k: topK.value,
      hybrid_alpha: hybridAlpha.value,
      score_threshold: scoreThreshold.value,
      bypass_cache: bypassCache.value,
      use_reranking: features.value.enhanced ? useReranking.value : null,
      use_query_expansion: features.value.enhanced ? useExpansion.value : null,
    })
  } catch (e) {
    searchError.value = e.message
  } finally {
    searching.value = false
  }
}

async function onChat() {
  if (!chatInput.value || agentThinking.value) return
  const text = chatInput.value
  chatInput.value = ''
  chatMessages.value.push({ role: 'user', text })
  agentThinking.value = true
  await nextTick()
  scrollToBottom()

  try {
    const data = {
      question: text,
      top_k: topK.value,
      method: searchMethod.value,
      hybrid_alpha: hybridAlpha.value,
    }
    if (agentModel.value) {
      data.model_name = agentModel.value
    }
    const res = await agentQuery(props.id, data)
    chatMessages.value.push({
      role: 'assistant',
      text: res.answer,
      elapsed: res.elapsed_seconds,
    })
  } catch (e) {
    chatMessages.value.push({ role: 'assistant', text: `Error: ${e.message}` })
  } finally {
    agentThinking.value = false
    await nextTick()
    scrollToBottom()
  }
}

function scrollToBottom() {
  if (chatContainer.value) {
    chatContainer.value.scrollTop = chatContainer.value.scrollHeight
  }
}
</script>

<template>
  <div>
    <div class="page-header">
      <div>
        <router-link to="/" class="back-link">← Databases</router-link>
        <h2>Ask</h2>
      </div>

      <!-- Mode toggle -->
      <div class="mode-toggle">
        <button
          :class="['btn-ghost', { active: mode === 'rag' }]"
          @click="mode = 'rag'"
        >RAG Search</button>
        <button
          :class="['btn-ghost', { active: mode === 'agent' }]"
          @click="mode = 'agent'"
        >Agent Chat</button>
      </div>
    </div>

    <!-- RAG Search mode -->
    <div v-if="initError" class="error-msg">{{ initError }}</div>
    <div v-if="mode === 'rag'" class="search-section">
      <div class="search-bar">
        <input
          v-model="ragQuery"
          placeholder="Search policy documents…"
          @keydown.enter="onSearch"
        />
        <select v-model="searchMethod" class="method-select" title="Search method: Hybrid (vector + keyword), Vector (semantic similarity), or Keyword (BM25 text matching)">
          <option value="hybrid">Hybrid</option>
          <option value="vector">Vector</option>
          <option value="bm25">Keyword</option>
        </select>
        <input
          type="number"
          v-model.number="topK"
          min="1"
          max="20"
          class="topk-input"
          title="Number of top results to return (1–20)"
        />
        <button class="btn-primary" @click="onSearch" :disabled="!ragQuery || searching">
          <span v-if="searching" class="spinner"></span>
          {{ searching ? '' : 'Search' }}
        </button>
      </div>

      <!-- Advanced controls -->
      <div class="advanced-controls">
        <label class="slider-control" v-if="searchMethod === 'hybrid'" title="Weight between vector (semantic) and BM25 (keyword) search. 0 = keyword only, 1 = vector only">
          <span class="slider-label">Alpha (Vector {{ (hybridAlpha * 100).toFixed(0) }}% / BM25 {{ ((1 - hybridAlpha) * 100).toFixed(0) }}%)</span>
          <input type="range" v-model.number="hybridAlpha" min="0" max="1" step="0.1" class="slider-input" />
        </label>
        <label class="slider-control" title="Minimum relevance score for results. 0 = show all, increase to filter low-quality matches">
          <span class="slider-label">Threshold: {{ scoreThreshold.toFixed(2) }}</span>
          <input type="range" v-model.number="scoreThreshold" min="0" max="1" step="0.05" class="slider-input" />
        </label>
        <label class="context-toggle" title="Skip the result cache and force a fresh retrieval">
          <input type="checkbox" v-model="bypassCache" />
          Bypass cache
        </label>
        <label class="context-toggle" v-if="features.enhanced" title="Re-rank retrieved results using a cross-encoder for improved relevance">
          <input type="checkbox" v-model="useReranking" @change="onFeatureChange" />
          Reranking
        </label>
        <label class="context-toggle" v-if="features.enhanced" title="Automatically generate query variations to improve recall">
          <input type="checkbox" v-model="useExpansion" @change="onFeatureChange" />
          Query Expansion
        </label>
      </div>

      <!-- Results -->
      <div v-if="searchError" class="error-msg">{{ searchError }}</div>
      <div v-if="searchResults" class="results-info">
        {{ searchResults.num_results }} results in {{ searchResults.elapsed_seconds }}s
        <span v-if="searchResults.hybrid_alpha != null" class="results-meta">Alpha: {{ searchResults.hybrid_alpha }}</span>
        <span v-if="searchResults.score_threshold" class="results-meta">Threshold: {{ searchResults.score_threshold }}</span>
      </div>
      <div v-if="searchResults" class="results-list">
        <div v-for="(r, i) in searchResults.results" :key="i" class="card result-card">
          <div class="result-header">
            <span class="result-rank">#{{ i + 1 }}</span>
            <span class="result-source">{{ r.source || r.metadata?.source || 'Unknown' }}</span>
            <span class="result-scores" v-if="r.combined_score != null">
              <span class="score-tag combined" title="Weighted combination of Vector and BM25 scores via Reciprocal Rank Fusion">Combined: {{ r.combined_score.toFixed(4) }}</span>
              <span class="score-tag" v-if="r.vector_score != null" title="Semantic similarity score from vector embedding search">Vector: {{ r.vector_score.toFixed(4) }}</span>
              <span class="score-tag" v-if="r.bm25_score != null" title="Text matching score from BM25 keyword search">BM25: {{ r.bm25_score.toFixed(4) }}</span>
              <span class="score-tag" v-if="r.rerank_score != null" title="Relevance score after cross-encoder re-ranking">Rerank: {{ r.rerank_score.toFixed(4) }}</span>
            </span>
            <span class="result-score" v-else-if="r.score != null">
              Score: {{ r.score.toFixed(4) }}
            </span>
            <button
              v-if="r.metadata && Object.keys(r.metadata).length > 0"
              class="btn-meta-toggle"
              @click="toggleMeta(i)"
              :title="expandedMeta[i] ? 'Hide metadata' : 'Show metadata'"
            >{{ expandedMeta[i] ? '&#9660;' : '&#9654;' }}</button>
          </div>
          <p class="result-content">{{ r.content }}</p>
          <table v-if="expandedMeta[i] && r.metadata" class="result-meta">
            <tr v-for="(val, key) in r.metadata" :key="key" class="meta-row">
              <td class="meta-key">{{ key }}</td>
              <td class="meta-val">{{ val }}</td>
            </tr>
          </table>
        </div>
      </div>
    </div>

    <!-- Agent Chat mode -->
    <div v-if="mode === 'agent'" class="chat-section">
      <div class="chat-messages" ref="chatContainer">
        <div v-if="chatMessages.length === 0" class="empty-chat">
          Ask the policy agent any question. It uses RAG to ground its answers in your documents.
        </div>
        <div
          v-for="(msg, i) in chatMessages"
          :key="i"
          :class="['chat-bubble', msg.role]"
        >
          <div class="bubble-role">{{ msg.role === 'user' ? 'You' : 'Agent' }}</div>
          <div class="bubble-text" v-html="renderMarkdown(msg.text)"></div>
          <div v-if="msg.elapsed" class="bubble-meta">{{ msg.elapsed }}s</div>
        </div>
        <div v-if="agentThinking" class="chat-bubble assistant">
          <div class="bubble-role">Agent</div>
          <span class="spinner"></span> Thinking…
        </div>
      </div>

      <div class="chat-input-bar">
        <label class="context-toggle" title="Use RAG retrieval to ground the agent's answer in your indexed documents">
          <input type="checkbox" v-model="useContext" />
          Use RAG context
        </label>
        <input
          v-model="chatInput"
          placeholder="Ask the agent…"
          @keydown.enter="onChat"
        />
        <select v-model="agentModel" class="model-select" v-if="availableModels.length > 0" title="LLM model used by the agent to generate answers">
          <option value="">Default</option>
          <option v-for="m in availableModels" :key="m.key" :value="m.key">{{ m.label }}</option>
        </select>
        <button class="btn-primary" @click="onChat" :disabled="!chatInput || agentThinking">
          Send
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, nextTick } from 'vue'
import { queryDocuments, agentChat, agentQuery, getFeatures, setFeatures, getModels } from '../api.js'
import { marked } from 'marked'

const props = defineProps({ id: String })

// Mode
const mode = ref('rag')

// UI state
const expandedMeta = ref({})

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
  } catch (e) {
    initError.value = (initError.value ? initError.value + '; ' : '') + `Failed to load models: ${e.message}`
  }
})

function renderMarkdown(text) {
  return marked.parse(text || '')
}

function toggleMeta(i) {
  expandedMeta.value[i] = !expandedMeta.value[i]
}

async function onFeatureChange() {
  try {
    const updated = await setFeatures(props.id, {
      use_reranking: useReranking.value,
      use_query_expansion: useExpansion.value,
    })
    features.value = updated
  } catch (e) {
    // Revert UI to actual backend state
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

<style scoped>
.page-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-end;
  margin-bottom: 24px;
}

.back-link {
  font-size: 13px;
  color: var(--text-muted);
}

.mode-toggle {
  display: flex;
  gap: 4px;
}

.mode-toggle .active {
  background: var(--primary);
  color: white;
  border-color: var(--primary);
}

/* RAG Search */
.search-bar {
  display: flex;
  gap: 8px;
  margin-bottom: 20px;
}

.search-bar input:first-child {
  flex: 1;
}

.method-select {
  width: 120px;
}

.topk-input {
  width: 60px;
  text-align: center;
}

.advanced-controls {
  display: flex;
  gap: 16px;
  align-items: center;
  margin-bottom: 16px;
  padding: 12px 16px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 8px;
  flex-wrap: wrap;
}

.slider-control {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 1;
  min-width: 200px;
}

.slider-label {
  font-size: 12px;
  color: var(--text-muted);
  white-space: nowrap;
  min-width: 80px;
}

.slider-input {
  flex: 1;
  min-width: 80px;
}

.results-info {
  font-size: 13px;
  color: var(--text-muted);
  margin-bottom: 12px;
}

.results-meta {
  margin-left: 12px;
  font-size: 12px;
  color: var(--text-muted);
  background: var(--surface);
  padding: 2px 6px;
  border-radius: 3px;
}

.results-list {
  display: grid;
  gap: 12px;
}

.result-card {
  padding: 16px;
}

.result-header {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 8px;
  font-size: 13px;
  flex-wrap: wrap;
}

.result-rank {
  font-weight: 700;
  color: var(--primary);
}

.result-source {
  color: var(--text-muted);
}

.result-scores {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
  margin-left: auto;
}

.score-tag {
  font-size: 11px;
  color: var(--text-muted);
  background: var(--surface);
  padding: 2px 6px;
  border-radius: 3px;
}

.score-tag.combined {
  color: var(--primary);
  font-weight: 600;
}

.result-score {
  margin-left: auto;
  color: var(--text-muted);
}

.result-content {
  font-size: 14px;
  line-height: 1.7;
  white-space: pre-wrap;
}

.btn-meta-toggle {
  background: none;
  border: none;
  cursor: pointer;
  color: var(--text-muted);
  font-size: 12px;
  padding: 2px 4px;
  margin-left: 4px;
  border-radius: 3px;
}

.btn-meta-toggle:hover {
  background: var(--surface);
  color: var(--text);
}

.result-meta {
  margin-top: 16px;
  border-collapse: collapse;
  width: 100%;
  font-size: 12px;
}

.result-meta tr:not(:last-child) td {
  border-bottom: 1px solid var(--border);
}

.meta-key {
  font-weight: 600;
  color: var(--text-muted);
  white-space: nowrap;
  padding: 6px 16px 6px 12px;
  background: var(--surface);
  border-right: 1px solid var(--border);
}

.meta-val {
  color: var(--text);
  word-break: break-all;
  padding: 6px 12px;
  background: var(--surface);
}

/* Agent Chat */
.chat-section {
  display: flex;
  flex-direction: column;
  height: calc(100vh - 140px);
}

.chat-messages {
  flex: 1;
  overflow-y: auto;
  padding: 8px 0;
}

.empty-chat {
  color: var(--text-muted);
  text-align: center;
  padding: 60px 20px;
}

.chat-bubble {
  max-width: 85%;
  padding: 12px 16px;
  border-radius: 12px;
  margin-bottom: 12px;
  font-size: 14px;
  line-height: 1.6;
}

.chat-bubble.user {
  background: var(--primary);
  color: white;
  margin-left: auto;
  border-bottom-right-radius: 4px;
}

.chat-bubble.assistant {
  background: var(--surface);
  border: 1px solid var(--border);
  border-bottom-left-radius: 4px;
}

.bubble-role {
  font-size: 11px;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.5px;
  margin-bottom: 4px;
  opacity: 0.7;
}

.bubble-text :deep(p) {
  margin-bottom: 8px;
}

.bubble-text :deep(p:last-child) {
  margin-bottom: 0;
}

.bubble-text :deep(code) {
  background: var(--surface-alt);
  padding: 1px 4px;
  border-radius: 3px;
  font-size: 13px;
}

.bubble-meta {
  font-size: 11px;
  color: var(--text-muted);
  margin-top: 4px;
}

.chat-input-bar {
  display: flex;
  gap: 8px;
  align-items: center;
  padding-top: 12px;
  border-top: 1px solid var(--border);
}

.chat-input-bar input[type="text"],
.chat-input-bar input:not([type]) {
  flex: 1;
}

.model-select {
  width: 160px;
  font-size: 12px;
}

.context-toggle {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 12px;
  color: var(--text-muted);
  white-space: nowrap;
  cursor: pointer;
}

.context-toggle input {
  width: auto;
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
</style>

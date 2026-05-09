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
    <div v-if="mode === 'rag'" class="search-section">
      <div class="search-bar">
        <input
          v-model="ragQuery"
          placeholder="Search policy documents…"
          @keydown.enter="onSearch"
        />
        <select v-model="searchMethod" class="method-select">
          <option value="hybrid">Hybrid</option>
          <option value="vector">Vector</option>
          <option value="keyword">Keyword</option>
        </select>
        <input
          type="number"
          v-model.number="topK"
          min="1"
          max="20"
          class="topk-input"
          title="Top K"
        />
        <button class="btn-primary" @click="onSearch" :disabled="!ragQuery || searching">
          <span v-if="searching" class="spinner"></span>
          {{ searching ? '' : 'Search' }}
        </button>
      </div>

      <!-- Results -->
      <div v-if="searchError" class="error-msg">{{ searchError }}</div>
      <div v-if="searchResults" class="results-info">
        {{ searchResults.num_results }} results in {{ searchResults.elapsed_seconds }}s
      </div>
      <div v-if="searchResults" class="results-list">
        <div v-for="(r, i) in searchResults.results" :key="i" class="card result-card">
          <div class="result-header">
            <span class="result-rank">#{{ i + 1 }}</span>
            <span class="result-source">{{ r.source || 'Unknown' }}</span>
            <span class="result-score" v-if="r.score != null">
              Score: {{ r.score.toFixed(4) }}
            </span>
          </div>
          <p class="result-content">{{ r.content }}</p>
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
        <label class="context-toggle">
          <input type="checkbox" v-model="useContext" />
          Use RAG context
        </label>
        <input
          v-model="chatInput"
          placeholder="Ask the agent…"
          @keydown.enter="onChat"
        />
        <button class="btn-primary" @click="onChat" :disabled="!chatInput || agentThinking">
          Send
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, nextTick } from 'vue'
import { queryDocuments, agentChat } from '../api.js'
import { marked } from 'marked'

const props = defineProps({ id: String })

// Mode
const mode = ref('rag')

// RAG
const ragQuery = ref('')
const searchMethod = ref('hybrid')
const topK = ref(5)
const searching = ref(false)
const searchResults = ref(null)
const searchError = ref('')

// Agent
const chatMessages = ref([])
const chatInput = ref('')
const agentThinking = ref(false)
const useContext = ref(true)
const chatContainer = ref(null)

function renderMarkdown(text) {
  return marked.parse(text || '')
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
    const res = await agentChat(props.id, {
      message: text,
      use_context: useContext.value,
    })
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

.results-info {
  font-size: 13px;
  color: var(--text-muted);
  margin-bottom: 12px;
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
}

.result-rank {
  font-weight: 700;
  color: var(--primary);
}

.result-source {
  color: var(--text-muted);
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

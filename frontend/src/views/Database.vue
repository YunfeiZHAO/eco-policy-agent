<template>
  <div>
    <div class="page-header">
      <div>
        <router-link to="/" class="back-link">← Databases</router-link>
        <h2>{{ db?.name || id }}</h2>
      </div>
    </div>

    <div v-if="error" class="error-msg">{{ error }}</div>

    <!-- Info card -->
    <div class="card info-card" v-if="db">
      <div class="info-grid">
        <div><span class="label">Embedding</span><span>{{ db.embedding_model }}</span></div>
        <div><span class="label">Chunking</span><span>{{ db.chunking_strategy }}</span></div>
        <div><span class="label">Chunk Size</span><span>{{ db.chunk_size }}</span></div>
        <div><span class="label">Documents</span><span>{{ db.document_count || 0 }}</span></div>
      </div>
    </div>

    <!-- Upload -->
    <div class="card upload-section">
      <h3>Upload PDFs</h3>
      <div class="upload-area" @dragover.prevent @drop.prevent="onDrop">
        <input type="file" ref="fileInput" multiple accept=".pdf" @change="onFileSelect" hidden />
        <p>Drag PDFs here or <a href="#" @click.prevent="$refs.fileInput.click()">browse</a></p>
        <div v-if="selectedFiles.length" class="file-list">
          <div v-for="f in selectedFiles" :key="f.name" class="file-item">
            📄 {{ f.name }} <span class="file-size">({{ (f.size / 1024).toFixed(0) }} KB)</span>
          </div>
        </div>
        <button
          v-if="selectedFiles.length"
          class="btn-primary"
          @click="onUpload"
          :disabled="uploading"
        >
          <span v-if="uploading" class="spinner"></span>
          {{ uploading ? 'Indexing…' : `Index ${selectedFiles.length} file(s)` }}
        </button>
      </div>
      <div v-if="uploadMsg" class="success-msg">{{ uploadMsg }}</div>
    </div>

    <!-- Stats -->
    <div class="card" v-if="stats">
      <h3>Pipeline Stats</h3>
      <pre class="stats-pre">{{ JSON.stringify(stats, null, 2) }}</pre>
    </div>

    <!-- Documents -->
    <div class="card" v-if="documents.length">
      <h3>Indexed Documents</h3>
      <table class="doc-table">
        <thead>
          <tr>
            <th>Source</th>
            <th>Title</th>
            <th>Chunks</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="doc in documents" :key="doc.source">
            <td class="source-cell" :title="doc.source">{{ shortSource(doc.source) }}</td>
            <td>{{ doc.document_title || '—' }}</td>
            <td>{{ doc.chunk_count }}</td>
            <td>
              <button class="btn-ghost btn-sm" @click="toggleChunks(doc.source)">
                {{ expandedDoc === doc.source ? 'Hide' : 'View' }}
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- Chunk viewer -->
    <div class="card" v-if="expandedDoc">
      <div class="chunk-header">
        <h3>Chunks — {{ shortSource(expandedDoc) }}</h3>
        <span class="text-muted">{{ chunkData.total }} total</span>
      </div>
      <div v-if="chunksLoading" class="loading"><span class="spinner"></span> Loading chunks…</div>
      <div v-else>
        <div v-for="chunk in chunkData.chunks" :key="chunk.id" class="chunk-card">
          <div class="chunk-meta">
            <span class="badge badge-success">{{ chunk.id }}</span>
            <span v-if="chunk.metadata.section_title" class="badge badge-warning">{{ chunk.metadata.section_title }}</span>
            <span v-if="chunk.metadata.page_num" class="text-muted">p.{{ chunk.metadata.page_num }}</span>
            <span v-if="chunk.metadata.word_count" class="text-muted">{{ chunk.metadata.word_count }} words</span>
          </div>
          <pre class="chunk-content">{{ chunk.content }}</pre>
        </div>
        <div class="chunk-pagination" v-if="chunkData.total > chunkData.limit">
          <button class="btn-ghost btn-sm" :disabled="chunkData.offset === 0" @click="loadChunks(expandedDoc, chunkData.offset - chunkData.limit)">← Prev</button>
          <span class="text-muted">{{ chunkData.offset + 1 }}–{{ Math.min(chunkData.offset + chunkData.limit, chunkData.total) }} of {{ chunkData.total }}</span>
          <button class="btn-ghost btn-sm" :disabled="chunkData.offset + chunkData.limit >= chunkData.total" @click="loadChunks(expandedDoc, chunkData.offset + chunkData.limit)">Next →</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { getDatabase, getDatabaseStats, indexDocuments, listDocuments, listChunks } from '../api.js'

const props = defineProps({ id: String })

const db = ref(null)
const stats = ref(null)
const error = ref('')
const selectedFiles = ref([])
const uploading = ref(false)
const uploadMsg = ref('')
const documents = ref([])
const expandedDoc = ref(null)
const chunkData = ref({ chunks: [], total: 0, offset: 0, limit: 50 })
const chunksLoading = ref(false)

async function load() {
  try {
    db.value = await getDatabase(props.id)
    stats.value = await getDatabaseStats(props.id)
    documents.value = await listDocuments(props.id)
  } catch (e) {
    error.value = e.message
  }
}

function shortSource(source) {
  if (!source) return 'unknown'
  // Strip UUID prefix from uploaded filenames (e.g. "abc123_treaty.pdf" → "treaty.pdf")
  const name = source.split('/').pop()
  return name.replace(/^[0-9a-f]{32}_/, '') || name
}

async function toggleChunks(source) {
  if (expandedDoc.value === source) {
    expandedDoc.value = null
    return
  }
  await loadChunks(source, 0)
}

async function loadChunks(source, offset) {
  chunksLoading.value = true
  expandedDoc.value = source
  try {
    chunkData.value = await listChunks(props.id, source, offset)
  } catch (e) {
    error.value = e.message
  } finally {
    chunksLoading.value = false
  }
}

function onFileSelect(e) {
  selectedFiles.value = Array.from(e.target.files)
}

function onDrop(e) {
  selectedFiles.value = Array.from(e.dataTransfer.files).filter((f) =>
    f.name.toLowerCase().endsWith('.pdf')
  )
}

async function onUpload() {
  uploading.value = true
  uploadMsg.value = ''
  error.value = ''
  try {
    const result = await indexDocuments(props.id, selectedFiles.value)
    uploadMsg.value = `Indexed ${result.documents_indexed ?? ''} documents successfully.`
    selectedFiles.value = []
    stats.value = await getDatabaseStats(props.id)
    db.value = await getDatabase(props.id)
    documents.value = await listDocuments(props.id)
  } catch (e) {
    error.value = e.message
  } finally {
    uploading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.page-header {
  margin-bottom: 24px;
}

.back-link {
  font-size: 13px;
  color: var(--text-muted);
}

.info-card {
  margin-bottom: 20px;
}

.info-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 16px;
}

.info-grid div {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.label {
  font-size: 12px;
  color: var(--text-muted);
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

.upload-section {
  margin-bottom: 20px;
}

.upload-section h3 {
  margin-bottom: 12px;
}

.upload-area {
  border: 2px dashed var(--border);
  border-radius: 8px;
  padding: 24px;
  text-align: center;
  color: var(--text-muted);
}

.file-list {
  margin: 12px 0;
  text-align: left;
}

.file-item {
  font-size: 13px;
  padding: 4px 0;
}

.file-size {
  color: var(--text-muted);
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
  margin-top: 12px;
  font-size: 14px;
}

.stats-pre {
  background: var(--surface-alt);
  padding: 12px;
  border-radius: 6px;
  font-size: 13px;
  overflow-x: auto;
  margin-top: 12px;
}

.doc-table {
  width: 100%;
  border-collapse: collapse;
  margin-top: 12px;
  font-size: 14px;
}

.doc-table th {
  text-align: left;
  padding: 8px 10px;
  border-bottom: 2px solid var(--border);
  font-size: 12px;
  text-transform: uppercase;
  color: var(--text-muted);
  letter-spacing: 0.5px;
}

.doc-table td {
  padding: 8px 10px;
  border-bottom: 1px solid var(--border);
}

.source-cell {
  max-width: 250px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.chunk-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.chunk-card {
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 12px;
  margin-top: 10px;
}

.chunk-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
  flex-wrap: wrap;
}

.chunk-content {
  background: var(--surface-alt);
  padding: 10px;
  border-radius: 4px;
  font-size: 13px;
  white-space: pre-wrap;
  word-break: break-word;
  max-height: 200px;
  overflow-y: auto;
  margin: 0;
}

.chunk-pagination {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  margin-top: 14px;
}

.text-muted {
  color: var(--text-muted);
  font-size: 13px;
}
</style>

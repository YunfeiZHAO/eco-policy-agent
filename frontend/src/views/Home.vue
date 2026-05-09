<template>
  <div>
    <div class="page-header">
      <h2>Databases</h2>
      <button class="btn-primary" @click="showCreate = !showCreate">
        {{ showCreate ? 'Cancel' : '+ New Database' }}
      </button>
    </div>

    <!-- Create form -->
    <div v-if="showCreate" class="card create-form">
      <h3>Create Database</h3>
      <div class="form-grid">
        <div class="field">
          <label>Name</label>
          <input v-model="form.name" placeholder="e.g. australia-policy" />
        </div>
        <div class="field">
          <label>Description</label>
          <input v-model="form.description" placeholder="Optional description" />
        </div>
        <div class="field">
          <label>Embedding Model</label>
          <select v-model="form.embedding_model">
            <option value="all-MiniLM-L6-v2">MiniLM-L6 (fast, 80 MB)</option>
            <option value="all-mpnet-base-v2">MPNet-Base (higher quality)</option>
            <option value="paraphrase-multilingual-MiniLM-L12-v2">Multilingual MiniLM</option>
          </select>
        </div>
        <div class="field">
          <label>Chunking Strategy</label>
          <select v-model="form.chunking_strategy">
            <option value="hierarchical">Hierarchical</option>
            <option value="fixed_size">Fixed Size</option>
            <option value="semantic">Semantic</option>
            <option value="hybrid">Hybrid</option>
          </select>
        </div>
        <div class="field">
          <label>Chunk Size</label>
          <input type="number" v-model.number="form.chunk_size" />
        </div>
        <div class="field">
          <label>Chunk Overlap</label>
          <input type="number" v-model.number="form.chunk_overlap" />
        </div>
      </div>
      <div class="form-actions">
        <button class="btn-primary" @click="onCreate" :disabled="!form.name || creating">
          <span v-if="creating" class="spinner"></span>
          {{ creating ? 'Creating…' : 'Create' }}
        </button>
      </div>
    </div>

    <!-- Error -->
    <div v-if="error" class="error-msg">{{ error }}</div>

    <!-- Loading -->
    <div v-if="loading" class="loading"><span class="spinner"></span> Loading databases…</div>

    <!-- Database list -->
    <div v-else class="db-grid">
      <div v-for="db in databases" :key="db.db_id" class="card db-card">
        <div class="db-card-header">
          <h3>{{ db.name }}</h3>
          <button class="btn-danger btn-sm" @click="onDelete(db.db_id)" title="Delete">✕</button>
        </div>
        <p v-if="db.description" class="db-desc">{{ db.description }}</p>
        <div class="db-meta">
          <span class="badge badge-success">{{ db.embedding_model }}</span>
          <span class="badge badge-warning">{{ db.chunking_strategy }}</span>
          <span class="meta-text">{{ db.document_count || 0 }} docs</span>
        </div>
        <div class="db-actions">
          <router-link :to="`/database/${db.db_id}`" class="btn-ghost">Manage</router-link>
          <router-link :to="`/ask/${db.db_id}`" class="btn-primary">Ask</router-link>
        </div>
      </div>
      <div v-if="databases.length === 0" class="empty-state">
        No databases yet. Create one to get started.
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { listDatabases, createDatabase, deleteDatabase } from '../api.js'

const databases = ref([])
const loading = ref(true)
const error = ref('')
const showCreate = ref(false)
const creating = ref(false)

const form = ref({
  name: '',
  description: '',
  embedding_model: 'all-MiniLM-L6-v2',
  chunking_strategy: 'hierarchical',
  chunk_size: 512,
  chunk_overlap: 50,
  use_enhanced: true,
})

async function load() {
  loading.value = true
  error.value = ''
  try {
    databases.value = await listDatabases()
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}

async function onCreate() {
  creating.value = true
  error.value = ''
  try {
    await createDatabase(form.value)
    showCreate.value = false
    form.value.name = ''
    form.value.description = ''
    await load()
  } catch (e) {
    error.value = e.message
  } finally {
    creating.value = false
  }
}

async function onDelete(id) {
  if (!confirm('Delete this database? This cannot be undone.')) return
  try {
    await deleteDatabase(id)
    await load()
  } catch (e) {
    error.value = e.message
  }
}

onMounted(load)
</script>

<style scoped>
.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 24px;
}

.create-form {
  margin-bottom: 24px;
}

.create-form h3 {
  margin-bottom: 16px;
}

.form-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
  margin-bottom: 16px;
}

.field label {
  display: block;
  font-size: 13px;
  color: var(--text-muted);
  margin-bottom: 4px;
}

.form-actions {
  display: flex;
  justify-content: flex-end;
}

.db-grid {
  display: grid;
  gap: 16px;
}

.db-card-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
}

.db-card-header h3 {
  font-size: 16px;
}

.btn-sm {
  padding: 4px 8px;
  font-size: 12px;
}

.db-desc {
  color: var(--text-muted);
  font-size: 13px;
  margin: 6px 0;
}

.db-meta {
  display: flex;
  gap: 8px;
  align-items: center;
  margin: 12px 0;
}

.meta-text {
  font-size: 12px;
  color: var(--text-muted);
}

.db-actions {
  display: flex;
  gap: 8px;
  justify-content: flex-end;
}

.db-actions a {
  padding: 6px 14px;
  border-radius: 6px;
  font-size: 13px;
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

.loading {
  color: var(--text-muted);
  display: flex;
  align-items: center;
  gap: 8px;
}

.empty-state {
  color: var(--text-muted);
  text-align: center;
  padding: 40px;
}
</style>

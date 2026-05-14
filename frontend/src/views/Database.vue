<template>
  <div>
    <n-space align="center" style="margin-bottom: 24px">
      <n-button text @click="router.push('/')">← Databases</n-button>
      <n-text tag="h2" style="font-size: 22px; font-weight: 600">{{ db?.name || id }}</n-text>
    </n-space>

    <n-alert v-if="error" type="error" style="margin-bottom: 16px">{{ error }}</n-alert>

    <n-card v-if="db" title="Manage Database" size="small" style="margin-bottom: 20px">
      <n-grid :cols="2" :x-gap="16" :y-gap="16">
        <n-gi :span="2">
          <n-form-item label="Description">
            <n-input v-model:value="editForm.description" type="textarea" :rows="2" placeholder="Optional description" />
          </n-form-item>
        </n-gi>
        <n-gi>
          <n-form-item label="Chunking Strategy">
            <n-select v-model:value="editForm.chunking_strategy" :options="chunkingOptions" />
          </n-form-item>
        </n-gi>
        <n-gi>
          <n-form-item label="Embedding Model">
            <n-select v-model:value="editForm.embedding_model" :options="embeddingOptions" />
          </n-form-item>
        </n-gi>
        <n-gi>
          <n-form-item label="Chunk Size">
            <n-input-number v-model:value="editForm.chunk_size" :min="64" :max="4096" style="width: 100%" />
          </n-form-item>
        </n-gi>
        <n-gi>
          <n-form-item label="Chunk Overlap">
            <n-input-number v-model:value="editForm.chunk_overlap" :min="0" :max="1024" style="width: 100%" />
          </n-form-item>
        </n-gi>
      </n-grid>
      <n-space justify="space-between" style="margin-top: 12px">
        <n-text depth="3" style="font-size: 12px">
          Updating these settings affects future retrieval/indexing. Re-index if you want all chunks to reflect the new slicing strategy.
        </n-text>
        <n-button type="primary" :loading="savingConfig" @click="onSaveConfig">Save Settings</n-button>
      </n-space>
    </n-card>

    <n-card title="Upload PDFs" size="small" style="margin-bottom: 20px">
      <n-upload
        multiple
        accept=".pdf"
        :default-upload="false"
        @change="onUploadChange"
        :file-list="fileList"
      >
        <n-upload-dragger>
          <n-text depth="3">Drag PDFs here or click to browse</n-text>
        </n-upload-dragger>
      </n-upload>
      <n-space justify="space-between" align="center" style="margin-top: 12px">
        <n-text depth="3" style="font-size: 12px">
          {{ fileList.length ? `${fileList.length} file(s) ready to index` : 'Upload new PDFs to extend this database.' }}
        </n-text>
        <n-space>
          <n-button v-if="documents.length" quaternary @click="router.push(`/ask/${id}`)">Go To Ask</n-button>
          <n-button
            v-if="fileList.length"
            type="primary"
            :loading="uploading"
            @click="onUpload"
          >
            Index {{ fileList.length }} file(s)
          </n-button>
        </n-space>
      </n-space>
      <n-alert v-if="uploadMsg" type="success" style="margin-top: 12px">{{ uploadMsg }}</n-alert>
      <n-space v-if="uploadDone" justify="end" style="margin-top: 12px">
        <n-button type="primary" @click="router.push(`/ask/${id}`)">Continue To Ask</n-button>
      </n-space>
    </n-card>

    <n-card v-if="stats" title="Pipeline Stats" size="small" style="margin-bottom: 20px">
      <n-code :code="JSON.stringify(stats, null, 2)" language="json" />
    </n-card>

    <n-card v-if="documents.length" title="Indexed Documents" size="small" style="margin-bottom: 20px">
      <n-data-table :columns="docColumns" :data="documents" :bordered="false" size="small" />
    </n-card>

    <n-card v-if="expandedDoc" size="small">
      <template #header>
        <n-space justify="space-between" align="center">
          <n-text strong>Chunks — {{ shortSource(expandedDoc) }}</n-text>
          <n-text depth="3">{{ chunkData.total }} total</n-text>
        </n-space>
      </template>
      <n-spin v-if="chunksLoading" />
      <template v-else>
        <n-space vertical :size="10">
          <n-card v-for="chunk in chunkData.chunks" :key="chunk.id" size="small">
            <n-space size="small" style="margin-bottom: 8px">
              <n-tag type="success" size="small">{{ chunk.id }}</n-tag>
              <n-tag v-if="chunk.metadata.section_title" type="warning" size="small">
                {{ chunk.metadata.section_title }}
              </n-tag>
              <n-text v-if="chunk.metadata.page_num" depth="3" style="font-size: 12px">
                p.{{ chunk.metadata.page_num }}
              </n-text>
              <n-text v-if="chunk.metadata.word_count" depth="3" style="font-size: 12px">
                {{ chunk.metadata.word_count }} words
              </n-text>
            </n-space>
            <n-code :code="chunk.content" />
          </n-card>
        </n-space>
        <n-space v-if="chunkData.total > chunkData.limit" justify="center" style="margin-top: 14px">
          <n-button size="small" :disabled="chunkData.offset === 0" @click="loadChunks(expandedDoc, chunkData.offset - chunkData.limit)">← Prev</n-button>
          <n-text depth="3">{{ chunkData.offset + 1 }}–{{ Math.min(chunkData.offset + chunkData.limit, chunkData.total) }} of {{ chunkData.total }}</n-text>
          <n-button size="small" :disabled="chunkData.offset + chunkData.limit >= chunkData.total" @click="loadChunks(expandedDoc, chunkData.offset + chunkData.limit)">Next →</n-button>
        </n-space>
      </template>
    </n-card>
  </div>
</template>

<script setup>
import { ref, onMounted, h } from 'vue'
import { useRouter } from 'vue-router'
import { getDatabase, updateDatabase, getDatabaseStats, indexDocuments, listDocuments, listChunks } from '../api.js'
import { NButton } from 'naive-ui'

const router = useRouter()
const message = useMessage()
const props = defineProps({ id: String })

const db = ref(null)
const stats = ref(null)
const error = ref('')
const fileList = ref([])
const uploading = ref(false)
const savingConfig = ref(false)
const uploadMsg = ref('')
const uploadDone = ref(false)
const documents = ref([])
const expandedDoc = ref(null)
const chunkData = ref({ chunks: [], total: 0, offset: 0, limit: 50 })
const chunksLoading = ref(false)
const editForm = ref({
  embedding_model: 'all-MiniLM-L6-v2',
  chunking_strategy: 'hierarchical',
  chunk_size: 512,
  chunk_overlap: 50,
  description: '',
})

const embeddingOptions = [
  { label: 'MiniLM-L6 (fast, 80 MB)', value: 'all-MiniLM-L6-v2' },
  { label: 'MPNet-Base (higher quality)', value: 'all-mpnet-base-v2' },
  { label: 'Multilingual MiniLM', value: 'paraphrase-multilingual-MiniLM-L12-v2' },
]

const chunkingOptions = [
  { label: 'Hierarchical', value: 'hierarchical' },
  { label: 'Fixed Size', value: 'fixed_size' },
  { label: 'Semantic', value: 'semantic' },
  { label: 'Hybrid', value: 'hybrid' },
]

const docColumns = [
  {
    title: 'Source',
    key: 'source',
    ellipsis: { tooltip: true },
    render: (row) => shortSource(row.source),
  },
  {
    title: 'Title',
    key: 'document_title',
    render: (row) => row.document_title || '—',
  },
  {
    title: 'Chunks',
    key: 'chunk_count',
    width: 80,
  },
  {
    title: '',
    key: 'actions',
    width: 80,
    render: (row) =>
      h(
        NButton,
        { text: true, size: 'small', onClick: () => toggleChunks(row.source) },
        { default: () => (expandedDoc.value === row.source ? 'Hide' : 'View') }
      ),
  },
]

async function load() {
  try {
    db.value = await getDatabase(props.id)
    editForm.value = {
      embedding_model: db.value.embedding_model,
      chunking_strategy: db.value.chunking_strategy,
      chunk_size: db.value.chunk_size,
      chunk_overlap: db.value.chunk_overlap,
      description: db.value.description || '',
    }
    stats.value = await getDatabaseStats(props.id)
    documents.value = await listDocuments(props.id)
  } catch (e) {
    error.value = e.message
  }
}

function shortSource(source) {
  if (!source) return 'unknown'
  const name = source.split('/').pop()
  return name.replace(/^[0-9a-f]{32}_/, '') || name
}

async function onSaveConfig() {
  savingConfig.value = true
  error.value = ''
  try {
    db.value = await updateDatabase(props.id, editForm.value)
    stats.value = await getDatabaseStats(props.id)
    message.success('Database settings updated')
  } catch (e) {
    error.value = e.message
  } finally {
    savingConfig.value = false
  }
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

function onUploadChange({ fileList: fl }) {
  fileList.value = fl
}

async function onUpload() {
  uploading.value = true
  uploadMsg.value = ''
  uploadDone.value = false
  error.value = ''
  try {
    const files = fileList.value.map((f) => f.file).filter(Boolean)
    await indexDocuments(props.id, files)
    uploadMsg.value = 'Documents indexed successfully.'
    uploadDone.value = true
    fileList.value = []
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

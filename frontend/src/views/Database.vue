<template>
  <div>
    <n-text tag="h2" style="font-size: 22px; font-weight: 600; margin-bottom: 24px; display: block">Manage</n-text>

    <n-alert v-if="error" type="error" style="margin-bottom: 16px">{{ error }}</n-alert>

    <!-- Info card -->
    <n-card v-if="db" title="Info" size="small" style="margin-bottom: 20px">
      <n-grid :cols="4" :x-gap="16">
        <n-gi>
          <n-text depth="3" style="font-size: 12px; text-transform: uppercase">Embedding</n-text>
          <div>{{ db.embedding_model }}</div>
        </n-gi>
        <n-gi>
          <n-text depth="3" style="font-size: 12px; text-transform: uppercase">Chunking</n-text>
          <div>{{ db.chunking_strategy }}</div>
        </n-gi>
        <n-gi>
          <n-text depth="3" style="font-size: 12px; text-transform: uppercase">Chunk Size</n-text>
          <div>{{ db.chunk_size }}</div>
        </n-gi>
        <n-gi>
          <n-text depth="3" style="font-size: 12px; text-transform: uppercase">Documents</n-text>
          <div>{{ db.document_count || 0 }}</div>
        </n-gi>
      </n-grid>
    </n-card>

    <!-- Upload -->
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
      <n-button
        v-if="fileList.length"
        type="primary"
        style="margin-top: 12px"
        :loading="uploading"
        @click="onUpload"
      >
        Index {{ fileList.length }} file(s)
      </n-button>
      <n-alert v-if="uploadMsg" type="success" style="margin-top: 12px">{{ uploadMsg }}</n-alert>
    </n-card>

    <!-- Stats -->
    <n-card v-if="stats" title="Pipeline Stats" size="small" style="margin-bottom: 20px">
      <!-- Overview -->
      <n-grid :cols="3" :x-gap="16" style="margin-bottom: 16px">
        <n-gi>
          <n-statistic label="Indexed Documents" :value="stats.indexed_documents ?? '—'" />
        </n-gi>
        <n-gi>
          <n-statistic label="Vector Chunks" :value="stats.vector_store?.count ?? '—'" />
        </n-gi>
        <n-gi>
          <n-statistic label="BM25 Documents" :value="stats.bm25_index?.num_documents ?? '—'" />
        </n-gi>
      </n-grid>

      <!-- BM25 params -->
      <template v-if="stats.bm25_index?.indexed">
        <n-divider title-placement="left" style="margin: 8px 0; font-size: 12px">BM25 Index</n-divider>
        <n-descriptions :columns="3" size="small" label-placement="left">
          <n-descriptions-item label="Avg doc length">
            {{ stats.bm25_index.avg_doc_length?.toFixed(1) }}
          </n-descriptions-item>
          <n-descriptions-item label="k1">{{ stats.bm25_index.k1 }}</n-descriptions-item>
          <n-descriptions-item label="b">{{ stats.bm25_index.b }}</n-descriptions-item>
        </n-descriptions>
      </template>

      <!-- Enhanced features -->
      <template v-if="stats.features">
        <n-divider title-placement="left" style="margin: 8px 0; font-size: 12px">Features</n-divider>
        <n-space size="small" style="flex-wrap: wrap">
          <n-tag v-for="(val, key) in stats.features" :key="key"
            size="small"
            :type="val === true ? 'success' : val === false ? 'default' : 'info'"
            :bordered="false"
          >
            {{ key.replace(/_/g, ' ') }}{{ typeof val === 'string' ? ': ' + val : (val === false ? ' ✕' : '') }}
          </n-tag>
        </n-space>
      </template>

      <!-- Cache -->
      <template v-if="stats.cache">
        <n-divider title-placement="left" style="margin: 8px 0; font-size: 12px">Cache</n-divider>
        <n-descriptions :columns="3" size="small" label-placement="left">
          <n-descriptions-item v-for="(val, key) in stats.cache" :key="key" :label="key.replace(/_/g, ' ')">
            {{ val }}
          </n-descriptions-item>
        </n-descriptions>
      </template>
    </n-card>

    <!-- Documents -->
    <n-card v-if="documents.length" title="Indexed Documents" size="small" style="margin-bottom: 20px">
      <n-data-table
        :columns="docColumns"
        :data="documents"
        :bordered="false"
        size="small"
      />
    </n-card>

    <!-- Chunk viewer -->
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
import { getDatabase, getDatabaseStats, indexDocuments, listDocuments, listChunks } from '../api.js'
import { NButton, NText } from 'naive-ui'

const router = useRouter()
const props = defineProps({ id: String })

const db = ref(null)
const stats = ref(null)
const error = ref('')
const fileList = ref([])
const uploading = ref(false)
const uploadMsg = ref('')
const documents = ref([])
const expandedDoc = ref(null)
const chunkData = ref({ chunks: [], total: 0, offset: 0, limit: 50 })
const chunksLoading = ref(false)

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
  error.value = ''
  try {
    const files = fileList.value.map((f) => f.file)
    await indexDocuments(props.id, files)
    uploadMsg.value = 'Documents indexed successfully.'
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

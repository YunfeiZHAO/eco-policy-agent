<template>
  <div>
    <n-space justify="space-between" align="center" style="margin-bottom: 24px">
      <n-text tag="h2" style="font-size: 22px; font-weight: 600; margin: 0">Databases</n-text>
      <n-button type="primary" @click="showCreate = !showCreate">
        {{ showCreate ? 'Cancel' : '+ New Database' }}
      </n-button>
    </n-space>

    <n-card v-if="showCreate" title="Create And Upload" style="margin-bottom: 24px">
      <n-grid :cols="2" :x-gap="16" :y-gap="16">
        <n-gi :span="2">
          <n-form-item label="Name">
            <n-input v-model:value="form.name" placeholder="e.g. australia-policy" />
          </n-form-item>
        </n-gi>
        <n-gi :span="2">
          <n-form-item label="Description">
            <n-input v-model:value="form.description" type="textarea" :rows="2" placeholder="Optional description" />
          </n-form-item>
        </n-gi>
        <n-gi>
          <n-form-item label="Embedding Model">
            <n-select v-model:value="form.embedding_model" :options="embeddingOptions" />
          </n-form-item>
        </n-gi>
        <n-gi>
          <n-form-item label="Chunking Strategy">
            <n-select v-model:value="form.chunking_strategy" :options="chunkingOptions" />
          </n-form-item>
        </n-gi>
        <n-gi>
          <n-form-item label="Chunk Size">
            <n-input-number v-model:value="form.chunk_size" :min="64" :max="4096" style="width: 100%" />
          </n-form-item>
        </n-gi>
        <n-gi>
          <n-form-item label="Chunk Overlap">
            <n-input-number v-model:value="form.chunk_overlap" :min="0" :max="1024" style="width: 100%" />
          </n-form-item>
        </n-gi>
      </n-grid>

      <n-divider title-placement="left" style="margin: 8px 0 16px">Upload PDFs</n-divider>
      <n-upload
        multiple
        accept=".pdf"
        :default-upload="false"
        :file-list="fileList"
        @change="onUploadChange"
      >
        <n-upload-dragger>
          <n-text depth="3">Drag PDFs here or click to browse</n-text>
        </n-upload-dragger>
      </n-upload>

      <n-space justify="space-between" align="center" style="margin-top: 16px">
        <n-text depth="3" style="font-size: 12px">
          {{ fileList.length ? `${fileList.length} file(s) selected` : 'You can create first and upload later, but uploading now will jump directly to Ask.' }}
        </n-text>
        <n-button type="primary" :loading="creating" :disabled="!form.name" @click="onCreate">
          {{ fileList.length ? 'Create And Index' : 'Create Database' }}
        </n-button>
      </n-space>
    </n-card>

    <n-alert v-if="error" type="error" style="margin-bottom: 16px">{{ error }}</n-alert>

    <div v-if="loading" style="display: flex; justify-content: center; align-items: center; min-height: 300px">
      <n-spin size="medium" />
    </div>

    <template v-else>
      <n-empty v-if="databases.length === 0" description="No databases yet. Create one to get started." style="margin-top: 40px" />

      <n-grid :cols="1" :y-gap="16">
        <n-gi v-for="db in databases" :key="db.db_id">
          <n-card hoverable>
            <n-space justify="space-between" align="flex-start">
              <div>
                <n-text strong style="font-size: 16px">{{ db.name }}</n-text>
                <n-text v-if="db.description" depth="3" style="display: block; font-size: 13px; margin-top: 4px">
                  {{ db.description }}
                </n-text>
              </div>
              <n-button text type="error" @click="onDelete(db.db_id)" title="Delete">✕</n-button>
            </n-space>

            <n-space style="margin-top: 12px" size="small">
              <n-tag type="info" size="small">{{ db.embedding_model }}</n-tag>
              <n-tag type="warning" size="small">{{ db.chunking_strategy }}</n-tag>
              <n-text depth="3" style="font-size: 12px">{{ db.document_count || 0 }} docs</n-text>
            </n-space>

            <n-space justify="end" style="margin-top: 12px" size="small">
              <n-button quaternary size="small" @click="router.push(`/database/${db.db_id}`)">Manage</n-button>
              <n-button type="primary" size="small" @click="router.push(`/ask/${db.db_id}`)">Ask</n-button>
            </n-space>
          </n-card>
        </n-gi>
      </n-grid>

      <div v-if="refreshing" style="display: flex; align-items: center; justify-content: center; gap: 6px; margin-top: 12px; font-size: 12px; opacity: 0.6">
        <n-spin size="tiny" /> Refreshing…
      </div>
    </template>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { listDatabases, createDatabase, deleteDatabase, indexDocuments } from '../api.js'

const router = useRouter()
const message = useMessage()
const dialog = useDialog()

const databases = ref([])
const loading = ref(true)
const refreshing = ref(false)
const error = ref('')
const showCreate = ref(false)
const creating = ref(false)
const fileList = ref([])

const form = ref({
  name: '',
  description: '',
  embedding_model: 'all-MiniLM-L6-v2',
  chunking_strategy: 'hierarchical',
  chunk_size: 512,
  chunk_overlap: 50,
  use_enhanced: true,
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

async function load(silent = false) {
  if (silent) refreshing.value = true
  else loading.value = true
  error.value = ''
  try {
    databases.value = await listDatabases()
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
    refreshing.value = false
  }
}

function onUploadChange({ fileList: fl }) {
  fileList.value = fl
}

async function onCreate() {
  creating.value = true
  error.value = ''
  try {
    const db = await createDatabase(form.value)
    if (fileList.value.length) {
      const files = fileList.value.map((f) => f.file).filter(Boolean)
      await indexDocuments(db.db_id, files)
      message.success('Database created and documents indexed')
      router.push(`/ask/${db.db_id}`)
      return
    }

    showCreate.value = false
    fileList.value = []
    form.value.name = ''
    form.value.description = ''
    message.success('Database created')
    await load(true)
  } catch (e) {
    error.value = e.message
  } finally {
    creating.value = false
  }
}

async function onDelete(id) {
  dialog.warning({
    title: 'Delete Database',
    content: 'This cannot be undone. Are you sure?',
    positiveText: 'Delete',
    negativeText: 'Cancel',
    onPositiveClick: async () => {
      try {
        await deleteDatabase(id)
        message.success('Deleted')
        await load(true)
      } catch (e) {
        error.value = e.message
      }
    },
  })
}

onMounted(load)
</script>

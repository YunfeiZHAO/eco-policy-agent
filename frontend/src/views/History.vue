<template>
  <div>
    <n-space align="center" style="margin-bottom: 24px">
      <n-button text @click="router.push('/')">← Databases</n-button>
      <n-text tag="h2" style="font-size: 22px; font-weight: 600">History</n-text>
    </n-space>

    <n-alert v-if="loadError" type="error" style="margin-bottom: 16px">{{ loadError }}</n-alert>

    <!-- Filters -->
    <n-card size="small" style="margin-bottom: 16px">
      <n-space align="center" size="small" wrap>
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
      </n-space>
    </n-card>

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
        @click="toggleExpand(record.query_id)"
      >
        <n-space justify="space-between" align="flex-start">
          <div style="flex: 1; min-width: 0">
            <n-space align="center" size="small" style="margin-bottom: 4px">
              <n-tag :type="sourceType(record.source)" size="small">
                {{ record.source || 'unknown' }}
              </n-tag>
              <n-text depth="3" style="font-size: 11px">{{ formatTime(record.timestamp) }}</n-text>
              <span v-if="record.feedback_rating" class="star-display">
                <span
                  v-for="s in 5"
                  :key="s"
                  class="star"
                  :class="{ active: s <= record.feedback_rating }"
                >★</span>
              </span>
              <n-tag v-else size="small" type="default" style="font-size: 10px">unrated</n-tag>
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
          <n-button text size="small" style="flex-shrink: 0">
            {{ expanded === record.query_id ? '▲' : '▼' }}
          </n-button>
        </n-space>

        <!-- Expanded detail -->
        <div v-if="expanded === record.query_id" class="expanded-section" @click.stop>
          <n-divider style="margin: 10px 0" />

          <!-- Full answer -->
          <div v-if="record.llm_response" style="margin-bottom: 12px">
            <n-text depth="3" style="font-size: 11px; display: block; margin-bottom: 4px">Answer</n-text>
            <!-- eslint-disable-next-line vue/no-v-html -->
            <div v-html="renderMarkdown(record.llm_response)" class="answer-text" />
          </div>

          <!-- Comment -->
          <div v-if="record.feedback_comment" style="margin-bottom: 12px">
            <n-text depth="3" style="font-size: 11px; display: block; margin-bottom: 4px">Your comment</n-text>
            <n-text style="font-size: 13px; font-style: italic">{{ record.feedback_comment }}</n-text>
          </div>

          <!-- Re-rate with FeedbackWidget -->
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
import { useRouter } from 'vue-router'
import { marked } from 'marked'
import { getHistory } from '../api.js'
import FeedbackWidget from '../components/FeedbackWidget.vue'

const router = useRouter()
const props = defineProps({ id: String })

const records = ref([])
const loading = ref(true)
const loadError = ref('')
const expanded = ref(null)
const search = ref('')
const filterSource = ref(null)
const filterRating = ref(null)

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
</script>

<style scoped>
.history-card {
  cursor: pointer;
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
</style>

<template>
  <div class="feedback-widget">
    <template v-if="!submitted">
      <n-space align="center" :size="4">
        <n-text depth="3" style="font-size: 12px">Rate this answer:</n-text>
        <span
          v-for="star in 5"
          :key="star"
          class="star"
          :class="{ active: star <= (hovered || selected), selected: star <= selected }"
          @mouseenter="hovered = star"
          @mouseleave="hovered = 0"
          @click="selected = star"
        >★</span>
        <n-button
          v-if="selected > 0"
          size="tiny"
          type="primary"
          :loading="saving"
          @click="submit"
        >
          Submit
        </n-button>
        <n-button
          v-if="selected > 0"
          size="tiny"
          quaternary
          @click="cancel"
        >
          Skip
        </n-button>
      </n-space>
      <div v-if="selected > 0" style="margin-top: 6px">
        <n-input
          v-model:value="comment"
          type="textarea"
          :rows="2"
          placeholder="Optional comment…"
          size="small"
          style="font-size: 12px"
        />
      </div>
      <n-text v-if="error" type="error" style="font-size: 11px">{{ error }}</n-text>
    </template>
    <template v-else>
      <n-space align="center" :size="4">
        <span v-for="star in 5" :key="star" class="star" :class="{ selected: star <= finalRating }">★</span>
        <n-text depth="3" style="font-size: 12px">Thanks for your feedback!</n-text>
        <n-button size="tiny" quaternary @click="submitted = false">Edit</n-button>
      </n-space>
    </template>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { submitFeedback } from '../api.js'

const props = defineProps({
  dbId: { type: String, required: true },
  queryId: { type: String, required: true },
  existingRating: { type: Number, default: 0 },
})

const hovered = ref(0)
const selected = ref(props.existingRating || 0)
const finalRating = ref(props.existingRating || 0)
const comment = ref('')
const saving = ref(false)
const submitted = ref(props.existingRating > 0)
const error = ref('')

async function submit() {
  if (!selected.value) return
  saving.value = true
  error.value = ''
  try {
    await submitFeedback(props.dbId, props.queryId, selected.value, comment.value || null)
    finalRating.value = selected.value
    submitted.value = true
  } catch (e) {
    error.value = e.message
  } finally {
    saving.value = false
  }
}

function cancel() {
  selected.value = 0
  hovered.value = 0
  comment.value = ''
}
</script>

<style scoped>
.feedback-widget {
  margin-top: 6px;
  padding: 4px 0;
}

.star {
  font-size: 18px;
  cursor: pointer;
  color: #d9d9d9;
  transition: color 0.1s;
  line-height: 1;
}

.star.active {
  color: #f0a020;
}

.star.selected {
  color: #f0a020;
}
</style>

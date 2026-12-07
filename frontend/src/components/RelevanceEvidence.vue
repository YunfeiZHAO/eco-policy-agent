<template>
  <section class="relevance-evidence" aria-label="最终交给 Judge 的证据">
    <p v-if="!complete" class="evidence-note" role="status">正在筛选，完成后显示交给 Judge 的证据。</p>
    <p v-else-if="evidence === null" class="evidence-note">这条记录未保存可确认的最终证据列表。</p>
    <template v-else>
      <p class="evidence-count">最终交给 Judge 的证据：<strong>{{ evidence.length }} 段</strong></p>
      <p v-if="!evidence.length" class="evidence-note">没有可交给 Judge 的证据。</p>
      <div v-else class="evidence-list">
        <details v-for="(chunk, index) in evidence" :key="chunk.id || chunk.metadata?.chunk_id || index" class="evidence-entry">
          <summary>
            <span class="evidence-title">{{ index + 1 }}. {{ evidenceTitle(chunk, index) }}</span>
            <span class="evidence-source">{{ sourceName(chunk) }}<template v-if="evidencePages(chunk)"> · {{ evidencePages(chunk) }}</template></span>
          </summary>
          <div class="evidence-original">{{ chunk.content || '这条记录未保存证据正文。' }}</div>
        </details>
      </div>
    </template>
  </section>
</template>

<script setup>
import { computed } from 'vue'
import { finalEvidence, sourceName, evidenceTitle, evidencePages } from '../utils/resultPresentation.js'

const props = defineProps({ evaluation: Object, status: { type: String, default: 'done' } })
const complete = computed(() => ['done', 'cached'].includes(props.status))
const evidence = computed(() => finalEvidence(props.evaluation))
</script>

<style scoped>
.evidence-count { margin: 0 0 10px; font-size: 13px; }
.evidence-note { margin: 0; opacity: .7; font-size: 13px; }
.evidence-list { display: grid; gap: 6px; }
.evidence-entry { border: 1px solid rgba(128,128,128,.2); border-radius: 7px; overflow: hidden; }
summary { cursor: pointer; padding: 10px 12px; background: rgba(128,128,128,.045); }
.evidence-title { font-size: 13px; font-weight: 500; overflow-wrap: anywhere; }
.evidence-source { display: block; margin: 4px 0 0 15px; opacity: .65; font-size: 11px; overflow-wrap: anywhere; }
.evidence-original { padding: 12px; border-top: 1px solid rgba(128,128,128,.15); white-space: pre-wrap; overflow-wrap: anywhere; font-size: 13px; line-height: 1.65; }
</style>

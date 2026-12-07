<script setup>
import { computed } from 'vue'

const props = defineProps({ evaluation: { type: Object, default: () => ({}) } })
const summary = computed(() => props.evaluation.retrieval_summary)
const attempts = computed(() => props.evaluation.evidence_attempts
  ?? props.evaluation.retrieval_attempts ?? [])
function label(attempt) {
  if (attempt.kind === 'search') return `第 ${attempt.search_round} 轮正式搜索`
  if (attempt.kind === 'screening') return '全部搜索完成后的统一筛选'
  if (attempt.kind === 'context') return `第 ${attempt.context_batch} 批引用补取`
  return `历史检索／补取记录 ${attempt.attempt + 1}`
}
function stopLabel(reason) {
  return {
    evidence_sufficient: '必要补取已处理，已有足够证据。',
    context_unresolved: '部分必要原文未取得，已保留缺口和现有材料。',
    search_limit: '正式搜索已达上限，尚未解决的问题保留在记录中。',
    no_new_requests_or_queries: '没有新的有效补取请求或搜索词，结束本次处理。',
    validation_blocked_without_candidates: '没有可继续判断的候选材料，已保留校验问题。',
    search_plan_completed: '本次搜索计划已完成；不代表全协定相关条款已找全。',
    search_unavailable: '检索不可用，尚未执行的搜索已记录。',
    search_errors: '部分计划搜索失败，已有材料和失败记录已保留。',
  }[reason] || reason
}
</script>

<template>
  <div v-if="attempts.length || summary || evaluation.search_coverage" class="retrieval-progress">
    <p v-if="summary" class="counts">
      正式搜索 {{ summary.search_rounds }}/{{ summary.search_round_limit }} 轮 ·
      引用补取 {{ summary.context_batches }}<template v-if="summary.context_batch_limit != null">/{{ summary.context_batch_limit }}</template> 批<template v-if="summary.context_batch_limit == null">（按需补齐）</template> ·
      相关性评估 {{ summary.relevance_evaluations }} 次
      <template v-if="summary.screened_candidates != null"> · 新候选筛选 {{ summary.screened_candidates }} 段</template>
    </p>
    <p v-if="summary" class="note">正式搜索包含初次搜索；引用补取单独计数。新增数不包含已取得的原文。</p>
    <p v-if="summary?.context_hop_limit === 1" class="note">只执行 Relevance 对检索候选提出的一阶补取；不继续追取补回原文中的引用。1127流程先完成全部搜索，再统一筛选，最多一批补取。</p>
    <p v-if="summary?.replaced_fragments != null" class="note">
      全文替换子片段 {{ summary.replaced_fragments }} 段；同一Article在每次下游输入中仅保留一份全文。
      大结构 {{ summary.metadata_containers || 0 }} 项仅提供metadata和目录。
    </p>
    <p v-if="summary?.stop_reason" class="note">结束原因：{{ stopLabel(summary.stop_reason) }}</p>
    <p v-if="evaluation.search_coverage?.initial_search_errors?.length" class="note">首次索引搜索失败，已继续执行其他计划搜索；失败记录保留。</p>
    <p v-if="evaluation.search_coverage" class="note">
      按搜索计划扩大覆盖，不因发现支持条款提前停止；补取原文直接交给 Judge。
      尚未执行 {{ evaluation.search_coverage.unexecuted_queries?.length || 0 }} 项搜索，
      失败 {{ evaluation.search_coverage.failed_queries?.length || 0 }} 项。
    </p>
    <details v-if="evaluation.search_coverage?.query_plan?.length">
      <summary>搜索计划与覆盖记录</summary>
      <div v-for="(task, i) in evaluation.search_coverage.query_plan" :key="i" class="query">
        {{ task.method }} · {{ task.status === 'executed' ? '已执行' : task.status === 'partial' ? '部分失败，保留其他路径结果' : task.status === 'failed' ? '失败' : '未执行' }}：{{ task.query }}
      </div>
    </details>
    <div v-for="attempt in attempts" :key="attempt.attempt" class="attempt">
      <strong>{{ label(attempt) }}</strong>
      <span v-if="attempt.kind">
        返回 {{ attempt.returned_count }} 段 · 实际新增 {{ attempt.new_results }} 段 ·
        合并后 {{ attempt.num_results }} 段
      </span>
      <span v-else>候选 {{ attempt.num_results }} 段（历史统计）</span>
      <div v-if="attempt.skip_reason === 'supplement_direct_to_judges'" class="note">补取原文直接交给 Judge，不再判断相关性。</div>
      <div v-else-if="attempt.skip_reason === 'article_fulltext_upgrade'" class="note">检索返回既有候选的Article全文，已替换子片段，不再筛选。</div>
      <div v-else-if="attempt.skip_reason === 'context_lookup_without_original'" class="note">本批未返回原文，保留已有材料及补取状态，不触发相关性重评。</div>
      <div v-else-if="attempt.skip_reason === 'no_unseen_candidate'" class="note">没有尚未筛选的新候选，不重复判断旧原文。</div>
      <div v-else-if="attempt.skip_reason === 'awaiting_combined_screening'" class="note">已收集候选，等待全部搜索完成后统一筛选。</div>
      <div v-else-if="attempt.reassessed === false" class="note">正文和关联未变化，复用已有评估。</div>
      <div v-if="attempt.screened_count != null" class="note">本批筛选新候选 {{ attempt.screened_count }} 段。</div>
      <div v-for="query in attempt.queries || []" :key="query" class="query">搜索词：{{ query }}</div>
      <details v-if="attempt.requested_context?.length">
        <summary>补取请求（{{ attempt.requested_context.length }} 项）</summary>
        <div v-for="(request, index) in attempt.requested_context" :key="index" class="query">
          {{ request.target_node_id || request.reference_id || request.term || request.request_type }}：{{ request.reason }}
        </div>
      </details>
    </div>
  </div>
</template>

<style scoped>
.retrieval-progress { margin-bottom: 12px; font-size: 12px; }
.counts { margin: 0 0 5px; font-weight: 600; }
.note { color: var(--n-text-color-3); margin: 3px 0 7px; }
.attempt { border: 1px solid var(--n-border-color); border-radius: 4px; padding: 6px 8px; margin: 4px 0; }
.attempt > strong { display: block; margin-bottom: 2px; }
.query { overflow-wrap: anywhere; margin-top: 4px; }
summary { cursor: pointer; margin-top: 4px; }
</style>

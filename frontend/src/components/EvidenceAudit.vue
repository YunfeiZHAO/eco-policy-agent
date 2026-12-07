<template>
  <div class="evidence-audit">
    <details v-if="(evaluation?.article_location_reviews || result?.article_location_reviews)?.length">
      <summary>Article 定位复审信号 · 原文保留，编码不受此标记影响</summary>
      <div v-for="(item, i) in evaluation?.article_location_reviews || result?.article_location_reviews" :key="`location-review-${i}`">
        {{ item.chunk_id }}：{{ item.message }}
      </div>
    </details>
    <details v-if="evaluation?.context_hop_limit === 1 && evaluation?.unfollowed_references?.length">
      <summary>尚未读取的引用（{{ evaluation.unfollowed_references.length }} 项）</summary>
      <p>只补取一阶原文；以下引用未继续展开，是否影响编码由 Judge 判断。</p>
      <div v-for="(reference, i) in evaluation.unfollowed_references" :key="`unread-reference-${i}`" class="quotation">
        <strong>{{ reference.expression }}</strong>
        <div class="location">{{ reference.chunk_id }} → {{ reference.target_node_id || '位置未确定' }}</div>
        <p>{{ reference.status === 'first_hop_unresolved' ? 'Relevance 已请求，但本次补取未取得原文。' : reference.status === 'beyond_first_hop' ? '补取原文中的后续引用，未继续补取。' : 'Relevance 未请求读取的引用。' }}</p>
      </div>
    </details>
    <details v-if="evaluation?.unread_container_bodies?.length" open>
      <summary>大结构正文未读取 · 仅提供metadata及目录</summary>
      <div v-for="(item, i) in evaluation.unread_container_bodies" :key="`container-${i}`" class="review">
        <strong>{{ item.heading }}</strong>
        <p>{{ item.message }}</p>
      </div>
    </details>
    <details v-if="(result?.delivery_gaps || evaluation?.delivery_gaps)?.length" open>
      <summary>输出缺口 · 保留已有判断，未要求重答</summary>
      <div v-for="(gap, i) in result?.delivery_gaps || evaluation?.delivery_gaps" :key="`delivery-${i}`" class="review">
        <strong>{{ gap.stage }}<template v-if="gap.field && gap.field !== '$'"> · {{ gap.field }}</template></strong>
        <p>{{ gap.message }}</p>
        <div v-if="gap.chunk_id" class="location">{{ gap.chunk_id }}</div>
      </div>
    </details>
    <div v-if="needsReview" class="review">
      <strong>{{ result.assigned_code != null ? `编码 ${result.assigned_code} · 待人工复核` : '待人工复核 · 编码暂空' }}</strong>
      <div v-if="result.review_kind === 'citation_validation'">原文引用或范围判断需要核对。</div>
      <div v-else-if="result.review_kind === 'reference_context'">主文已有编码依据，已保留编码；补充引用或外部材料的影响仍需核对。</div>
      <div v-else-if="result.review_kind === 'substantive_basis'">关键事实的原文依据未得到核实，编码和建议编码均暂空。</div>
      <div v-else-if="result.review_kind === 'decision_validation'">否定核查记录或待审理由未通过校验，请查看下方具体原因。</div>
      <div v-else-if="result.review_kind === 'retrieval_coverage'">当前检索尚未覆盖本题所需的原文范围，不能据此认定没有相关规定。</div>
      <div v-else-if="result.review_kind === 'material_gap'">有可能改变本题答案的具体材料缺口，见下方说明。</div>
      <div v-else-if="result.review_kind === 'judge_disagreement'">不同判断仍有争议，已保留最终编码，需人工核对各方依据。</div>
      <div v-else-if="result.review_kind === 'relevance_validation'">相关性评分已完成，但原文引用或证据关系检查未通过。</div>
      <div v-else>{{ result.assigned_code != null ? '已保留模型编码，以下问题仍需核对。' : '当前证据不足以确定编码。' }}</div>
      <div v-if="result.assigned_code == null && !result.code_withheld && result.basis_validation?.status !== 'unsupported' && result.basis_validation?.status !== 'unverifiable' && result.model_proposed_code !== null && result.model_proposed_code !== undefined">模型建议编码 {{ result.model_proposed_code }}。</div>
      <div v-for="(reason, i) in result.review_reasons || []" :key="`reason-${i}`">{{ reason }}</div>
    </div>
    <details v-if="result?.basis_validation" :open="result.code_withheld">
      <summary>实质原文依据核查 · {{ result.basis_validation.status === 'supported' ? '已有原文支持' : result.basis_validation.status === 'provisional' ? '主文支持，补充引用待审' : '尚未核实支持' }}</summary>
      <p>{{ result.basis_validation.reason }}</p>
      <div v-for="(proof, i) in result.basis_validation.proofs || []" :key="`basis-${i}`" class="quotation">
        <strong>{{ proof.claim }}</strong>
        <div class="location">{{ proof.chunk_id }}</div>
        <blockquote>{{ proof.quote }}</blockquote>
        <p>{{ proof.why_supports }}</p>
      </div>
      <p v-if="result.code_withheld">未经支持的原始编码只保存在审计回复中，不作为答案或建议编码。</p>
    </details>
    <details v-if="disagreement?.detected" open>
      <summary>Judge编码分歧 · {{ disagreement.status === 'resolved' ? '已说明取舍依据' : '尚需人工复核' }}</summary>
      <p v-for="judge in disagreement.judge_codes || []" :key="judge.judge_id">
        {{ judge.judge_id }} · {{ judge.agent }}：{{ judge.code == null ? '未给出编码' : `编码 ${judge.code}` }}
      </p>
      <div v-for="(position, i) in disagreementPositions" :key="`position-${i}`" class="quotation">
        <strong>{{ position.judge_id }} · 编码 {{ position.code }} · {{ positionStatus(position.assessment) }}</strong>
        <p>{{ position.reasoning }}</p>
        <div v-for="id in position.evidence_chunk_ids || []" :key="id" class="location">依据：{{ id }} · {{ location(id) }}</div>
      </div>
      <p v-if="disagreement.resolution_reason">取舍依据或争议点：{{ disagreement.resolution_reason }}</p>
      <p v-for="(reason, i) in disagreement.review_reasons || []" :key="`disagreement-reason-${i}`">{{ reason }}</p>
      <p v-for="(error, i) in disagreement.errors || []" :key="`disagreement-error-${i}`">{{ error.message }}</p>
    </details>
    <details v-if="result?.negative_assessment" open>
      <summary>编0的核查依据 · {{ result.absence_verified ? '原文范围覆盖已核验' : '否定依据' }}</summary>
      <p>{{ result.negative_assessment.scope_reason }}</p>
      <p>{{ result.negative_assessment.reasoning }}</p>
      <p v-if="result.negative_assessment.checked_expressions?.length">核查内容：{{ result.negative_assessment.checked_expressions.join('；') }}</p>
      <div v-for="scope in negativeScopes" :key="scope.scope_id" class="quotation">
        <strong>{{ scope.heading }}</strong>
        <div>{{ scope.complete ? '所需原文已完整提供' : '所需原文尚未完整提供' }} · {{ scope.required_unit_count }} 个原文单元</div>
      </div>
    </details>
    <div v-for="(gap, i) in result?.review_gaps || []" :key="`gap-${i}`" class="review">
      <strong>具体待审原因 {{ i + 1 }}</strong>
      <p>缺少什么：{{ gap.missing_material }}</p>
      <p>为什么影响答案：{{ gap.why_material }}</p>
      <p v-if="gap.search_query">建议定向核查：{{ gap.search_query }}</p>
    </div>
    <div v-for="(error, i) in result?.decision_validation_errors || []" :key="`decision-${i}`" class="review">{{ error.message }}</div>
    <div v-if="evaluation?.validation_errors?.length" class="review">
      <strong>原文引用与证据关系检查{{ evaluation.overall_sufficient ? '（有效证据已保留）' : '' }}</strong>
      <div v-for="(error, i) in evaluation.validation_errors" :key="i">{{ error }}</div>
    </div>
    <details v-if="evaluation?.bundle_evaluations?.length">
      <summary>查看证据组合评估原始回复和核对记录</summary>
      <div v-for="(attempt, i) in evaluation.bundle_evaluations" :key="i">
        <strong>第 {{ i + 1 }} 次核对</strong>
        <p v-for="(error, j) in attempt.validation_errors || []" :key="j">{{ error }}</p>
        <blockquote>{{ attempt.output?.raw_model_output || JSON.stringify(attempt.output) }}</blockquote>
      </div>
    </details>
    <div v-if="missing.length" class="review">
      <strong>需要补充的证据</strong>
      <ul><li v-for="(item, i) in missing" :key="i">{{ item }}</li></ul>
    </div>
    <details v-if="scopeChecks.length" open>
      <summary>位置与适用范围判断 · {{ scopeChecks.length }} 条</summary>
      <p v-if="scopeChecks.some(check => check.binding_version)">
        原文和位置由程序从所选证据附上；适用判断及解释由模型给出。
      </p>
      <div v-for="(check, i) in scopeChecks" :key="i" class="quotation">
        <strong>{{ scopeStatus(check.status) }}</strong>
        <div class="location">{{ check.chunk_id }} · {{ location(check.chunk_id) }}</div>
        <p>{{ check.reasoning }}</p>
        <p v-for="(reference, j) in check.references || []" :key="j">
          {{ referenceLabel(check.chunk_id, reference) }}：{{ reference.reasoning }}
          <span v-if="reference.material_to_decision === false"> · 不影响当前结论：{{ reference.why_not_material }}</span>
        </p>
        <details v-if="check.basis_quote"><summary>查看原文依据</summary><blockquote>{{ check.basis_quote }}</blockquote></details>
      </div>
    </details>
    <div v-for="(error, i) in result?.scope_validation_errors || []" :key="`scope-${i}`" class="review">{{ error }}</div>
    <details v-for="(group, i) in evaluation?.evidence_groups || []" :key="i" open>
      <summary>{{ group.support_mode === 'any_one' ? '可独立支持的证据' : '证据组合' }} {{ i + 1 }} · {{ group.chunk_ids?.length || 0 }} 段</summary>
      <p>{{ group.reasoning }}</p>
      <div v-for="quote in group.quotes || []" :key="quote.chunk_id" class="quotation">
        <strong>{{ group.direct_chunk_ids?.includes(quote.chunk_id) ? '直接证据' : '辅助证据' }}</strong>
        <div class="location">{{ quote.chunk_id }} · {{ location(quote.chunk_id) }}</div>
        <blockquote>{{ quote.quote }}</blockquote>
      </div>
      <div v-for="(link, j) in group.connections || []" :key="j" class="quotation">
        <strong>条款之间的关系</strong>
        <p>{{ link.relationship }}</p>
        <blockquote>{{ link.quote }}</blockquote>
      </div>
    </details>
    <details v-if="context?.expansions?.length || context?.cross_references?.length || Object.keys(context?.source_errors || {}).length">
      <summary>补取的原文与章节引用</summary>
      <p>补取条款的适用关系会单独检查；检查未通过时保留已有编码并标注待审原因。</p>
      <div v-for="(link, i) in context.cross_references || []" :key="i" class="quotation">
        <strong>{{ link.reference }} → {{ link.resolved_title || link.status }}</strong>
        <div class="location">{{ link.from_id }} · {{ link.status }}</div>
        <blockquote>{{ link.quote }}</blockquote>
      </div>
      <div v-for="(item, i) in context.expansions || []" :key="`expand-${i}`" class="location">
        {{ item.origin_chunk_id }} → {{ item.section_id }} · 页 {{ item.pages?.join('–') }}
      </div>
      <div v-for="(error, source) in context.source_errors || {}" :key="source" class="review">
        {{ source }}: {{ error }}
      </div>
      <div v-for="(request, i) in context.scope_requests || []" :key="`request-${i}`" class="quotation">
        <strong>Relevance 请求补取范围信息：{{ request.target_heading || request.target_node_id || request.reference_id }}</strong>
        <p>{{ request.reason }} · {{ request.status }}</p>
      </div>
    </details>
    <details v-if="result?.citations?.length" open>
      <summary>最终编码引用的原文</summary>
      <div v-for="(citation, i) in result.citations" :key="i" class="quotation">
        <div class="location">{{ citation.chunk_id }} · 页 {{ citation.page_num }} · {{ citation.section_path?.join(' > ') }}</div>
        <blockquote>{{ citation.quote }}</blockquote>
      </div>
    </details>
    <div v-for="(warning, i) in result?.citation_warnings || []" :key="`warning-${i}`" class="review">{{ warning }}</div>
    <details v-if="result?.raw_model_output && result?.review_kind === 'citation_validation'">
      <summary>查看模型原始回复和检查原因</summary>
      <p v-for="(error, i) in result.citation_validation_errors || []" :key="i">{{ error }}</p>
      <blockquote>{{ result.raw_model_output }}</blockquote>
    </details>
  </div>
</template>

<script setup>
import { computed } from 'vue'
const props = defineProps({ evaluation: Object, context: Object, result: Object })
const needsReview = computed(() => props.result?.review_required === true || props.result?.coding_status === 'needs_review')
const disagreement = computed(() => props.result?.judge_disagreement)
const disagreementPositions = computed(() => Array.isArray(disagreement.value?.positions)
  ? disagreement.value.positions.filter(position => position && typeof position === 'object' && !Array.isArray(position)) : [])
const scopeChecks = computed(() => props.result?.scope_checks ||
  (props.evaluation?.evidence_groups || []).flatMap(group => group.scope_checks || []))
const negativeScopes = computed(() => {
  const ids = props.result?.negative_assessment?.scope_ids || []
  return (props.result?.verification_coverage?.scopes || []).filter(scope => ids.includes(scope.scope_id))
})
const missing = computed(() => [...new Set([
  ...(props.evaluation?.missing_evidence || []), ...(props.result?.missing_evidence || []),
])])
function location(id) {
  const item = props.evaluation?.best_chunks?.find(c => c.id === id)
  const meta = item?.metadata || {}
  const path = Array.isArray(meta.section_path) ? meta.section_path.join(' > ') : meta.section_path || ''
  return `页 ${meta.page_num || '?'} · ${path}`
}
function scopeStatus(status) {
  return { applies: '适用于本题', limited: '范围有限，已说明限制', not_applicable: '不适用于本题', unresolved: '范围尚未确定' }[status] || status
}
function positionStatus(status) {
  return { supported: '该编码仍有原文依据', rejected: '已说明不采纳的原因', uncertain: '依据尚不能确定' }[status] || status
}
function referenceLabel(chunkId, reference) {
  const meta = props.evaluation?.best_chunks?.find(c => c.id === chunkId)?.metadata || {}
  const refs = Array.isArray(meta.scope_references) ? meta.scope_references : []
  const resolved = refs.find(r => r.reference_id === reference.reference_id)
  return resolved ? `${resolved.expression} → ${resolved.target_heading || '尚未解析'}` : reference.target_node_id || reference.reference_id
}
</script>

<style scoped>
.evidence-audit { font-size: 12px; line-height: 1.6; }
.review { margin: 8px 0; padding: 8px 10px; border-left: 3px solid #d08020; background: rgba(240,160,32,.08); }
details { margin: 8px 0; padding: 8px; border: 1px solid rgba(128,128,128,.25); border-radius: 6px; }
summary { cursor: pointer; font-weight: 600; }
.quotation { margin: 8px 0; }
.location { opacity: .7; overflow-wrap: anywhere; }
blockquote { margin: 5px 0; padding: 6px 10px; border-left: 2px solid #18a058; white-space: pre-wrap; }
p { margin: 5px 0; }
ul { margin: 4px 0; padding-left: 20px; }
</style>

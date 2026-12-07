<template>
  <div class="evidence-audit">
    <details v-if="(evaluation?.article_location_reviews || result?.article_location_reviews)?.length">
      <summary>Article location review flags · Original text retained; coding unaffected</summary>
      <div v-for="(item, i) in evaluation?.article_location_reviews || result?.article_location_reviews" :key="`location-review-${i}`">
        {{ item.chunk_id }}: {{ diagnosticText(item.message) }}
      </div>
    </details>
    <details v-if="evaluation?.context_hop_limit === 1 && evaluation?.unfollowed_references?.length">
      <summary>Unread references ({{ evaluation.unfollowed_references.length }})</summary>
      <p>Only first-hop source text is retrieved. The references below were not followed further; Judges assess their impact on coding.</p>
      <div v-for="(reference, i) in evaluation.unfollowed_references" :key="`unread-reference-${i}`" class="quotation">
        <strong>{{ reference.expression }}</strong>
        <div class="location">{{ reference.chunk_id }} → {{ reference.target_node_id || 'Location unresolved' }}</div>
        <p>{{ reference.status === 'first_hop_unresolved' ? 'Relevance requested this source, but the additional retrieval did not obtain its text.' : reference.status === 'beyond_first_hop' ? 'Further references in the retrieved source were not followed.' : 'Relevance did not request this reference.' }}</p>
      </div>
    </details>
    <details v-if="evaluation?.unread_container_bodies?.length" open>
      <summary>Container body not read · Metadata and outline only</summary>
      <div v-for="(item, i) in evaluation.unread_container_bodies" :key="`container-${i}`" class="review">
        <strong>{{ item.heading }}</strong>
        <p>{{ diagnosticText(item.message) }}</p>
      </div>
    </details>
    <details v-if="(result?.delivery_gaps || evaluation?.delivery_gaps)?.length" open>
      <summary>Output gaps · Existing decisions retained; no repeat response requested</summary>
      <div v-for="(gap, i) in result?.delivery_gaps || evaluation?.delivery_gaps" :key="`delivery-${i}`" class="review">
        <strong>{{ gap.stage }}<template v-if="gap.field && gap.field !== '$'"> · {{ gap.field }}</template></strong>
        <p>{{ diagnosticText(gap.message) }}</p>
        <div v-if="gap.chunk_id" class="location">{{ gap.chunk_id }}</div>
      </div>
    </details>
    <div v-if="needsReview" class="review">
      <strong>{{ result.assigned_code != null ? `Code ${result.assigned_code} · Human review pending` : 'Human review pending · No code assigned' }}</strong>
      <div v-if="result.review_kind === 'citation_validation'">Source citations or scope assessments require verification.</div>
      <div v-else-if="result.review_kind === 'reference_context'">The main text supports the retained code; the impact of additional references or external material still requires review.</div>
      <div v-else-if="result.review_kind === 'substantive_basis'">Source support for key facts has not been verified; both the code and suggested code remain unassigned.</div>
      <div v-else-if="result.review_kind === 'decision_validation'">Negative-decision checks or review reasons did not pass validation. See the specific reasons below.</div>
      <div v-else-if="result.review_kind === 'retrieval_coverage'">Retrieval has not yet covered the source scope required for this question; this does not establish that no relevant provision exists.</div>
      <div v-else-if="result.review_kind === 'material_gap'">Specific missing material may affect the answer. See the details below.</div>
      <div v-else-if="result.review_kind === 'judge_disagreement'">Competing judgments remain unresolved. The final code is retained; a human should review the supporting evidence for each position.</div>
      <div v-else-if="result.review_kind === 'relevance_validation'">Relevance scoring is complete, but citation or evidence-relationship checks did not pass.</div>
      <div v-else>{{ result.assigned_code != null ? 'The model code is retained; the issues below still require review.' : 'The available evidence is insufficient to determine a code.' }}</div>
      <div v-if="result.assigned_code == null && !result.code_withheld && result.basis_validation?.status !== 'unsupported' && result.basis_validation?.status !== 'unverifiable' && result.model_proposed_code !== null && result.model_proposed_code !== undefined">Model-suggested code {{ result.model_proposed_code }}.</div>
      <div v-for="(reason, i) in result.review_reasons || []" :key="`reason-${i}`">{{ diagnosticText(reason) }}</div>
    </div>
    <details v-if="result?.basis_validation" :open="result.code_withheld">
      <summary>Substantive source-support check · {{ result.basis_validation.status === 'supported' ? 'Supported by source text' : result.basis_validation.status === 'provisional' ? 'Main text supports the code; additional references await review' : 'Source support not yet verified' }}</summary>
      <p>{{ diagnosticText(result.basis_validation.reason) }}</p>
      <div v-for="(proof, i) in result.basis_validation.proofs || []" :key="`basis-${i}`" class="quotation">
        <strong>{{ proof.claim }}</strong>
        <div class="location">{{ proof.chunk_id }}</div>
        <blockquote>{{ proof.quote }}</blockquote>
        <p>{{ proof.why_supports }}</p>
      </div>
      <p v-if="result.code_withheld">An unsupported original code is retained only in the audit response, not as an answer or suggested code.</p>
    </details>
    <details v-if="disagreement?.detected" open>
      <summary>Judge coding disagreement · {{ disagreement.status === 'resolved' ? 'Resolution rationale provided' : 'Human review still required' }}</summary>
      <p v-for="judge in disagreement.judge_codes || []" :key="judge.judge_id">
        {{ judge.judge_id }} · {{ judge.agent }}: {{ judge.code == null ? 'No code assigned' : `Code ${judge.code}` }}
      </p>
      <div v-for="(position, i) in disagreementPositions" :key="`position-${i}`" class="quotation">
        <strong>{{ position.judge_id }} · Code {{ position.code }} · {{ positionStatus(position.assessment) }}</strong>
        <p>{{ position.reasoning }}</p>
        <div v-for="id in position.evidence_chunk_ids || []" :key="id" class="location">Evidence: {{ id }} · {{ location(id) }}</div>
      </div>
      <p v-if="disagreement.resolution_reason">Resolution rationale or disputed point: {{ disagreement.resolution_reason }}</p>
      <p v-for="(reason, i) in disagreement.review_reasons || []" :key="`disagreement-reason-${i}`">{{ diagnosticText(reason) }}</p>
      <p v-for="(error, i) in disagreement.errors || []" :key="`disagreement-error-${i}`">{{ diagnosticText(error.message) }}</p>
    </details>
    <details v-if="result?.negative_assessment" open>
      <summary>Checks supporting code 0 · {{ result.absence_verified ? 'Source-scope coverage verified' : 'Basis for a negative decision' }}</summary>
      <p>{{ result.negative_assessment.scope_reason }}</p>
      <p>{{ result.negative_assessment.reasoning }}</p>
      <p v-if="result.negative_assessment.checked_expressions?.length">Checked expressions: {{ result.negative_assessment.checked_expressions.join('; ') }}</p>
      <div v-for="scope in negativeScopes" :key="scope.scope_id" class="quotation">
        <strong>{{ scope.heading }}</strong>
        <div>{{ scope.complete ? 'All required source text is available' : 'Required source text is not yet fully available' }} · {{ scope.required_unit_count }} source units</div>
      </div>
    </details>
    <div v-for="(gap, i) in result?.review_gaps || []" :key="`gap-${i}`" class="review">
      <strong>Specific review concern {{ i + 1 }}</strong>
      <p>Missing material: {{ gap.missing_material }}</p>
      <p>Impact on the answer: {{ gap.why_material }}</p>
      <p v-if="gap.search_query">Suggested targeted check: {{ gap.search_query }}</p>
    </div>
    <div v-for="(error, i) in result?.decision_validation_errors || []" :key="`decision-${i}`" class="review">{{ diagnosticText(error.message) }}</div>
    <div v-if="evaluation?.validation_errors?.length" class="review">
      <strong>Source citation and evidence-relationship checks{{ evaluation.overall_sufficient ? ' (valid evidence retained)' : '' }}</strong>
      <div v-for="(error, i) in evaluation.validation_errors" :key="i">{{ diagnosticText(error) }}</div>
    </div>
    <details v-if="evaluation?.bundle_evaluations?.length">
      <summary>View original evidence-group assessments and validation records</summary>
      <div v-for="(attempt, i) in evaluation.bundle_evaluations" :key="i">
        <strong>Validation attempt {{ i + 1 }}</strong>
        <p v-for="(error, j) in attempt.validation_errors || []" :key="j">{{ diagnosticText(error) }}</p>
        <blockquote>{{ attempt.output?.raw_model_output || JSON.stringify(attempt.output) }}</blockquote>
      </div>
    </details>
    <div v-if="missing.length" class="review">
      <strong>Additional evidence needed</strong>
      <ul><li v-for="(item, i) in missing" :key="i">{{ item }}</li></ul>
    </div>
    <details v-if="scopeChecks.length" open>
      <summary>Location and scope assessments · {{ scopeChecks.length }} entries</summary>
      <p v-if="scopeChecks.some(check => check.binding_version)">
        Source text and locations are attached from the selected evidence; applicability assessments and explanations are provided by the model.
      </p>
      <div v-for="(check, i) in scopeChecks" :key="i" class="quotation">
        <strong>{{ scopeStatus(check.status) }}</strong>
        <div class="location">{{ check.chunk_id }} · {{ location(check.chunk_id) }}</div>
        <p>{{ check.reasoning }}</p>
        <p v-for="(reference, j) in check.references || []" :key="j">
          {{ referenceLabel(check.chunk_id, reference) }}: {{ reference.reasoning }}
          <span v-if="reference.material_to_decision === false"> · Does not affect the current conclusion: {{ reference.why_not_material }}</span>
        </p>
        <details v-if="check.basis_quote"><summary>View supporting source text</summary><blockquote>{{ check.basis_quote }}</blockquote></details>
      </div>
    </details>
    <div v-for="(error, i) in result?.scope_validation_errors || []" :key="`scope-${i}`" class="review">{{ diagnosticText(error) }}</div>
    <details v-for="(group, i) in evaluation?.evidence_groups || []" :key="i" open>
      <summary>{{ group.support_mode === 'any_one' ? 'Independently supporting evidence' : 'Evidence group' }} {{ i + 1 }} · {{ group.chunk_ids?.length || 0 }} chunks</summary>
      <p>{{ group.reasoning }}</p>
      <div v-for="quote in group.quotes || []" :key="quote.chunk_id" class="quotation">
        <strong>{{ group.direct_chunk_ids?.includes(quote.chunk_id) ? 'Direct evidence' : 'Supporting evidence' }}</strong>
        <div class="location">{{ quote.chunk_id }} · {{ location(quote.chunk_id) }}</div>
        <blockquote>{{ quote.quote }}</blockquote>
      </div>
      <div v-for="(link, j) in group.connections || []" :key="j" class="quotation">
        <strong>Relationship between provisions</strong>
        <p>{{ link.relationship }}</p>
        <blockquote>{{ link.quote }}</blockquote>
      </div>
    </details>
    <details v-if="context?.expansions?.length || context?.cross_references?.length || Object.keys(context?.source_errors || {}).length">
      <summary>Additional source text and section references</summary>
      <p>The applicability of additional provisions is checked separately. If a check fails, the existing code is retained and specific review reasons are recorded.</p>
      <div v-for="(link, i) in context.cross_references || []" :key="i" class="quotation">
        <strong>{{ link.reference }} → {{ link.resolved_title || link.status }}</strong>
        <div class="location">{{ link.from_id }} · {{ link.status }}</div>
        <blockquote>{{ link.quote }}</blockquote>
      </div>
      <div v-for="(item, i) in context.expansions || []" :key="`expand-${i}`" class="location">
        {{ item.origin_chunk_id }} → {{ item.section_id }} · Page {{ item.pages?.join('–') }}
      </div>
      <div v-for="(error, source) in context.source_errors || {}" :key="source" class="review">
        {{ source }}: {{ diagnosticText(error) }}
      </div>
      <div v-for="(request, i) in context.scope_requests || []" :key="`request-${i}`" class="quotation">
        <strong>Relevance requested additional scope information: {{ request.target_heading || request.target_node_id || request.reference_id }}</strong>
        <p>{{ request.reason }} · {{ request.status }}</p>
      </div>
    </details>
    <details v-if="result?.citations?.length" open>
      <summary>Source text cited by the final code</summary>
      <div v-for="(citation, i) in result.citations" :key="i" class="quotation">
        <div class="location">{{ citation.chunk_id }} · Page {{ citation.page_num }} · {{ citation.section_path?.join(' > ') }}</div>
        <blockquote>{{ citation.quote }}</blockquote>
      </div>
    </details>
    <div v-for="(warning, i) in result?.citation_warnings || []" :key="`warning-${i}`" class="review">{{ diagnosticText(warning) }}</div>
    <details v-if="result?.raw_model_output && result?.review_kind === 'citation_validation'">
      <summary>View the original model response and validation reasons</summary>
      <p v-for="(error, i) in result.citation_validation_errors || []" :key="i">{{ diagnosticText(error) }}</p>
      <blockquote>{{ result.raw_model_output }}</blockquote>
    </details>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { diagnosticText } from '../utils/diagnosticPresentation.js'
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
  return `Page ${meta.page_num || '?'} · ${path}`
}
function scopeStatus(status) {
  return { applies: 'Applies to this question', limited: 'Limited scope; limitations explained', not_applicable: 'Does not apply to this question', unresolved: 'Scope unresolved' }[status] || status
}
function positionStatus(status) {
  return { supported: 'This code remains supported by source text', rejected: 'Reason for rejection provided', uncertain: 'Supporting basis remains uncertain' }[status] || status
}
function referenceLabel(chunkId, reference) {
  const meta = props.evaluation?.best_chunks?.find(c => c.id === chunkId)?.metadata || {}
  const refs = Array.isArray(meta.scope_references) ? meta.scope_references : []
  const resolved = refs.find(r => r.reference_id === reference.reference_id)
  return resolved ? `${resolved.expression} → ${resolved.target_heading || 'Unresolved'}` : reference.target_node_id || reference.reference_id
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

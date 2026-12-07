<script setup>
import { computed } from 'vue'

const props = defineProps({ evaluation: { type: Object, default: () => ({}) } })
const summary = computed(() => props.evaluation.retrieval_summary)
const attempts = computed(() => props.evaluation.evidence_attempts
  ?? props.evaluation.retrieval_attempts ?? [])
function label(attempt) {
  if (attempt.kind === 'search') return `Search round ${attempt.search_round}`
  if (attempt.kind === 'screening') return 'Combined screening after all searches'
  if (attempt.kind === 'context') return `Reference retrieval batch ${attempt.context_batch}`
  return `Historical search/reference retrieval record ${attempt.attempt + 1}`
}
function stopLabel(reason) {
  return {
    evidence_sufficient: 'Required additional retrieval is complete; sufficient evidence is available.',
    context_unresolved: 'Some required source text could not be obtained; gaps and available material are retained.',
    search_limit: 'The search-round limit was reached; unresolved issues remain in the record.',
    no_new_requests_or_queries: 'No new valid retrieval requests or search terms remain; processing has ended.',
    validation_blocked_without_candidates: 'No candidate material remains for assessment; validation issues are retained.',
    search_plan_completed: 'The search plan is complete; this does not mean all relevant provisions in the agreement have been found.',
    search_unavailable: 'Retrieval is unavailable; unexecuted searches are recorded.',
    search_errors: 'Some planned searches failed; available material and failure records are retained.',
  }[reason] || reason
}
</script>

<template>
  <div v-if="attempts.length || summary || evaluation.search_coverage" class="retrieval-progress">
    <p v-if="summary" class="counts">
      Search rounds {{ summary.search_rounds }}/{{ summary.search_round_limit }} ·
      Reference retrieval {{ summary.context_batches }}<template v-if="summary.context_batch_limit != null">/{{ summary.context_batch_limit }}</template> batches<template v-if="summary.context_batch_limit == null"> (as needed)</template> ·
      Relevance assessments {{ summary.relevance_evaluations }}
      <template v-if="summary.screened_candidates != null"> · New candidates screened {{ summary.screened_candidates }} chunks</template>
    </p>
    <p v-if="summary" class="note">Search rounds include the initial search. Reference retrieval is counted separately. New counts exclude previously obtained source text.</p>
    <p v-if="summary?.context_hop_limit === 1" class="note">Only first-hop retrieval requested by Relevance for search candidates is performed; references within the retrieved text are not followed further. The 1127 workflow completes all searches before combined screening, with at most one additional retrieval batch.</p>
    <p v-if="summary?.replaced_fragments != null" class="note">
      Full text replaced {{ summary.replaced_fragments }} fragments; each downstream input contains only one full-text copy per Article.
      {{ summary.metadata_containers || 0 }} containers provide metadata and outlines only.
    </p>
    <p v-if="summary?.stop_reason" class="note">Stop reason: {{ stopLabel(summary.stop_reason) }}</p>
    <p v-if="evaluation.search_coverage?.initial_search_errors?.length" class="note">The initial index search failed. Other planned searches continued, and the failure record is retained.</p>
    <p v-if="evaluation.search_coverage" class="note">
      Coverage follows the search plan without stopping early when supporting provisions are found; additional source text goes directly to Judges.
      Unexecuted searches: {{ evaluation.search_coverage.unexecuted_queries?.length || 0 }};
      failed searches: {{ evaluation.search_coverage.failed_queries?.length || 0 }}.
    </p>
    <details v-if="evaluation.search_coverage?.query_plan?.length">
      <summary>Search plan and coverage records</summary>
      <div v-for="(task, i) in evaluation.search_coverage.query_plan" :key="i" class="query">
        {{ task.method }} · {{ task.status === 'executed' ? 'Executed' : task.status === 'partial' ? 'Partially failed; other retrieval results retained' : task.status === 'failed' ? 'Failed' : 'Not executed' }}: {{ task.query }}
      </div>
    </details>
    <div v-for="attempt in attempts" :key="attempt.attempt" class="attempt">
      <strong>{{ label(attempt) }}</strong>
      <span v-if="attempt.kind">
        Returned {{ attempt.returned_count }} chunks · Newly added {{ attempt.new_results }} chunks ·
        After merging {{ attempt.num_results }} chunks
      </span>
      <span v-else>Candidates {{ attempt.num_results }} chunks (historical counts)</span>
      <div v-if="attempt.skip_reason === 'supplement_direct_to_judges'" class="note">Additional source text goes directly to Judges without another relevance assessment.</div>
      <div v-else-if="attempt.skip_reason === 'article_fulltext_upgrade'" class="note">Retrieval returned the full Article for an existing candidate; it replaced fragments without another screening pass.</div>
      <div v-else-if="attempt.skip_reason === 'context_lookup_without_original'" class="note">This batch returned no source text. Existing material and retrieval status are retained without reassessing relevance.</div>
      <div v-else-if="attempt.skip_reason === 'no_unseen_candidate'" class="note">No unscreened new candidates remain; previously assessed source text is not reassessed.</div>
      <div v-else-if="attempt.skip_reason === 'awaiting_combined_screening'" class="note">Candidates collected; waiting for all searches to finish before combined screening.</div>
      <div v-else-if="attempt.reassessed === false" class="note">Source text and relationships are unchanged; the existing assessment is reused.</div>
      <div v-if="attempt.screened_count != null" class="note">New candidates screened in this batch: {{ attempt.screened_count }} chunks.</div>
      <div v-for="query in attempt.queries || []" :key="query" class="query">Search term: {{ query }}</div>
      <details v-if="attempt.requested_context?.length">
        <summary>Additional retrieval requests ({{ attempt.requested_context.length }})</summary>
        <div v-for="(request, index) in attempt.requested_context" :key="index" class="query">
          {{ request.target_node_id || request.reference_id || request.term || request.request_type }}: {{ request.reason }}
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

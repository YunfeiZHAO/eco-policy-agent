import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import RetrievalProgress from '../RetrievalProgress.vue'

describe('separate search and context progress', () => {
  it('shows first-hop supplementation separately from the derived batch bound', () => {
    const wrapper = mount(RetrievalProgress, { props: { evaluation: {
      retrieval_summary: { search_rounds: 3, search_round_limit: 3, context_batches: 2,
        context_batch_limit: 3, context_hop_limit: 1, relevance_evaluations: 2 },
    } } })
    expect(wrapper.text()).toContain('Reference retrieval 2/3 batches')
    expect(wrapper.text()).toContain('Only first-hop retrieval requested by Relevance for search candidates is performed')
    expect(wrapper.text()).toContain('references within the retrieved text are not followed further')
  })
  it('distinguishes Article replacement from metadata-only containers', () => {
    const wrapper = mount(RetrievalProgress, { props: { evaluation: {
      retrieval_summary: { search_rounds: 1, search_round_limit: 3, context_batches: 1,
        relevance_evaluations: 1, replaced_fragments: 3, metadata_containers: 1 },
    } } })
    expect(wrapper.text()).toContain('Full text replaced 3 fragments')
    expect(wrapper.text()).toContain('each downstream input contains only one full-text copy per Article')
    expect(wrapper.text()).toContain('1 containers provide metadata and outlines only')
  })

  it('shows supplements going directly to Judges without claiming unchanged text', () => {
    const wrapper = mount(RetrievalProgress, { props: { evaluation: {
      evidence_attempts: [{ attempt: 1, kind: 'context', context_batch: 1,
        returned_count: 2, new_results: 2, num_results: 5, reassessed: false,
        screened_count: 0, skip_reason: 'supplement_direct_to_judges' }],
    } } })
    expect(wrapper.text()).toContain('Additional source text goes directly to Judges without another relevance assessment')
    expect(wrapper.text()).not.toContain('Source text and relationships are unchanged')
  })

  it('separates completing a search plan from exhaustive agreement coverage', () => {
    const wrapper = mount(RetrievalProgress, { props: { evaluation: {
      retrieval_summary: { search_rounds: 3, search_round_limit: 3, context_batches: 1,
        relevance_evaluations: 2, screened_candidates: 7, stop_reason: 'search_plan_completed' },
      search_coverage: { unexecuted_queries: [], failed_queries: [], query_plan: [
        { query: 'data privacy', method: 'bm25', status: 'executed' },
      ] },
    } } })
    expect(wrapper.text()).toContain('New candidates screened 7 chunks')
    expect(wrapper.text()).toContain('The search plan is complete; this does not mean all relevant provisions in the agreement have been found')
    expect(wrapper.text()).toContain('bm25 · Executed: data privacy')
    expect(wrapper.text()).not.toContain('sufficient evidence is available')
  })

  it('displays omitted and failed searches when the budget stops collection', () => {
    const wrapper = mount(RetrievalProgress, { props: { evaluation: {
      search_coverage: { unexecuted_queries: [{ query: 'exception' }], failed_queries: [{}],
        query_plan: [{ query: 'exception', method: 'hybrid', status: 'pending' }] },
    } } })
    expect(wrapper.text()).toContain('Unexecuted searches: 1')
    expect(wrapper.text()).toContain('failed searches: 1')
    expect(wrapper.text()).toContain('hybrid · Not executed: exception')
  })

  it('reports context reuse without claiming a new search or new original', () => {
    const wrapper = mount(RetrievalProgress, { props: { evaluation: {
      retrieval_summary: { search_rounds: 1, search_round_limit: 3,
        context_batches: 1, context_batch_limit: null, relevance_evaluations: 1 },
      evidence_attempts: [
        { attempt: 0, kind: 'search', search_round: 1, returned_count: 5, new_results: 5, num_results: 5 },
        { attempt: 1, kind: 'context', context_batch: 1, returned_count: 1,
          new_results: 0, num_results: 5, reassessed: false },
      ],
    } } })
    expect(wrapper.text()).toContain('Search rounds 1/3')
    expect(wrapper.text()).toContain('Reference retrieval 1 batches (as needed)')
    expect(wrapper.text()).not.toContain('/null')
    expect(wrapper.text()).toContain('Reference retrieval batch 1')
    expect(wrapper.text()).toContain('Newly added 0 chunks')
    expect(wrapper.text()).toContain('the existing assessment is reused')
    expect(wrapper.text()).not.toContain('Search round 2')
  })

  it('displays more than two supplement batches without inventing a limit', () => {
    const wrapper = mount(RetrievalProgress, { props: { evaluation: {
      retrieval_summary: { search_rounds: 1, search_round_limit: 3,
        context_batches: 6, context_batch_limit: null, relevance_evaluations: 7 },
    } } })
    expect(wrapper.text()).toContain('Reference retrieval 6 batches (as needed)')
    expect(wrapper.text()).toContain('Search rounds 1/3')
    expect(wrapper.text()).not.toContain('6/2')
  })

  it('shows a missing-original stop as a gap rather than completed coverage', () => {
    const wrapper = mount(RetrievalProgress, { props: { evaluation: {
      retrieval_summary: { search_rounds: 1, search_round_limit: 3,
        context_batches: 1, context_batch_limit: null, relevance_evaluations: 1,
        stop_reason: 'context_unresolved' },
    } } })
    expect(wrapper.text()).toContain('Some required source text could not be obtained')
    expect(wrapper.text()).not.toContain('Required additional retrieval is complete')
  })

  it('labels historical mixed rounds without claiming they were formal searches', () => {
    const wrapper = mount(RetrievalProgress, { props: { evaluation: {
      retrieval_attempts: [{ attempt: 0, num_results: 5 }, { attempt: 1, num_results: 7 }],
    } } })
    expect(wrapper.text()).toContain('Historical search/reference retrieval record 2')
    expect(wrapper.text()).not.toContain('Search round 2')
  })
})


it('shows collection followed by one combined screening stage', () => {
  const wrapper = mount(RetrievalProgress, { props: { evaluation: {
    evidence_attempts: [
      { attempt: 0, kind: 'search', search_round: 1, reassessed: false, skip_reason: 'awaiting_combined_screening' },
      { attempt: 3, kind: 'screening', search_round: 3, reassessed: true, screened_count: 12 },
    ],
  } } })
  expect(wrapper.text()).toContain('waiting for all searches to finish before combined screening')
  expect(wrapper.text()).toContain('Combined screening after all searches')
  expect(wrapper.text()).not.toContain('the existing assessment is reused')
})

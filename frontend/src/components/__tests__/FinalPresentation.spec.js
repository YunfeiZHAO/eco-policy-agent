import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import RelevanceEvidence from '../RelevanceEvidence.vue'
import CodingDecision from '../CodingDecision.vue'
import { decisionCode, judgeResults, reviewState } from '../../utils/resultPresentation.js'

describe('final evidence presentation', () => {
  const evaluation = {
    best_chunks: [
      { id: 'full', content: 'The full Article text.', metadata: { section_title: 'ARTICLE 7-05 Intellectual Property', source: '/private/uploads/agreement.pdf', page_num: 15 } },
      { id: 'supplement', content: 'The requested original.', metadata: {} },
      { id: 'fragment', content: 'Replaced fragment must not appear.', metadata: {} },
      { id: 'excluded', content: 'Excluded passage must not appear.', metadata: {} },
    ],
    judge_candidate_ids: ['full', 'supplement', 'excluded'],
    excluded_chunk_ids: ['excluded'],
    chunks: [{ chunk_id: 'fragment', score: 5, replaced_by: 'full' }],
    context_retrieval_outcomes: [{ reason: 'Internal request detail.' }],
  }

  it('shows precisely the final handoff, including supplements and excluding removed fragments', () => {
    const original = JSON.stringify(evaluation)
    const wrapper = mount(RelevanceEvidence, { props: { evaluation } })
    expect(wrapper.findAll('details')).toHaveLength(2)
    expect(wrapper.text()).toContain('Final evidence passed to Judges: 2 chunks')
    expect(wrapper.text()).toContain('The full Article text.')
    expect(wrapper.text()).toContain('The requested original.')
    expect(wrapper.text()).not.toContain('Replaced fragment')
    expect(wrapper.text()).not.toContain('Excluded passage')
    expect(wrapper.text()).not.toContain('Internal request detail')
    expect(wrapper.text()).not.toContain('/private/uploads')
    expect(wrapper.find('details').attributes('open')).toBeUndefined()
    expect(JSON.stringify(evaluation)).toBe(original)
  })

  it('does not present in-progress candidates as a final decision', () => {
    const wrapper = mount(RelevanceEvidence, { props: { evaluation, status: 'running' } })
    expect(wrapper.text()).toContain('Screening in progress')
    expect(wrapper.findAll('details')).toHaveLength(0)
  })

  it('does not reconstruct a missing handoff from scores', () => {
    const wrapper = mount(RelevanceEvidence, { props: { evaluation: { chunks: [{ score: 5 }] } } })
    expect(wrapper.text()).toContain('has no confirmed final evidence list')
  })

  it('keeps an explicitly empty final handoff empty', () => {
    const wrapper = mount(RelevanceEvidence, { props: { evaluation: { ...evaluation, judge_candidate_ids: [] } } })
    expect(wrapper.text()).toContain('No evidence is available to pass to Judges')
    expect(wrapper.findAll('details')).toHaveLength(0)
  })
})

describe('coding decision presentation', () => {
  it('keeps code zero and its coding-scheme label', () => {
    const wrapper = mount(CodingDecision, { props: {
      result: { assigned_code: 0, review_required: false, reasoning: 'No express reference in the examined provisions.' },
      scheme: [{ code: '0', label: 'No provision' }],
    } })
    expect(wrapper.text()).toContain('Code 0 · No provision')
    expect(wrapper.text()).toContain('No human review required')
  })

  it('shows one reason and review status without dumping internal fields', () => {
    const wrapper = mount(CodingDecision, { props: { result: {
      assigned_code: '2', review_required: true, reasoning: 'The explicit clause supports this code.',
      feedback: 'The explicit clause supports this code.', raw_model_output: 'PRIVATE RAW OUTPUT',
      scope_checks: [{ reasoning: 'INTERNAL SCOPE CHECK' }], score: 0.8,
    } } })
    expect(wrapper.text()).toContain('Human review required')
    expect(wrapper.text().match(/The explicit clause supports this code\./g)).toHaveLength(1)
    expect(wrapper.text()).not.toContain('PRIVATE RAW OUTPUT')
    expect(wrapper.text()).not.toContain('INTERNAL SCOPE CHECK')
    expect(wrapper.text()).not.toContain('80%')
  })

  it('preserves explicit null and does not hide an existing code behind a review flag', () => {
    expect(decisionCode({ assigned_code: null, final_code: '2', model_proposed_code: '2' })).toBeNull()
    expect(decisionCode({ assigned_code: '2', code_withheld: true })).toBe('2')
    const wrapper = mount(CodingDecision, { props: { result: {
      assigned_code: null, final_code: '2', model_proposed_code: '2', review_required: true,
    } } })
    expect(wrapper.text()).toContain('No code assigned')
    expect(wrapper.text()).not.toContain('Code 2')
  })

  it('does not label a missing review flag as no review needed', () => {
    expect(reviewState({ assigned_code: 1 })).toBe('unknown')
    expect(reviewState({ assigned_code: 1, review_required: false, coding_status: 'needs_review' })).toBe('required')
    const wrapper = mount(CodingDecision, { props: { result: { assigned_code: 1 } } })
    expect(wrapper.text()).toContain('Review status unavailable')
  })

  it('allows the full original reason to be read without truncating saved data', async () => {
    const reason = 'A detailed original explanation. '.repeat(30)
    const result = { assigned_code: 2, reasoning: reason }
    const wrapper = mount(CodingDecision, { props: { result } })
    expect(wrapper.find('button').text()).toBe('Expand full reasoning')
    await wrapper.find('button').trigger('click')
    expect(wrapper.find('.decision-reason p').text()).toBe(reason.trim())
    expect(result.reasoning).toBe(reason)
  })

  it('reads both saved judge lists and live response wrappers', () => {
    const judges = [{ assigned_code: 1 }, { assigned_code: 2 }, { assigned_code: null }]
    expect(judgeResults(judges)).toEqual(judges)
    expect(judgeResults({ output: judges, models: ['model'] })).toEqual(judges)
    expect(judgeResults({ judges })).toEqual(judges)
    expect(judgeResults({ scores: [0.8, 0.9] })).toEqual([])
  })
})


describe('1129 independent decision and review', () => {
  it('keeps Result code and reason even when review or legacy flags disagree', () => {
    const result = { result_decision: { code: 2, reason: 'Original Result reasoning.' },
      assigned_code: null, code_withheld: true, code_explanation: 'Overwritten legacy reason',
      post_review: { status: 'needs_review', issues: [{ message: 'Specific inference needs review.' }], incomplete_reasons: [] } }
    const wrapper = mount(CodingDecision, { props: { result } })
    expect(wrapper.text()).toContain('Code 2')
    expect(wrapper.text()).toContain('Original Result reasoning.')
    expect(wrapper.text()).toContain('Specific inference needs review.')
    expect(wrapper.text()).not.toContain('Overwritten legacy reason')
  })
  it.each([['trusted', 'Trusted'], ['incomplete', 'Verification incomplete'], ['needs_review', 'Human review required']])('shows %s separately from the code', (status, label) => {
    const wrapper = mount(CodingDecision, { props: { result: { result_decision: { code: 0, reason: 'Result negative finding.' }, post_review: { status } } } })
    expect(wrapper.text()).toContain('Code 0')
    expect(wrapper.text()).toContain(label)
  })
  it('distinguishes no evidence from missing required material', () => {
    const noEvidence = mount(CodingDecision, { props: { result: { result_decision: { code: null, reason: 'No candidates.', null_reason: 'no_relevant_evidence' } } } })
    expect(noEvidence.text()).toContain('No relevant evidence found')
    const waiting = mount(CodingDecision, { props: { result: { result_decision: { code: null, reason: 'Need the annex.', null_reason: 'missing_required_material', review_gaps: [{ missing_material: 'Annex A', why_material: 'It sets the operative obligation.', search_query: 'Annex A electronic documents' }] } } } })
    expect(waiting.text()).toContain('Required material pending')
    expect(waiting.text()).toContain('Annex A electronic documents')
    expect(waiting.text()).toContain('It sets the operative obligation.')
    expect(waiting.text()).not.toContain('Code 0')
  })
})

import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import CodingDecision from '../CodingDecision.vue'
import { judgeUncertainties } from '../../utils/judgePresentation.js'

describe('1201 Judge opinions', () => {
  it.each(['trusted', 'needs_review', 'incomplete'])('ignores a Judge self-written %s report', status => {
    const result = { assigned_code: 2, reasoning: 'The clause establishes a duty.',
      citations: [{ chunk_id: 'article1', quote: 'Each Party shall protect personal data.' }],
      evidence_bindings: { catalogue: [{ chunk_id: 'article1', heading: 'Article 1' }] },
      concerns: 'The annex was not supplied.', review_required: true,
      post_review: { status, issues: [{ message: 'A scope definition is missing.' }] } }
    const before = JSON.stringify(result)
    const wrapper = mount(CodingDecision, { props: { judge: true, result } })
    expect(wrapper.find('.review-state').exists()).toBe(false)
    expect(wrapper.text()).toContain('Code 2')
    expect(wrapper.text()).toContain('The clause establishes a duty.')
    expect(wrapper.text()).toContain('Article 1')
    expect(wrapper.text()).toContain('Each Party shall protect personal data.')
    expect(wrapper.text()).toContain('The annex was not supplied.')
    expect(wrapper.text()).toContain('A scope definition is missing.')
    expect(JSON.stringify(result)).toBe(before)
  })

  it('does not turn a missing uncertainty field into a clean review', () => {
    const wrapper = mount(CodingDecision, { props: { judge: true,
      result: { assigned_code: 0, reasoning: 'No matching requirement in the originals.', review_required: false } } })
    expect(wrapper.text()).toContain('Code 0')
    expect(wrapper.text()).toContain('No specific uncertainties provided.')
    expect(wrapper.text()).not.toContain('No human review required')
  })

  it('preserves uncertainty from nested packets and program checks', () => {
    expect(judgeUncertainties({ scope_validation_errors: ['Missing scope explanation.'],
      batch_assessments: [{ review_reasons: ['Annex A is unread.'], review_gaps: [
        { missing_material: 'Annex B', why_material: 'It identifies covered persons.', search_query: 'Annex B persons' }] }] }))
      .toEqual(['Missing scope explanation.', 'Annex B; It identifies covered persons.; Annex B persons', 'Annex A is unread.'])
  })

  it.each([['trusted', 'Trusted'], ['needs_review', 'Human review required'], ['incomplete', 'Verification incomplete']])(
    'retains Result post-review display for %s', (status, label) => {
      const wrapper = mount(CodingDecision, { props: { result: {
        result_decision: { code: 2, reason: 'Unmodified final decision.' }, post_review: { status } } } })
      expect(wrapper.find('.review-state').text()).toBe(label)
      expect(wrapper.text()).toContain('Code 2')
      expect(wrapper.text()).not.toContain('Specific uncertainties')
    })
})

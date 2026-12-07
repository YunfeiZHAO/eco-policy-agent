import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import CodingDecision from '../CodingDecision.vue'
import EvidenceAudit from '../EvidenceAudit.vue'
import RelevanceEvidence from '../RelevanceEvidence.vue'
import { diagnosticText } from '../../utils/diagnosticPresentation.js'

describe('1207 English presentation without changing saved evidence or decisions', () => {
  it('renders saved program review messages in English while preserving the original Result', () => {
    const result = {
      result_decision: { code: 2, reason: 'The provision establishes an obligation.' },
      post_review: { status: 'needs_review', issues: [
        { message: 'Result 的引文与对应原文不匹配。' },
      ], incomplete_reasons: ['逻辑复核未完成：TimeoutError'] },
      raw_model_output: 'Original response retained unchanged.',
    }
    const before = JSON.stringify(result)
    const wrapper = mount(CodingDecision, { props: { result } })
    expect(wrapper.text()).toContain('Code 2')
    expect(wrapper.text()).toContain('Human review required')
    expect(wrapper.text()).toContain('The Result quotation does not match the corresponding source text.')
    expect(wrapper.text()).toContain('The logic review is incomplete: TimeoutError')
    expect(wrapper.text()).not.toMatch(/\p{Script=Han}/u)
    expect(JSON.stringify(result)).toBe(before)
  })

  it('translates Judge diagnostics without translating source quotations or assigning review status', () => {
    const originalQuote = '无法确定所属 Article'
    const result = { assigned_code: 0, reasoning: 'No applicable duty was found.',
      citations: [{ chunk_id: 'A', quote: originalQuote }],
      scope_validation_errors: ['范围检查 A：缺少明确的范围判断状态。'],
      delivery_gaps: [{ message: '输出遗漏或留空字段：scope_checks' }],
    }
    const before = JSON.stringify(result)
    const wrapper = mount(CodingDecision, { props: { judge: true, result } })
    expect(wrapper.find('.judge-references').text()).toContain(originalQuote)
    expect(wrapper.find('.judge-uncertainties').text()).toContain('Scope check A: An explicit scope-assessment status is missing.')
    expect(wrapper.find('.judge-uncertainties').text()).toContain('Missing or empty output field: scope_checks')
    expect(wrapper.find('.judge-uncertainties').text()).not.toMatch(/\p{Script=Han}/u)
    expect(wrapper.find('.review-state').exists()).toBe(false)
    expect(JSON.stringify(result)).toBe(before)
  })

  it('keeps reference IDs and original audit responses when displaying translated errors', () => {
    const raw = '原始模型回复必须原样保留。'
    const result = { assigned_code: null, review_kind: 'citation_validation',
      raw_model_output: raw,
      citation_validation_errors: ['第 2 条引用：引用编号不在已提供原文中。'],
      scope_validation_errors: ['范围检查 E7：未解释 Article 4 指向的范围。'],
    }
    const before = JSON.stringify(result)
    const wrapper = mount(EvidenceAudit, { props: { result } })
    expect(wrapper.text()).toContain('Citation 2: The citation ID is not among the supplied source texts.')
    expect(wrapper.text()).toContain('Scope check E7: The scope addressed by Article 4 was not explained.')
    expect(wrapper.find('blockquote').text()).toBe(raw)
    expect(JSON.stringify(result)).toBe(before)
  })

  it('preserves uploaded text and unknown free-form content without requesting translation', () => {
    const source = '各方应保护个人信息。'
    const evaluation = { best_chunks: [{ id: 'A', content: source, metadata: {} }], judge_candidate_ids: ['A'] }
    const wrapper = mount(RelevanceEvidence, { props: { evaluation } })
    expect(wrapper.find('.evidence-original').text()).toBe(source)
    expect(diagnosticText(source)).toBe(source)
    expect(diagnosticText(null)).toBeNull()
  })
})

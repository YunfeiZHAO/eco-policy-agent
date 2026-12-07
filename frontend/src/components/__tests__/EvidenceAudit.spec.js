import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import EvidenceAudit from '../EvidenceAudit.vue'

it('shows omitted output without hiding a retained code or claiming a re-answer', () => {
  const wrapper = mount(EvidenceAudit, { props: { result: {
    assigned_code: '2', review_required: true,
    delivery_gaps: [{ stage: 'result', field: 'scope_checks.reasoning', chunk_id: 'E2',
      message: '适用范围解释未提供.' }],
  } } })
  expect(wrapper.text()).toContain('Code 2 · Human review pending')
  expect(wrapper.text()).toContain('Output gaps · Existing decisions retained; no repeat response requested')
  expect(wrapper.text()).toContain('scope_checks.reasoning')
  expect(wrapper.text()).toContain('适用范围解释未提供')
  expect(wrapper.text()).toContain('E2')
})

describe('EvidenceAudit', () => {
  it('records unread next-hop references without treating them as automatic coding failure', () => {
    const wrapper = mount(EvidenceAudit, { props: { evaluation: {
      context_hop_limit: 1, unfollowed_references: [{ chunk_id: 'article-2',
        target_node_id: 'article-3', expression: 'ARTICLE 3', status: 'beyond_first_hop' }],
    } } })
    expect(wrapper.text()).toContain('Unread references (1)')
    expect(wrapper.text()).toContain('ARTICLE 3')
    expect(wrapper.text()).toContain('Further references in the retrieved source were not followed')
    expect(wrapper.text()).toContain('Judges assess their impact on coding')
  })
  it('keeps the primary code visible while an influential external reference is unresolved', () => {
    const wrapper = mount(EvidenceAudit, { props: { result: {
      assigned_code: '2', review_required: true, review_kind: 'reference_context',
      code_validated: false, code_withheld: false,
      basis_validation: { status: 'provisional', reason: '主文明确有义务，外部例外条款尚未取得.', proofs: [] },
    } } })
    expect(wrapper.text()).toContain('Code 2 · Human review pending')
    expect(wrapper.text()).toContain('Main text supports the code; additional references await review')
    expect(wrapper.text()).not.toContain('No code assigned')
  })
  it('keeps a source-backed code visible when its citation delivery needs review', () => {
    const wrapper = mount(EvidenceAudit, { props: { result: {
      assigned_code: '2', review_required: true, review_kind: 'citation_validation',
      basis_validation: { status: 'supported', reason: '原文明确要求采取措施.', proofs: [] },
      code_withheld: false,
    } } })
    expect(wrapper.text()).toContain('Code 2 · Human review pending')
    expect(wrapper.text()).toContain('Supported by source text')
    expect(wrapper.text()).not.toContain('No code assigned')
  })

  it('never displays a withheld draft as a suggested answer even if a stale value exists', () => {
    const wrapper = mount(EvidenceAudit, { props: { result: {
      assigned_code: null, model_proposed_code: '2', review_required: true,
      review_kind: 'substantive_basis', code_withheld: true,
      basis_validation: { status: 'unsupported', reason: '引用章节的正文没有提供.' },
    } } })
    expect(wrapper.text()).toContain('No code assigned')
    expect(wrapper.text()).toContain('both the code and suggested code remain unassigned')
    expect(wrapper.text()).not.toContain('Model-suggested code 2')
  })
  it('shows competing codes, their sources and unresolved interpretation while retaining the final code', () => {
    const wrapper = mount(EvidenceAudit, { props: { result: {
      assigned_code: '2', coding_status: 'coded', review_required: true, review_kind: 'judge_disagreement',
      judge_disagreement: { detected: true, status: 'unresolved',
        judge_codes: [{ judge_id: 'J1', agent: 'Evidence Judge', code: '2' }, { judge_id: 'J3', agent: 'Scope Judge', code: '1' }],
        positions: [{ judge_id: 'J3', code: '1', assessment: 'supported', evidence_chunk_ids: ['soft'],
          reasoning: 'The general cooperation provision supports a soft interpretation.' }],
        resolution_reason: 'Whether the sectoral obligation covers this question remains unresolved.' },
    }, evaluation: { best_chunks: [{ id: 'soft', metadata: { page_num: 9, section_path: ['Article 3'] } }] } } })
    expect(wrapper.text()).toContain('Code 2 · Human review pending')
    expect(wrapper.text()).toContain('Judge coding disagreement · Human review still required')
    expect(wrapper.text()).toContain('J3 · Code 1 · This code remains supported by source text')
    expect(wrapper.text()).toContain('Page 9 · Article 3')
    expect(wrapper.text()).toContain('Whether the sectoral obligation covers this question remains unresolved.')
  })

  it('shows resolved disagreement without falsely labelling the code for review', () => {
    const wrapper = mount(EvidenceAudit, { props: { result: {
      assigned_code: '2', coding_status: 'coded', review_required: false,
      judge_disagreement: { detected: true, status: 'resolved', positions: [
        { judge_id: 'J3', code: '1', assessment: 'rejected', reasoning: 'The mandatory rule controls the question.' },
      ], resolution_reason: 'The codebook requires the applicable mandatory obligation.' },
    } } })
    expect(wrapper.text()).toContain('Judge coding disagreement · Resolution rationale provided')
    expect(wrapper.text()).toContain('Reason for rejection provided')
    expect(wrapper.text()).not.toContain('Human review pending')
  })
  it('shows scope reasoning and resolved this-Title references separately from keyword relevance', () => {
    const wrapper = mount(EvidenceAudit, { props: { evaluation: {
      best_chunks: [{ id: 'exception', metadata: { page_num: 205, section_path: ['Title IV', 'Chapter 7', 'Article 167'],
        scope_references: [{ reference_id: 'ref1', expression: 'this Title', target_heading: 'TITLE IV Electronic Commerce' }] } }],
      evidence_groups: [{ scope_checks: [{ chunk_id: 'exception', status: 'applies',
        reasoning: 'The exception covers Title IV, which contains electronic commerce.',
        references: [{ reference_id: 'ref1', target_node_id: 'title4', reasoning: 'This Title refers to the containing Title IV.' }],
        basis_quote: 'Nothing in this Title prevents necessary privacy measures.' }] }],
    } } })
    expect(wrapper.text()).toContain('Location and scope assessments')
    expect(wrapper.text()).toContain('this Title → TITLE IV Electronic Commerce')
    expect(wrapper.text()).toContain('Page 205 · Title IV > Chapter 7 > Article 167')
    expect(wrapper.text()).toContain('Applies to this question')
  })
  it('shows relevance quote failures separately from missing treaty evidence', () => {
    const wrapper = mount(EvidenceAudit, { props: { evaluation: {
      validation_errors: ['原文引用未通过核对: privacy'], missing_evidence: [],
      bundle_evaluations: [{ output: { raw_model_output: 'actual original reply' },
        validation_errors: ['原文引用未通过核对: privacy'] }],
    } } })
    expect(wrapper.text()).toContain('Source citation and evidence-relationship checks')
    expect(wrapper.text()).toContain('actual original reply')
    expect(wrapper.text()).not.toContain('Additional evidence needed')
  })
  it('distinguishes citation review from uncertainty and preserves the model suggestion', () => {
    const wrapper = mount(EvidenceAudit, { props: { result: {
      assigned_code: null, coding_status: 'needs_review', review_kind: 'citation_validation',
      model_proposed_code: '2', raw_model_output: '{"final_code":"2"}',
      citation_validation_errors: ['缺少可核对的引用'],
    } } })
    expect(wrapper.text()).toContain('Model-suggested code 2')
    expect(wrapper.text()).not.toContain('当前证据不足以确定编码')
    expect(wrapper.text()).toContain('缺少可核对的引用')
  })
  it('shows an empty code as review rather than a negative or soft code', () => {
    const wrapper = mount(EvidenceAudit, { props: { result: {
      assigned_code: null, coding_status: 'needs_review', missing_evidence: ['Applicable data-flow exception'],
    } } })
    expect(wrapper.text()).toContain('Human review pending · No code assigned')
    expect(wrapper.text()).toContain('Applicable data-flow exception')
  })

  it('shows the primary code with an independent review flag after citation failure', () => {
    const wrapper = mount(EvidenceAudit, { props: { result: {
      assigned_code: '2', coding_status: 'coded', review_required: true,
      review_status: 'needs_review', review_kind: 'citation_validation', code_validated: false,
      review_reasons: ['Chapter 13 could not be located'],
      model_proposed_code: '2',
    } } })
    expect(wrapper.text()).toContain('Code 2 · Human review pending')
    expect(wrapper.text()).toContain('Chapter 13 could not be located')
    expect(wrapper.text()).not.toContain('No code assigned')
    expect(wrapper.text()).not.toContain('模型建议编码')
  })

  it('keeps zero visible when its source coverage still needs review', () => {
    const wrapper = mount(EvidenceAudit, { props: { result: {
      assigned_code: '0', coding_status: 'coded', review_required: true,
      review_kind: 'decision_validation', review_reasons: ['定义条款尚未读全'],
    } } })
    expect(wrapper.text()).toContain('Code 0 · Human review pending')
    expect(wrapper.text()).toContain('定义条款尚未读全')
    expect(wrapper.text()).not.toContain('No code assigned')
  })

  it('shows the specific missing material and its effect without inventing a suggestion', () => {
    const wrapper = mount(EvidenceAudit, { props: { result: {
      assigned_code: null, coding_status: 'needs_review', review_kind: 'material_gap', model_proposed_code: null,
      review_gaps: [{ missing_material: 'Article 2 definition of electronic transmission',
        why_material: 'The definition may expressly include content and change the code.',
        search_query: 'Article 2 electronic transmission content definition' }],
    } } })
    expect(wrapper.text()).toContain('Article 2 definition of electronic transmission')
    expect(wrapper.text()).toContain('The definition may expressly include content and change the code.')
    expect(wrapper.text()).not.toContain('Model-suggested code null')
  })

  it('shows a verified negative examination without requiring an affirmative article', () => {
    const wrapper = mount(EvidenceAudit, { props: { result: {
      assigned_code: '0', coding_status: 'coded', absence_verified: true,
      negative_assessment: { scope_ids: ['chapter1'], scope_reason: 'The complete e-commerce chapter was examined.',
        reasoning: 'Neither the rule nor its definition mentions content.', checked_expressions: ['content'] },
      verification_coverage: { scopes: [{ scope_id: 'chapter1', heading: 'Electronic Commerce', complete: true, required_unit_count: 2 }] },
    } } })
    expect(wrapper.text()).toContain('Checks supporting code 0')
    expect(wrapper.text()).toContain('Source-scope coverage verified')
    expect(wrapper.text()).toContain('Neither the rule nor its definition mentions content.')
    expect(wrapper.text()).not.toContain('Human review pending')
  })

  it('shows direct and supplementary original quotations with their locations and connection', () => {
    const wrapper = mount(EvidenceAudit, { props: { evaluation: {
      evidence_groups: [{ chunk_ids: ['flow', 'exception'], direct_chunk_ids: ['flow'],
        quotes: [{ chunk_id: 'flow', quote: 'Each Party shall permit data transfer.' },
          { chunk_id: 'exception', quote: 'Article 1 is subject to necessary privacy measures.' }],
        connections: [{ relationship: 'Exception applies to Article 1', quote: 'Article 1 is subject to' }],
      }],
      best_chunks: [{ id: 'flow', metadata: { page_num: 17, section_path: ['Chapter 4', 'Article 1'] } }],
    } } })
    expect(wrapper.text()).toContain('Direct evidence')
    expect(wrapper.text()).toContain('Supporting evidence')
    expect(wrapper.text()).toContain('Page 17 · Chapter 4 > Article 1')
    expect(wrapper.text()).toContain('Exception applies to Article 1')
    expect(wrapper.findAll('blockquote')).toHaveLength(3)
  })

  it('shows resolved chapter titles and unresolved references transparently', () => {
    const wrapper = mount(EvidenceAudit, { props: { context: { cross_references: [
      { reference: 'Chapter 11', resolved_title: 'Intellectual Property', status: 'resolved' },
      { reference: 'Chapter 99', status: 'unresolved' },
    ] } } })
    expect(wrapper.text()).toContain('Chapter 11 → Intellectual Property')
    expect(wrapper.text()).toContain('Chapter 99 → unresolved')
  })
})


it('shows a nonblocking Article location signal without marking the code for review', () => {
  const wrapper = mount(EvidenceAudit, { props: {
    evaluation: { article_location_reviews: [{ chunk_id: 'raw', message: '无法确定所属 Article', blocking: false }] },
    result: { assigned_code: '1', coding_status: 'coded', review_required: false },
  } })
  expect(wrapper.text()).toContain('The containing Article could not be determined')
  expect(wrapper.text()).toContain('Original text retained; coding unaffected')
  expect(wrapper.text()).not.toContain('No code assigned')
  expect(wrapper.text()).not.toContain('Human review pending')
})

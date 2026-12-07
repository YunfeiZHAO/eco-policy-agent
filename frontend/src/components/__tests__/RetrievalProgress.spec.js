import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import RetrievalProgress from '../RetrievalProgress.vue'

describe('separate search and context progress', () => {
  it('shows first-hop supplementation separately from the derived batch bound', () => {
    const wrapper = mount(RetrievalProgress, { props: { evaluation: {
      retrieval_summary: { search_rounds: 3, search_round_limit: 3, context_batches: 2,
        context_batch_limit: 3, context_hop_limit: 1, relevance_evaluations: 2 },
    } } })
    expect(wrapper.text()).toContain('引用补取 2/3 批')
    expect(wrapper.text()).toContain('只执行 Relevance 对检索候选提出的一阶补取')
    expect(wrapper.text()).toContain('不继续追取补回原文中的引用')
  })
  it('distinguishes Article replacement from metadata-only containers', () => {
    const wrapper = mount(RetrievalProgress, { props: { evaluation: {
      retrieval_summary: { search_rounds: 1, search_round_limit: 3, context_batches: 1,
        relevance_evaluations: 1, replaced_fragments: 3, metadata_containers: 1 },
    } } })
    expect(wrapper.text()).toContain('全文替换子片段 3 段')
    expect(wrapper.text()).toContain('每次下游输入中仅保留一份全文')
    expect(wrapper.text()).toContain('大结构 1 项仅提供metadata和目录')
  })

  it('shows supplements going directly to Judges without claiming unchanged text', () => {
    const wrapper = mount(RetrievalProgress, { props: { evaluation: {
      evidence_attempts: [{ attempt: 1, kind: 'context', context_batch: 1,
        returned_count: 2, new_results: 2, num_results: 5, reassessed: false,
        screened_count: 0, skip_reason: 'supplement_direct_to_judges' }],
    } } })
    expect(wrapper.text()).toContain('补取原文直接交给 Judge，不再判断相关性')
    expect(wrapper.text()).not.toContain('正文和关联未变化')
  })

  it('separates completing a search plan from exhaustive agreement coverage', () => {
    const wrapper = mount(RetrievalProgress, { props: { evaluation: {
      retrieval_summary: { search_rounds: 3, search_round_limit: 3, context_batches: 1,
        relevance_evaluations: 2, screened_candidates: 7, stop_reason: 'search_plan_completed' },
      search_coverage: { unexecuted_queries: [], failed_queries: [], query_plan: [
        { query: 'data privacy', method: 'bm25', status: 'executed' },
      ] },
    } } })
    expect(wrapper.text()).toContain('新候选筛选 7 段')
    expect(wrapper.text()).toContain('本次搜索计划已完成；不代表全协定相关条款已找全')
    expect(wrapper.text()).toContain('bm25 · 已执行：data privacy')
    expect(wrapper.text()).not.toContain('已有足够证据')
  })

  it('displays omitted and failed searches when the budget stops collection', () => {
    const wrapper = mount(RetrievalProgress, { props: { evaluation: {
      search_coverage: { unexecuted_queries: [{ query: 'exception' }], failed_queries: [{}],
        query_plan: [{ query: 'exception', method: 'hybrid', status: 'pending' }] },
    } } })
    expect(wrapper.text()).toContain('尚未执行 1 项搜索')
    expect(wrapper.text()).toContain('失败 1 项')
    expect(wrapper.text()).toContain('hybrid · 未执行：exception')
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
    expect(wrapper.text()).toContain('正式搜索 1/3 轮')
    expect(wrapper.text()).toContain('引用补取 1 批（按需补齐）')
    expect(wrapper.text()).not.toContain('/null')
    expect(wrapper.text()).toContain('第 1 批引用补取')
    expect(wrapper.text()).toContain('实际新增 0 段')
    expect(wrapper.text()).toContain('复用已有评估')
    expect(wrapper.text()).not.toContain('第 2 轮正式搜索')
  })

  it('displays more than two supplement batches without inventing a limit', () => {
    const wrapper = mount(RetrievalProgress, { props: { evaluation: {
      retrieval_summary: { search_rounds: 1, search_round_limit: 3,
        context_batches: 6, context_batch_limit: null, relevance_evaluations: 7 },
    } } })
    expect(wrapper.text()).toContain('引用补取 6 批（按需补齐）')
    expect(wrapper.text()).toContain('正式搜索 1/3 轮')
    expect(wrapper.text()).not.toContain('6/2')
  })

  it('shows a missing-original stop as a gap rather than completed coverage', () => {
    const wrapper = mount(RetrievalProgress, { props: { evaluation: {
      retrieval_summary: { search_rounds: 1, search_round_limit: 3,
        context_batches: 1, context_batch_limit: null, relevance_evaluations: 1,
        stop_reason: 'context_unresolved' },
    } } })
    expect(wrapper.text()).toContain('部分必要原文未取得')
    expect(wrapper.text()).not.toContain('必要补取已处理')
  })

  it('labels historical mixed rounds without claiming they were formal searches', () => {
    const wrapper = mount(RetrievalProgress, { props: { evaluation: {
      retrieval_attempts: [{ attempt: 0, num_results: 5 }, { attempt: 1, num_results: 7 }],
    } } })
    expect(wrapper.text()).toContain('历史检索／补取记录 2')
    expect(wrapper.text()).not.toContain('第 2 轮正式搜索')
  })
})


it('shows collection followed by one combined screening stage', () => {
  const wrapper = mount(RetrievalProgress, { props: { evaluation: {
    evidence_attempts: [
      { attempt: 0, kind: 'search', search_round: 1, reassessed: false, skip_reason: 'awaiting_combined_screening' },
      { attempt: 3, kind: 'screening', search_round: 3, reassessed: true, screened_count: 12 },
    ],
  } } })
  expect(wrapper.text()).toContain('等待全部搜索完成后统一筛选')
  expect(wrapper.text()).toContain('全部搜索完成后的统一筛选')
  expect(wrapper.text()).not.toContain('复用已有评估')
})

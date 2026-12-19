// Presentation only: use the saved handoff and decisions, never infer relevance from scores.
export function finalEvidence(evaluation) {
  if (!Array.isArray(evaluation?.best_chunks) || !Array.isArray(evaluation?.judge_candidate_ids)) return null
  const accepted = new Set(evaluation.judge_candidate_ids)
  const excluded = new Set(evaluation.excluded_chunk_ids || [])
  return evaluation.best_chunks.filter(chunk => {
    const id = chunk.id || chunk.metadata?.chunk_id
    return accepted.has(id) && !excluded.has(id)
  })
}

export function judgeResults(output) {
  if (Array.isArray(output)) return output.filter(item => item && typeof item === 'object' && !Array.isArray(item))
  if (!output || typeof output !== 'object') return []
  if (Array.isArray(output.judges)) return judgeResults(output.judges)
  if (Array.isArray(output.output)) return judgeResults(output.output)
  if ('assigned_code' in output || 'reasoning' in output) return [output]
  return Object.entries(output)
    .filter(([key, value]) => /^(accuracy|compliance|completeness|consistency|relevance|judge)(_|$)/.test(key)
      && value && typeof value === 'object' && !Array.isArray(value))
    .map(([key, value]) => ({ ...value, judge_type: value.judge_type || key }))
}

export function decisionCode(result = {}) {
  if (result.result_decision && Object.hasOwn(result.result_decision, 'code')) {
    return result.result_decision.code ?? null
  }
  // An explicit null is a withheld decision, even if the raw model proposed a code.
  const code = Object.hasOwn(result, 'assigned_code') ? result.assigned_code : result.final_code
  return code === undefined || code === null || code === '' ? null : code
}

export function decisionReason(result = {}) {
  if (result.result_decision && typeof result.result_decision.reason === 'string') return result.result_decision.reason
  for (const key of ['code_explanation', 'reasoning', 'synthesis_reasoning', 'rationale', 'feedback',
    'explanation', 'final_answer', 'answer', 'analysis', 'summary', 'evaluation', 'review', 'detailed_feedback']) {
    if (typeof result[key] === 'string' && result[key].trim()) return result[key].trim()
  }
  return ''
}

export function reviewState(result = {}) {
  if (result.post_review) return ({ trusted: 'clear', needs_review: 'required', incomplete: 'incomplete' })[result.post_review.status] || 'incomplete' 
  if (result.review_required === true || result.code_withheld === true
    || result.coding_status === 'needs_review' || result.review_status === 'needs_review') return 'required'
  if (result.review_required === false && decisionCode(result) !== null) return 'clear'
  return 'unknown'
}

export function sourceName(chunk) {
  const path = chunk.metadata?.source || chunk.source || ''
  return String(path).split(/[\\/]/).pop().replace(/^[a-f0-9]{32}_/i, '') || 'Source not recorded'
}

export function evidenceTitle(chunk, index) {
  const meta = chunk.metadata || {}
  return meta.section_title || [meta.article_heading, meta.article_title].filter(Boolean).join(' ') || `Evidence ${index + 1}`
}

export function evidencePages(chunk) {
  const { page_num: start, page_end: end } = chunk.metadata || {}
  if (!start) return ''
  return end && end !== start ? `Pages ${start}–${end}` : `Page ${start}`
}

export function nullDecisionLabel(result = {}) {
  const reason = result.result_decision?.null_reason ?? result.null_reason
  return ({ no_relevant_evidence: 'No relevant evidence found', missing_required_material: 'Required material pending' })[reason]
    || (result.result_call_error || result.coding_status === 'result_output_error' ? 'Result did not complete coding' : 'No code assigned')
}

export function reviewMessages(result = {}) {
  const report = result.post_review
  if (!report) return []
  return [...new Set([
    ...(report.issues || []).map(item => item.message),
    ...(report.incomplete_reasons || []),
  ].filter(item => typeof item === 'string' && item.trim()))]
}

export function requiredMaterials(result = {}) {
  if (decisionCode(result) !== null || (result.result_decision?.null_reason ?? result.null_reason) !== 'missing_required_material') return []
  const gaps = result.result_decision?.review_gaps ?? result.review_gaps ?? []
  return Array.isArray(gaps) ? gaps.filter(item => item && typeof item === 'object') : []
}

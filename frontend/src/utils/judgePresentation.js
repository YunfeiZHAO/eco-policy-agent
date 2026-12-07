// Show the Judge's own sources and uncertainties without assigning review status.
function list(value) {
  return Array.isArray(value) ? value : value === undefined || value === null || value === '' ? [] : [value]
}

function noteText(value) {
  if (typeof value === 'string') return value.trim()
  if (Array.isArray(value)) return value.map(noteText).filter(Boolean).join('; ')
  if (!value || typeof value !== 'object') return ''
  const fields = ['missing_material', 'why_material', 'message', 'reason', 'reasoning',
    'description', 'concern', 'limitation', 'locator', 'search_query', 'target_node_id', 'scope_id']
  return [...new Set(fields.map(key => noteText(value[key])).filter(Boolean))].join('; ')
}

export function judgeUncertainties(result = {}) {
  const notes = []
  for (const key of ['uncertainties', 'concerns', 'limitations', 'robustness_concerns',
    'unresolved_issues', 'review_gaps', 'review_reasons', 'scope_validation_errors', 'delivery_gaps']) {
    notes.push(...list(result[key]).map(noteText))
  }
  // Saved Judge replies may contain self-written review reports. Show their
  // concrete concerns as opinions, never their approval or review status.
  notes.push(...list(result.post_review?.issues).map(noteText))
  notes.push(...list(result.post_review?.incomplete_reasons).map(noteText))
  for (const packet of list(result.batch_assessments)) {
    if (packet && typeof packet === 'object') notes.push(...judgeUncertainties(packet))
  }
  return [...new Set(notes.filter(Boolean))]
}

export function judgeReferences(result = {}) {
  const references = []
  const catalogue = list(result.evidence_bindings?.catalogue)
  for (const key of ['citations', 'key_evidence', 'key_supporting_evidence', 'evidence']) {
    for (const item of list(result[key])) {
      if (typeof item === 'string' && item.trim()) references.push({ label: '', text: item.trim() })
      else if (item && typeof item === 'object') {
        const heading = catalogue.find(entry => entry.chunk_id === item.chunk_id)?.heading
        const label = item.section_title || item.article_heading || heading || item.chunk_id || ''
        const text = item.quote || item.content || item.text || item.excerpt || item.evidence || ''
        if (typeof text === 'string' && (label || text.trim())) references.push({ label: String(label), text: text.trim() })
      }
    }
  }
  for (const packet of list(result.batch_assessments)) {
    if (packet && typeof packet === 'object') references.push(...judgeReferences(packet))
  }
  return references.filter((item, index) => references.findIndex(other =>
    other.label === item.label && other.text === item.text) === index)
}

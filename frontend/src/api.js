const BASE = import.meta.env.VITE_BACKEND_URL || ''
const MAX_RETRIES = 5
const RETRY_DELAY = 1000

async function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms))
}

async function fetchWithRetry(input, init, retries = MAX_RETRIES) {
  for (let i = 0; i <= retries; i++) {
    try {
      return await fetch(input, init)
    } catch (err) {
      if (i === retries) throw err
      await sleep(RETRY_DELAY * (i + 1))
    }
  }
}

async function request(method, path, body) {
  const opts = {
    method,
    headers: { 'Content-Type': 'application/json' },
  }
  if (body !== undefined) {
    opts.body = JSON.stringify(body)
  }
  const res = await fetchWithRetry(`${BASE}${path}`, opts)
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail || res.statusText)
  }
  return res.json()
}

async function upload(path, files) {
  const form = new FormData()
  for (const f of files) {
    form.append('files', f)
  }
  const res = await fetchWithRetry(`${BASE}${path}`, { method: 'POST', body: form })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail || res.statusText)
  }
  return res.json()
}

// Databases
export const listDatabases = () => request('GET', '/api/databases')
export const createDatabase = (data) => request('POST', '/api/databases', data)
export const getDatabase = (id) => request('GET', `/api/databases/${id}`)
export const updateDatabase = (id, data) => request('PATCH', `/api/databases/${id}`, data)
export const deleteDatabase = (id) => request('DELETE', `/api/databases/${id}`)
export const getDatabaseStats = (id) => request('GET', `/api/databases/${id}/stats`)
export const indexDocuments = (id, files) => upload(`/api/databases/${id}/index`, files)
export const listDocuments = (id) => request('GET', `/api/databases/${id}/documents`)
export const listChunks = (id, source, offset = 0, limit = 50) =>
  request('GET', `/api/databases/${id}/documents/${encodeURIComponent(source)}/chunks?offset=${offset}&limit=${limit}`)

// Retrieval
export const queryDocuments = (id, data) => request('POST', `/api/databases/${id}/query`, data)
export const getContext = (id, data) => request('POST', `/api/databases/${id}/context`, data)
export const explainQuery = (id, data) => request('POST', `/api/databases/${id}/explain`, data)
export const getAlpha = (id) => request('GET', `/api/databases/${id}/alpha`)
export const setAlpha = (id, alpha) => request('PUT', `/api/databases/${id}/alpha`, { alpha })
export const getFeatures = (id) => request('GET', `/api/databases/${id}/features`)
export const setFeatures = (id, data) => request('PUT', `/api/databases/${id}/features`, data)
export const runWorkflow = (id, data) => request('POST', `/api/databases/${id}/workflow/run`, data)
export const startWorkflow = (id, data) => request('POST', `/api/databases/${id}/workflow/start`, data)
export const getWorkflowRunStatus = (id, runId) => request('GET', `/api/databases/${id}/workflow/run/${runId}/status`)
export const getWorkflowStepInfo = (id, runId, stepN) => request('GET', `/api/databases/${id}/workflow/run/${runId}/step/${stepN}/info`)
export const confirmWorkflowDecompose = (id, runId, data) => request('POST', `/api/databases/${id}/workflow/run/${runId}/confirm`, data)
export const rerunWorkflow = (id, data) => request('POST', `/api/databases/${id}/workflow/rerun`, data)
export const startSingleAgent = (id, data) => request('POST', `/api/databases/${id}/single-agent/start`, data)
export const getSingleAgentRunStatus = (id, runId) => request('GET', `/api/databases/${id}/single-agent/run/${runId}/status`)
export const confirmSingleAgentDecompose = (id, runId, data) => request('POST', `/api/databases/${id}/single-agent/run/${runId}/confirm`, data)
export const confirmSingleAgentRetrieval = (id, runId, data) => request('POST', `/api/databases/${id}/single-agent/run/${runId}/retrieval-confirm`, data)
export const runWorkforce = (id, data) => request('POST', `/api/databases/${id}/workforce/run`, data)

// Agent
export const agentQuery = (id, data) => request('POST', `/api/databases/${id}/agent/query`, data)
export const agentChat = (id, data) => request('POST', `/api/databases/${id}/agent/chat`, data)

// History
export const getHistory = (id) => request('GET', `/api/databases/${id}/history`)
export const getHistoryRecord = (id, queryId) => request('GET', `/api/databases/${id}/history/${queryId}`)
export const submitFeedback = (id, queryId, rating, comment) =>
  request('PUT', `/api/databases/${id}/history/${queryId}/feedback`, { rating, comment })
export const annotateResult = (id, queryId, resultId, isGood) =>
  request('PUT', `/api/databases/${id}/history/${queryId}/results/${resultId}/annotate`, { is_good: isGood })
export const getWorkflowHistory = (id) => request('GET', `/api/databases/${id}/history?source=workflow`)
export const saveWorkflowName = (id, queryId, name) =>
  request('PUT', `/api/databases/${id}/history/${queryId}/name`, { name })
export const submitValidation = (id, queryId, rating, comment) =>
  request('PUT', `/api/databases/${id}/history/${queryId}/validation`, { rating, comment })
export const importHistory = (id, records) =>
  request('POST', `/api/databases/${id}/history/import`, { records })

// System
export const getApiKeys = () => request('GET', '/api/keys')
export const setApiKeys = (data) => request('PUT', '/api/keys', data)
export const getModels = () => request('GET', '/api/models')
export const getConfigOptions = () => request('GET', '/api/config')

// Providers
export const getProviders = () => request('GET', '/api/providers')
export const getProvider = (name) => request('GET', `/api/providers/${name}`)
export const updateProvider = (name, data) => request('PUT', `/api/providers/${name}`, data)

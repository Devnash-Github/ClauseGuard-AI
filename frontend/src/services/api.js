const API_URL = (import.meta.env.VITE_API_URL ?? 'http://localhost:8000').replace(/\/+$/, '')

const DEFAULT_TIMEOUT_MS = 15000

export class ApiError extends Error {
  constructor(message, status) {
    super(message)
    this.status = status
  }
}

function describeError(body, status) {
  if (typeof body?.detail === 'string') return body.detail
  if (Array.isArray(body?.detail)) return body.detail.map((d) => d.msg).join('. ')
  return `The request failed (status ${status}).`
}

async function send(path, { timeout = DEFAULT_TIMEOUT_MS, ...options } = {}) {
  let response
  try {
    response = await fetch(`${API_URL}${path}`, { signal: AbortSignal.timeout(timeout), ...options })
  } catch (error) {
    throw new ApiError(
      error.name === 'TimeoutError'
        ? 'The backend took too long to respond.'
        : 'Cannot reach the backend. Check that it is running.',
      0,
    )
  }
  if (!response.ok) {
    throw new ApiError(describeError(await response.json().catch(() => null), response.status), response.status)
  }
  return response
}

const json = async (path, options) => (await send(path, options)).json()

export const getHealth = () => json('/health', { timeout: 5000 })
export const getSystem = () => json('/api/system')
export const getDashboard = () => json('/api/dashboard')
export const getPlaybook = () => json('/api/playbook')
export const getReviewHistory = () => json('/api/review-history')
export const getContracts = () => json('/api/contracts')
export const getContract = (id) => json(`/api/contracts/${id}`)
export const getFindings = (id) => json(`/api/contracts/${id}/findings`)
export const startAnalysis = (id) => json(`/api/contracts/${id}/analyse`, { method: 'POST' })

export function uploadContract(file) {
  const body = new FormData()
  body.append('file', file)
  return json('/api/contracts/upload', { method: 'POST', body, timeout: 60000 })
}

/** Findings without a redline have their own decision endpoint. */
export function saveDecision(finding, decision) {
  const path = finding.redline ? `/api/redlines/${finding.redline.id}` : `/api/findings/${finding.id}`
  return json(`${path}/decision`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(decision),
    // A modification runs the validation agent before it returns.
    timeout: 120000,
  })
}

export async function downloadReview(id) {
  const response = await send(`/api/contracts/${id}/export`, { timeout: 60000 })
  const name = response.headers.get('Content-Disposition')?.match(/filename="(.+?)"/)?.[1]
  const url = URL.createObjectURL(await response.blob())
  const link = document.createElement('a')
  link.href = url
  link.download = name ?? 'contract_review.docx'
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

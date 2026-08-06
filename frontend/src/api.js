/**
 * API client.
 *
 * Credentials are held in React state for the lifetime of the tab and sent in
 * the POST body over HTTPS. They are never written to localStorage,
 * sessionStorage, cookies or the URL, so a refresh clears them (section 18).
 */

export class ApiError extends Error {
  constructor(message, { code = 'error', detail = null, recoverable = true, status = 0 } = {}) {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.detail = detail
    this.recoverable = recoverable
    this.status = status
  }
}

async function request(path, body, { signal } = {}) {
  let response
  try {
    response = await fetch(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal,
    })
  } catch (err) {
    if (err?.name === 'AbortError') throw err
    throw new ApiError('Could not reach the server. Check your connection and try again.', {
      code: 'network_error',
    })
  }

  let payload = null
  try {
    payload = await response.json()
  } catch {
    payload = null
  }

  if (!response.ok) {
    throw new ApiError(payload?.error || `Request failed (HTTP ${response.status}).`, {
      code: payload?.code || 'error',
      detail: payload?.detail ?? null,
      recoverable: payload?.recoverable ?? true,
      status: response.status,
    })
  }
  return payload
}

export const api = {
  validateCredentials: (credentials, opts) =>
    request('/api/credentials/validate', credentials, opts),

  uploadTranscript: async (file) => {
    const form = new FormData()
    form.append('file', file)
    let response
    try {
      response = await fetch('/api/transcript/upload', { method: 'POST', body: form })
    } catch {
      throw new ApiError('Could not upload the file. Check your connection and try again.', {
        code: 'network_error',
      })
    }
    const payload = await response.json().catch(() => null)
    if (!response.ok) {
      throw new ApiError(payload?.error || 'That file could not be read.', {
        code: payload?.code || 'unsupported_file',
        status: response.status,
      })
    }
    return payload
  },

  analyse: (body, opts) => request('/api/transcript/analyse', body, opts),
  generateHooks: (body, opts) => request('/api/hooks/generate', body, opts),
  research: (body, opts) => request('/api/hooks/research', body, opts),
  generateContent: (body, opts) => request('/api/content/generate', body, opts),
  regenerateSection: (body, opts) => request('/api/content/regenerate-section', body, opts),

  exportDocx: async (body) => {
    let response
    try {
      response = await fetch('/api/export/docx', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
    } catch {
      throw new ApiError('Could not reach the server to build the document.', {
        code: 'network_error',
      })
    }
    if (!response.ok) {
      const payload = await response.json().catch(() => null)
      throw new ApiError(payload?.error || 'The Word document could not be generated.', {
        code: payload?.code || 'export_failed',
        status: response.status,
      })
    }
    const blob = await response.blob()
    const disposition = response.headers.get('Content-Disposition') || ''
    const match = disposition.match(/filename="([^"]+)"/)
    return { blob, filename: match?.[1] || 'platform-text.docx' }
  },
}

export function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = filename
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  // Give the browser a beat to start the download before revoking.
  setTimeout(() => URL.revokeObjectURL(url), 2000)
}

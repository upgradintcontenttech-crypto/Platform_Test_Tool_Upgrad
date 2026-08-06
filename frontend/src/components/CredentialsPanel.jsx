import React, { useState } from 'react'
import { api, ApiError } from '../api.js'
import { Banner, Field, SectionCard, Spinner, StatusDot } from './ui.jsx'

const EMPTY = { openrouter_api_key: '', tinyfish_api_key: '', tinyfish_project_id: '' }

export default function CredentialsPanel({ credentials, setCredentials, status, setStatus }) {
  const [reveal, setReveal] = useState({ openrouter: false, tinyfish: false })
  const [checking, setChecking] = useState(false)
  const [result, setResult] = useState(null)
  const [error, setError] = useState(null)

  const update = (key) => (event) => {
    setCredentials({ ...credentials, [key]: event.target.value })
    // Any edit invalidates a previous check — the Generate button locks again.
    if (status !== 'idle') {
      setStatus('idle')
      setResult(null)
    }
  }

  const canTest =
    credentials.openrouter_api_key.trim().length > 0 &&
    credentials.tinyfish_api_key.trim().length > 0 &&
    !checking

  async function testConnections() {
    setChecking(true)
    setError(null)
    setStatus('checking')
    try {
      const data = await api.validateCredentials(credentials)
      setResult(data)
      setStatus(data.valid ? 'valid' : 'invalid')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Validation failed.')
      setStatus('invalid')
      setResult(null)
    } finally {
      setChecking(false)
    }
  }

  function clearAll() {
    setCredentials({ ...EMPTY })
    setStatus('idle')
    setResult(null)
    setError(null)
    setReveal({ openrouter: false, tinyfish: false })
  }

  return (
    <SectionCard
      step={1}
      title="Credentials"
      description="Bring your own keys. They stay in this tab and on the server only for the length of each request — never stored, never logged."
      right={
        <span className="flex items-center gap-2 text-sm text-ink-600">
          <StatusDot state={status} />
          {status === 'valid'
            ? 'Validated'
            : status === 'checking'
              ? 'Checking…'
              : status === 'invalid'
                ? 'Not validated'
                : 'Not checked'}
        </span>
      }
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field
          label="OpenRouter API key"
          htmlFor="openrouter-key"
          required
          hint="Used for GPT-5.6 Luna generation and tool calling."
        >
          <div className="flex gap-2">
            <input
              id="openrouter-key"
              className="input font-mono"
              type={reveal.openrouter ? 'text' : 'password'}
              autoComplete="off"
              spellCheck={false}
              placeholder="sk-or-v1-…"
              value={credentials.openrouter_api_key}
              onChange={update('openrouter_api_key')}
            />
            <button
              type="button"
              className="btn-secondary btn-xs shrink-0"
              onClick={() => setReveal((r) => ({ ...r, openrouter: !r.openrouter }))}
            >
              {reveal.openrouter ? 'Hide' : 'Show'}
            </button>
          </div>
        </Field>

        <Field
          label="TinyFish API key"
          htmlFor="tinyfish-key"
          required
          hint="Used for optional hook research. Required even when research is not called."
        >
          <div className="flex gap-2">
            <input
              id="tinyfish-key"
              className="input font-mono"
              type={reveal.tinyfish ? 'text' : 'password'}
              autoComplete="off"
              spellCheck={false}
              placeholder="tf_…"
              value={credentials.tinyfish_api_key}
              onChange={update('tinyfish_api_key')}
            />
            <button
              type="button"
              className="btn-secondary btn-xs shrink-0"
              onClick={() => setReveal((r) => ({ ...r, tinyfish: !r.tinyfish }))}
            >
              {reveal.tinyfish ? 'Hide' : 'Show'}
            </button>
          </div>
        </Field>

        <Field
          label="TinyFish project ID"
          htmlFor="tinyfish-project"
          hint="Optional. Only needed if your TinyFish account scopes requests by project."
        >
          <input
            id="tinyfish-project"
            className="input font-mono"
            type="password"
            autoComplete="off"
            spellCheck={false}
            value={credentials.tinyfish_project_id}
            onChange={update('tinyfish_project_id')}
          />
        </Field>
      </div>

      <div className="mt-5 flex flex-wrap items-center gap-3">
        <button type="button" className="btn-primary" onClick={testConnections} disabled={!canTest}>
          {checking ? <Spinner /> : null}
          {checking ? 'Testing…' : 'Test connections'}
        </button>
        <button type="button" className="btn-ghost" onClick={clearAll}>
          Clear credentials
        </button>
      </div>

      {error ? (
        <div className="mt-4">
          <Banner tone="error" title="Validation failed" onDismiss={() => setError(null)}>
            {error}
          </Banner>
        </div>
      ) : null}

      {result ? (
        <div className="mt-4 space-y-2">
          {[result.openrouter, result.tinyfish].map((provider) => (
            <div
              key={provider.provider}
              className={`flex items-start gap-2 rounded-lg border px-3 py-2 text-sm ${
                provider.valid
                  ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                  : 'border-red-200 bg-red-50 text-red-800'
              }`}
            >
              <span className="font-semibold capitalize">{provider.provider}:</span>
              <span className="min-w-0">{provider.message}</span>
            </div>
          ))}
          {result.valid ? (
            <p className="text-xs text-ink-500">Model: {result.model}</p>
          ) : (
            <p className="text-xs text-ink-500">
              Both providers must validate before content generation is enabled.
            </p>
          )}
        </div>
      ) : null}
    </SectionCard>
  )
}

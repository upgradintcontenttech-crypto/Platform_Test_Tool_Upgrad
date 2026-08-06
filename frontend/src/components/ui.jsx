import React from 'react'

export function Spinner({ className = 'h-4 w-4' }) {
  return (
    <svg className={`animate-spin ${className}`} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
      <path
        className="opacity-90"
        fill="currentColor"
        d="M4 12a8 8 0 0 1 8-8V0C5.4 0 0 5.4 0 12h4z"
      />
    </svg>
  )
}

const BANNER_STYLES = {
  error: 'border-red-200 bg-red-50 text-red-800',
  warning: 'border-amber-200 bg-amber-50 text-amber-900',
  success: 'border-emerald-200 bg-emerald-50 text-emerald-800',
  info: 'border-indigo-200 bg-indigo-50 text-indigo-900',
}

export function Banner({ tone = 'info', title, children, onDismiss }) {
  return (
    <div className={`rounded-lg border px-4 py-3 text-sm ${BANNER_STYLES[tone]}`} role={tone === 'error' ? 'alert' : 'status'}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          {title ? <p className="font-semibold">{title}</p> : null}
          {children ? <div className={title ? 'mt-1' : ''}>{children}</div> : null}
        </div>
        {onDismiss ? (
          <button
            type="button"
            onClick={onDismiss}
            className="shrink-0 rounded p-0.5 opacity-60 hover:opacity-100"
            aria-label="Dismiss"
          >
            ✕
          </button>
        ) : null}
      </div>
    </div>
  )
}

export function Field({ label, hint, htmlFor, children, required }) {
  return (
    <div>
      <label className="label" htmlFor={htmlFor}>
        {label}
        {required ? <span className="ml-1 text-red-600">*</span> : null}
      </label>
      {children}
      {hint ? <p className="hint">{hint}</p> : null}
    </div>
  )
}

export function SectionCard({ title, description, step, right, children }) {
  return (
    <section className="card">
      <header className="flex items-start justify-between gap-4 border-b border-ink-200 px-5 py-4">
        <div className="min-w-0">
          <h2 className="flex items-center gap-2 text-base font-semibold text-ink-900">
            {step != null ? (
              <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-ink-900 text-xs font-semibold text-white">
                {step}
              </span>
            ) : null}
            {title}
          </h2>
          {description ? <p className="mt-1 text-sm text-ink-500">{description}</p> : null}
        </div>
        {right ? <div className="shrink-0">{right}</div> : null}
      </header>
      <div className="px-5 py-5">{children}</div>
    </section>
  )
}

export function StatusDot({ state }) {
  const styles = {
    idle: 'bg-ink-300',
    checking: 'bg-amber-400 animate-pulse',
    valid: 'bg-emerald-500',
    invalid: 'bg-red-500',
  }
  return <span className={`inline-block h-2 w-2 shrink-0 rounded-full ${styles[state]}`} aria-hidden="true" />
}

export function ScoreBar({ value }) {
  const pct = Math.max(0, Math.min(100, value || 0))
  const tone = pct >= 80 ? 'bg-emerald-500' : pct >= 60 ? 'bg-indigo-500' : 'bg-amber-500'
  return (
    <div className="flex items-center gap-2">
      <div className="h-1.5 w-20 overflow-hidden rounded-full bg-ink-200">
        <div className={`h-full rounded-full ${tone}`} style={{ width: `${pct}%` }} />
      </div>
      <span className="tabular-nums text-xs font-medium text-ink-600">{pct.toFixed(0)}</span>
    </div>
  )
}

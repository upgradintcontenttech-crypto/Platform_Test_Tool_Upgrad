import React, { useState } from 'react'
import { Banner, ScoreBar, SectionCard, Spinner } from './ui.jsx'

function SourceBadge({ source }) {
  if (!source?.source_url) return null
  const label = [source.source_title, source.publisher].filter(Boolean).join(' — ') || source.source_url
  return (
    <div className="mt-3 rounded-md border border-indigo-200 bg-indigo-50 px-3 py-2 text-xs text-indigo-900">
      <div className="flex flex-wrap items-center gap-2">
        <span className="badge bg-indigo-600 text-white">Researched</span>
        {source.content_type ? <span className="text-indigo-700">{source.content_type}</span> : null}
        {source.confidence ? (
          <span className="text-indigo-600">confidence {(source.confidence * 100).toFixed(0)}%</span>
        ) : null}
      </div>
      {source.exact_quote ? (
        <p className="mt-1.5 italic">
          “{source.exact_quote}”{source.speaker ? ` — ${source.speaker}` : ''}
        </p>
      ) : null}
      <a
        href={source.source_url}
        target="_blank"
        rel="noopener noreferrer nofollow"
        className="mt-1.5 block truncate font-medium underline hover:text-indigo-700"
      >
        {label}
      </a>
      {source.publication_date ? (
        <p className="mt-0.5 text-indigo-600">Published {source.publication_date}</p>
      ) : null}
    </div>
  )
}

function HookCard({ hook, selected, onSelect, onEdit, onRegenerate, busy }) {
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState(hook.content)

  function save() {
    onEdit(hook.id, draft.trim() || hook.content)
    setEditing(false)
  }

  return (
    <article
      className={`flex flex-col rounded-xl border-2 bg-white p-4 transition-colors ${
        selected ? 'border-indigo-500 shadow-sm' : 'border-ink-200 hover:border-ink-300'
      }`}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="badge bg-ink-100 capitalize text-ink-700">{hook.type}</span>
          {hook.recommended ? (
            <span className="badge bg-emerald-100 text-emerald-800">★ Recommended</span>
          ) : null}
        </div>
        <ScoreBar value={hook.score} />
      </div>

      {editing ? (
        <textarea
          className="input mt-3 min-h-[110px] text-sm"
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          autoFocus
        />
      ) : (
        <p className="mt-3 flex-1 text-sm leading-relaxed text-ink-800">{hook.content}</p>
      )}

      {hook.score_reason && !editing ? (
        <p className="mt-2 text-xs italic text-ink-500">{hook.score_reason}</p>
      ) : null}

      <SourceBadge source={hook.source} />

      <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-ink-100 pt-3">
        {editing ? (
          <>
            <button type="button" className="btn-primary btn-xs" onClick={save}>
              Save
            </button>
            <button
              type="button"
              className="btn-ghost btn-xs"
              onClick={() => {
                setDraft(hook.content)
                setEditing(false)
              }}
            >
              Cancel
            </button>
          </>
        ) : (
          <>
            <button
              type="button"
              className={selected ? 'btn-secondary btn-xs' : 'btn-primary btn-xs'}
              onClick={() => onSelect(hook.id)}
              disabled={busy}
            >
              {selected ? '✓ Selected' : 'Select'}
            </button>
            <button
              type="button"
              className="btn-ghost btn-xs"
              onClick={() => {
                setDraft(hook.content)
                setEditing(true)
              }}
            >
              Edit
            </button>
            <button
              type="button"
              className="btn-ghost btn-xs"
              onClick={() => onRegenerate(hook.id)}
              disabled={busy}
            >
              Regenerate
            </button>
          </>
        )}
      </div>
    </article>
  )
}

export default function HookSelection({
  hooks,
  selectedId,
  onSelect,
  onEdit,
  onRegenerateOne,
  onRegenerateAll,
  onResearchMore,
  onContinue,
  busy,
  busyLabel,
  warnings,
  researchUsed,
  hasContent,
}) {
  if (!hooks.length) return null

  return (
    <SectionCard
      step={3}
      title="Choose a hook"
      description="Three distinct openings, scored on relevance, curiosity, originality, connector potential, clarity, accuracy and spoiler control."
      right={
        researchUsed ? (
          <span className="badge bg-indigo-100 text-indigo-800">TinyFish research used</span>
        ) : null
      }
    >
      {warnings?.length ? (
        <div className="mb-4 space-y-2">
          {warnings.map((warning, index) => (
            <Banner key={index} tone="warning">
              {warning}
            </Banner>
          ))}
        </div>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-3">
        {hooks.map((hook) => (
          <HookCard
            key={hook.id}
            hook={hook}
            selected={hook.id === selectedId}
            onSelect={onSelect}
            onEdit={onEdit}
            onRegenerate={onRegenerateOne}
            busy={busy}
          />
        ))}
      </div>

      <div className="mt-5 flex flex-wrap items-center gap-3 border-t border-ink-200 pt-5">
        <button type="button" className="btn-primary" onClick={onContinue} disabled={busy || !selectedId}>
          {busy && busyLabel === 'content' ? <Spinner /> : null}
          {hasContent ? 'Rebuild content from this hook' : 'Generate the rest of the content'}
        </button>
        <button type="button" className="btn-secondary" onClick={onRegenerateAll} disabled={busy}>
          {busy && busyLabel === 'hooks' ? <Spinner /> : null}
          Regenerate all hooks
        </button>
        <button type="button" className="btn-secondary" onClick={onResearchMore} disabled={busy}>
          {busy && busyLabel === 'research' ? <Spinner /> : null}
          Research more hooks
        </button>
      </div>
    </SectionCard>
  )
}

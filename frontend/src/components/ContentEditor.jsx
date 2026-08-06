import React, { useEffect, useRef, useState } from 'react'
import { Banner, SectionCard, Spinner } from './ui.jsx'

/** Internal labels — shown in the editor, never written to the export. */
const SECTIONS = [
  { key: 'hook', label: 'Hook', hint: '1–3 sentences. Curiosity, not explanation.' },
  { key: 'connector', label: 'Connector', hint: 'Exactly 2 or 3 sentences bridging the hook to the topic.' },
  { key: 'topic_introduction', label: 'Topic introduction', hint: 'Context before the video, without the spoilers.' },
  { key: '__video__', label: 'Video', hint: null },
  {
    key: 'video_summary',
    label: 'Video summary',
    hint: 'One passage: an opening that leads into 3–5 bullets, then a closing that carries the thread on. Lines starting with “- ” are the bullets.',
  },
  { key: 'next_topic_transition', label: 'Next-topic transition', hint: 'Contains “Next, you will explore …”.' },
]

const IMAGE_ANCHORS = {
  after_hook: 'hook',
  after_connector: 'connector',
  before_video: 'topic_introduction',
  after_video_summary: 'video_summary',
}

// The summary is validated in parts but edited as one block, so every part's
// issues surface on the single box.
const SUMMARY_SECTIONS = new Set([
  'video_summary',
  'video_summary_opening',
  'video_summary_closing',
  'key_takeaways',
])

function issuesFor(validation, key) {
  if (!validation?.issues) return []
  return validation.issues.filter((issue) => {
    if (issue.section === key) return true
    if (key === 'video_summary' && SUMMARY_SECTIONS.has(issue.section)) return true
    if (key === 'hook' && issue.section === 'hook_candidates') return true
    return false
  })
}

const BULLET_LINE = /^\s*[-•*]\s+/

/** {opening, key_takeaways, closing} -> one editable passage. */
export function composeSummary(summary) {
  if (!summary) return ''
  const parts = []
  if (summary.opening?.trim()) parts.push(summary.opening.trim())
  const bullets = (summary.key_takeaways || []).filter((b) => b?.trim())
  if (bullets.length) parts.push(bullets.map((b) => `- ${b.trim()}`).join('\n'))
  if (summary.closing?.trim()) parts.push(summary.closing.trim())
  return parts.join('\n\n')
}

/** The passage -> {opening, key_takeaways, closing}, split on the bullet run. */
export function parseSummary(text) {
  const lines = (text || '').split('\n')
  const first = lines.findIndex((l) => BULLET_LINE.test(l))

  if (first === -1) {
    // No bullets yet — keep everything as the opening rather than losing it.
    return { opening: (text || '').trim(), key_takeaways: [], closing: '' }
  }

  let last = first
  for (let i = first; i < lines.length; i += 1) {
    if (BULLET_LINE.test(lines[i])) last = i
  }

  return {
    opening: lines.slice(0, first).join('\n').trim(),
    key_takeaways: lines
      .slice(first, last + 1)
      .filter((l) => BULLET_LINE.test(l))
      .map((l) => l.replace(BULLET_LINE, '').trim())
      .filter(Boolean),
    closing: lines.slice(last + 1).join('\n').trim(),
  }
}

function ImageBlock({ image }) {
  if (!image?.enabled || !image.source) return null
  return (
    <figure className="my-4 rounded-lg border border-dashed border-ink-300 bg-ink-50 p-4 text-center">
      <img src={image.source} alt={image.caption || ''} className="mx-auto max-h-56 rounded object-contain" />
      {image.caption ? (
        <figcaption className="mt-2 text-xs italic text-ink-500">{image.caption}</figcaption>
      ) : null}
    </figure>
  )
}

function VideoPlaceholder({ title }) {
  return (
    <div className="my-2 rounded-xl border-2 border-dashed border-ink-300 bg-ink-100/60 px-6 py-8 text-center">
      <div className="mx-auto flex h-11 w-11 items-center justify-center rounded-full bg-ink-900 text-white">
        <svg viewBox="0 0 24 24" className="h-5 w-5 translate-x-[1px]" fill="currentColor" aria-hidden="true">
          <path d="M8 5v14l11-7z" />
        </svg>
      </div>
      <p className="mt-3 text-sm font-semibold text-ink-800">{title?.trim() || 'Your video appears here'}</p>
      <p className="mt-1 text-xs text-ink-500">
        The video already exists outside this app. This marks its place in the learning flow.
      </p>
    </div>
  )
}

/**
 * The whole summary in one textarea. Edited as continuous text; the backend
 * still receives the three parts, split on the bullet run.
 */
function SummaryBox({ summary, onChange }) {
  // Local draft so trailing newlines and half-typed bullets survive a keystroke
  // round-trip through parse/compose.
  const [draft, setDraft] = useState(() => composeSummary(summary))
  const lastEmitted = useRef(draft)

  // Adopt external changes (regenerate, undo) without clobbering local typing.
  useEffect(() => {
    const composed = composeSummary(summary)
    if (composed !== composeSummary(parseSummary(lastEmitted.current))) {
      setDraft(composed)
      lastEmitted.current = composed
    }
  }, [summary])

  function handle(event) {
    const next = event.target.value
    setDraft(next)
    lastEmitted.current = next
    onChange(parseSummary(next))
  }

  const parsed = parseSummary(draft)
  const count = parsed.key_takeaways.length
  const structureOk = parsed.opening && count >= 3 && count <= 5 && parsed.closing

  return (
    <div className="mt-3">
      <textarea
        className="input min-h-[260px] text-sm leading-relaxed"
        value={draft}
        onChange={handle}
        spellCheck
      />
      <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-ink-500">
        <span className={structureOk ? 'text-emerald-700' : 'text-amber-700'}>
          {structureOk ? '✓ Reads as one passage' : 'Structure incomplete'}
        </span>
        <span>Opening: {parsed.opening ? 'set' : 'missing'}</span>
        <span>
          Bullets: {count}
          {count < 3 || count > 5 ? ' (needs 3–5)' : ''}
        </span>
        <span>Closing: {parsed.closing ? 'set' : 'missing'}</span>
      </div>
    </div>
  )
}

function SectionBlock({ section, value, summary, onChange, onAction, busyKey, issues }) {
  const busy = busyKey === section.key
  const [instruction, setInstruction] = useState('')
  const [showInstruction, setShowInstruction] = useState(false)

  const errors = issues.filter((i) => i.severity === 'error')
  const warns = issues.filter((i) => i.severity === 'warning')

  return (
    <div className="border-b border-ink-200 px-5 py-5 last:border-b-0">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold uppercase tracking-wide text-ink-500">{section.label}</h3>
          {section.hint ? <p className="mt-0.5 text-xs text-ink-400">{section.hint}</p> : null}
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          {busy ? <Spinner className="h-4 w-4 text-ink-500" /> : null}
          <button type="button" className="btn-ghost btn-xs" onClick={() => onAction(section.key, 'regenerate', instruction)} disabled={busy}>
            Regenerate
          </button>
          <button type="button" className="btn-ghost btn-xs" onClick={() => onAction(section.key, 'shorten', instruction)} disabled={busy}>
            Shorten
          </button>
          <button type="button" className="btn-ghost btn-xs" onClick={() => onAction(section.key, 'improve', instruction)} disabled={busy}>
            Improve
          </button>
          <button
            type="button"
            className="btn-ghost btn-xs"
            onClick={() => setShowInstruction((v) => !v)}
            title="Add a one-off instruction for this section"
          >
            {showInstruction ? '− Note' : '+ Note'}
          </button>
        </div>
      </div>

      {showInstruction ? (
        <input
          className="input mt-3 text-xs"
          placeholder="Optional instruction for the next regenerate, e.g. “make it a question”"
          value={instruction}
          onChange={(event) => setInstruction(event.target.value)}
        />
      ) : null}

      {section.key === 'video_summary' ? (
        <SummaryBox summary={summary} onChange={onChange} />
      ) : (
        <textarea
          className="input mt-3 min-h-[90px] text-sm leading-relaxed"
          value={value || ''}
          onChange={(event) => onChange(event.target.value)}
        />
      )}

      {errors.map((issue, index) => (
        <p key={`e${index}`} className="mt-2 text-xs text-red-700">
          ⚠ {issue.message}
        </p>
      ))}
      {warns.map((issue, index) => (
        <p key={`w${index}`} className="mt-2 text-xs text-amber-700">
          {issue.message}
        </p>
      ))}
    </div>
  )
}

export default function ContentEditor({
  content,
  options,
  validation,
  warnings,
  onFieldChange,
  onSectionAction,
  onUndo,
  canUndo,
  onExport,
  busyKey,
  exporting,
  exportError,
  onDismissExportError,
}) {
  if (!content) return null

  const values = {
    hook: content.hook,
    connector: content.connector,
    topic_introduction: content.topic_introduction,
    next_topic_transition: content.next_topic_transition,
  }

  const errorCount = validation?.issues?.filter((i) => i.severity === 'error').length || 0
  const image = content.image?.enabled ? content.image : null
  const anchor = image ? IMAGE_ANCHORS[image.placement] : null

  return (
    <SectionCard
      step={4}
      title="Review and edit"
      description="Section labels are shown here for orientation only. They are not written to the exported document."
      right={
        <div className="flex items-center gap-2">
          <button type="button" className="btn-secondary btn-xs" onClick={onUndo} disabled={!canUndo}>
            ↶ Undo
          </button>
          <button type="button" className="btn-primary btn-xs" onClick={onExport} disabled={exporting}>
            {exporting ? <Spinner className="h-3 w-3" /> : null}
            Export Word
          </button>
        </div>
      }
    >
      <div className="-mx-5 -my-5">
        {validation && !validation.passed ? (
          <div className="px-5 pt-5">
            <Banner
              tone="warning"
              title={`${errorCount} content rule${errorCount === 1 ? '' : 's'} still unmet`}
            >
              The automatic repair pass could not clear everything. The flagged sections are marked
              below — edit or regenerate them before exporting.
            </Banner>
          </div>
        ) : validation?.repaired ? (
          <div className="px-5 pt-5">
            <Banner tone="success">Validation issues were found and repaired automatically.</Banner>
          </div>
        ) : null}

        {warnings?.length ? (
          <div className="space-y-2 px-5 pt-4">
            {warnings.map((warning, index) => (
              <Banner key={index} tone="warning">
                {warning}
              </Banner>
            ))}
          </div>
        ) : null}

        {exportError ? (
          <div className="px-5 pt-4">
            <Banner tone="error" title="Export failed" onDismiss={onDismissExportError}>
              {exportError}
            </Banner>
          </div>
        ) : null}

        <div className="mt-4">
          {SECTIONS.map((section) => {
            if (section.key === '__video__') {
              return (
                <div key="video" className="border-b border-ink-200 px-5 py-5">
                  <h3 className="text-sm font-semibold uppercase tracking-wide text-ink-500">
                    {section.label}
                  </h3>
                  <VideoPlaceholder title={options.video_title} />
                </div>
              )
            }
            return (
              <React.Fragment key={section.key}>
                <SectionBlock
                  section={section}
                  value={values[section.key]}
                  summary={section.key === 'video_summary' ? content.video_summary : null}
                  onChange={(next) => onFieldChange(section.key, next)}
                  onAction={onSectionAction}
                  busyKey={busyKey}
                  issues={issuesFor(validation, section.key)}
                />
                {anchor === section.key ? (
                  <div className="px-5">
                    <ImageBlock image={image} />
                  </div>
                ) : null}
              </React.Fragment>
            )
          })}
        </div>
      </div>
    </SectionCard>
  )
}

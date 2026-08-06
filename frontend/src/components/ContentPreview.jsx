import React, { useState } from 'react'
import { Banner, SectionCard, Spinner } from './ui.jsx'

/**
 * The finished platform text as one continuous flow — no section labels, in the
 * exact order and with the exact image placement the .docx export uses. What
 * you see here is what lands in the document.
 */

const IMAGE_ANCHORS = ['after_hook', 'after_connector', 'before_video', 'after_video_summary']

function Figure({ image }) {
  if (!image?.enabled || !image.source) return null
  return (
    <figure className="my-6">
      <img
        src={image.source}
        alt={image.caption || ''}
        className="mx-auto max-h-72 rounded-lg border border-ink-200 object-contain"
      />
      {image.caption ? (
        <figcaption className="mt-2 text-center text-xs italic text-ink-500">
          {image.caption}
        </figcaption>
      ) : null}
    </figure>
  )
}

function VideoBlock({ title }) {
  return (
    <div className="my-7 rounded-xl border-2 border-dashed border-ink-300 bg-ink-100/70 px-6 py-7 text-center">
      <div className="mx-auto flex h-10 w-10 items-center justify-center rounded-full bg-ink-900 text-white">
        <svg viewBox="0 0 24 24" className="h-4 w-4 translate-x-[1px]" fill="currentColor" aria-hidden="true">
          <path d="M8 5v14l11-7z" />
        </svg>
      </div>
      <p className="mt-2.5 text-sm font-semibold text-ink-800">
        {title?.trim() || 'Your video appears here'}
      </p>
    </div>
  )
}

function Paragraph({ children }) {
  const text = (children || '').trim()
  if (!text) return null
  return (
    <>
      {text.split(/\n{2,}/).map((block, index) => (
        <p key={index} className="mb-4 text-[15px] leading-7 text-ink-800">
          {block.trim()}
        </p>
      ))}
    </>
  )
}

function sourceLine(content) {
  const hook = content.hook_candidates?.find((h) => h.id === content.selected_hook_id)
  const src = hook?.source
  if (!src?.source_url) return null
  const label = [src.source_title, src.publisher].filter(Boolean).join(' — ') || src.source_url
  const date = src.publication_date ? `, ${src.publication_date}` : ''
  return { text: `Source: ${label}${date}.`, url: src.source_url }
}

export default function ContentPreview({
  content,
  options,
  validation,
  onExport,
  exporting,
  exportError,
  onDismissExportError,
  includeSourceLine,
  setIncludeSourceLine,
}) {
  const [wide, setWide] = useState(false)
  if (!content) return null

  const image = content.image?.enabled ? content.image : null
  const at = (placement) =>
    image && IMAGE_ANCHORS.includes(image.placement) && image.placement === placement ? image : null

  const source = sourceLine(content)
  const bullets = (content.video_summary.key_takeaways || []).filter((b) => b?.trim())

  const words = [
    content.hook,
    content.connector,
    content.topic_introduction,
    content.video_summary.opening,
    ...bullets,
    content.video_summary.closing,
    content.next_topic_transition,
  ]
    .join(' ')
    .trim()
    .split(/\s+/)
    .filter(Boolean).length

  const errorCount = validation?.issues?.filter((i) => i.severity === 'error').length || 0

  return (
    <SectionCard
      step={5}
      title="Preview and export"
      description="The finished text as the reader will meet it — no section labels, in export order."
      right={
        <div className="flex items-center gap-2">
          <button type="button" className="btn-secondary btn-xs" onClick={() => setWide((v) => !v)}>
            {wide ? 'Narrow' : 'Wide'}
          </button>
          <button type="button" className="btn-primary" onClick={onExport} disabled={exporting}>
            {exporting ? <Spinner className="h-3.5 w-3.5" /> : null}
            {exporting ? 'Building…' : 'Export to Word'}
          </button>
        </div>
      }
    >
      {exportError ? (
        <div className="mb-4">
          <Banner tone="error" title="Export failed" onDismiss={onDismissExportError}>
            {exportError}
          </Banner>
        </div>
      ) : null}

      {errorCount ? (
        <div className="mb-4">
          <Banner tone="warning">
            {errorCount} content rule{errorCount === 1 ? '' : 's'} still unmet. You can export
            anyway, but the flagged sections in the editor above are worth a look first.
          </Banner>
        </div>
      ) : null}

      <div className="rounded-xl border border-ink-200 bg-white p-6 sm:p-10 shadow-sm">
        <article className={`mx-auto ${wide ? 'max-w-none' : 'max-w-[62ch]'}`}>
          {options.video_title?.trim() ? (
            <h1 className="mb-6 text-2xl font-bold tracking-tight text-ink-900">
              {options.video_title.trim()}
            </h1>
          ) : null}

          <Paragraph>{content.hook}</Paragraph>
          <Figure image={at('after_hook')} />

          <Paragraph>{content.connector}</Paragraph>
          <Figure image={at('after_connector')} />

          <Paragraph>{content.topic_introduction}</Paragraph>
          <Figure image={at('before_video')} />

          <VideoBlock title={options.video_title} />

          {/* One passage: lead-in prose, the bullets it runs into, then prose. */}
          <Paragraph>{content.video_summary.opening}</Paragraph>
          {bullets.length ? (
            <ul className="mb-4 ml-1 list-disc space-y-1.5 pl-5 text-[15px] leading-7 text-ink-800 marker:text-ink-400">
              {bullets.map((bullet, index) => (
                <li key={index}>{bullet.replace(/^\s*[-•*]\s+/, '')}</li>
              ))}
            </ul>
          ) : null}
          <Paragraph>{content.video_summary.closing}</Paragraph>
          <Figure image={at('after_video_summary')} />

          <Paragraph>{content.next_topic_transition}</Paragraph>

          {includeSourceLine && source ? (
            <p className="mt-8 border-t border-ink-200 pt-3 text-xs italic text-ink-500">
              {source.text}{' '}
              <a
                href={source.url}
                target="_blank"
                rel="noopener noreferrer nofollow"
                className="underline hover:text-ink-700"
              >
                {source.url}
              </a>
            </p>
          ) : null}
        </article>
      </div>

      <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
        <p className="text-xs text-ink-500">
          {words.toLocaleString()} words · {bullets.length} takeaway
          {bullets.length === 1 ? '' : 's'} · matches the exported document
        </p>
        {source ? (
          <label className="flex items-center gap-2 text-xs text-ink-600">
            <input
              type="checkbox"
              className="h-3.5 w-3.5 rounded border-ink-300 text-indigo-600 focus:ring-indigo-500"
              checked={includeSourceLine}
              onChange={(event) => setIncludeSourceLine(event.target.checked)}
            />
            Include the source line in the export
          </label>
        ) : null}
      </div>
    </SectionCard>
  )
}
